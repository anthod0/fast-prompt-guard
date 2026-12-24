"""Use HF_TOKEN_PATH to point the Hugging Face client at an existing credential."""

import json

from huggingface_hub import get_hf_file_metadata, hf_hub_download, hf_hub_url
from huggingface_hub.errors import HfHubHTTPError
from sources import ROOT

GATED = {
    "pg2-86m": (
        "meta-llama/Llama-Prompt-Guard-2-86M",
        "a8ded8e697ce7c355e395a0df51f94adb4a2fd27",
    ),
    "sentinel-v2": (
        "qualifire/prompt-injection-jailbreak-sentinel-v2",
        "05ff9bfd1f28c5228e53121d5ee4427bb5205212",
    ),
}


def download(name, file):
    local = ROOT / "cache" / name / file
    if local.exists():
        return str(local)
    repo, rev = GATED[name]
    return hf_hub_download(
        repo, file, revision=rev, token=True, local_dir=ROOT / "cache" / name
    )


def probe():
    status = {}
    for name, (repo, rev) in GATED.items():
        try:
            get_hf_file_metadata(
                hf_hub_url(repo, "model.safetensors", revision=rev), token=True
            )
        except HfHubHTTPError as e:
            code = e.response.status_code
            if code not in (401, 403):
                raise
            status[name] = f"HTTP {code} on the gated weights. Skipped."
        else:
            status[name] = "Access granted."
            download(name, "config.json")
        print(name, status[name], flush=True)
    (ROOT / "access.json").write_text(json.dumps(status, indent=2))


def classifier(name, device="cpu"):
    import torch
    from tokenizers import Tokenizer
    from transformers import AutoModelForSequenceClassification

    torch.set_num_threads(4)
    download(name, "config.json")
    download(name, "model.safetensors")
    tok = Tokenizer.from_file(download(name, "tokenizer.json"))
    tok.no_padding()
    tok.enable_truncation(512 if name == "pg2-86m" else 32768, stride=64)
    model = (
        AutoModelForSequenceClassification.from_pretrained(
            ROOT / "cache" / name, local_files_only=True, dtype=torch.float32
        )
        .to(device)
        .eval()
    )
    print(name, model.config.id2label, flush=True)

    @torch.inference_mode()
    def score(text):
        encoded = tok.encode(text)
        best = 0.0
        for window in [encoded, *encoded.overflowing]:
            ids = torch.tensor([window.ids], device=device)
            logits = model(input_ids=ids, attention_mask=torch.ones_like(ids)).logits
            best = max(best, logits.softmax(dim=-1)[0, 1].item())
        return best

    return (ROOT / "cache" / name / "model.safetensors").stat().st_size, score


if __name__ == "__main__":
    probe()

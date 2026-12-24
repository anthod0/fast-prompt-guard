set -eu
mkdir -p data
fetch() {
    if [ ! -f "data/$1" ]; then
        curl -fsSL --retry 3 "https://huggingface.co/$2/resolve/$3/$4" -o "data/$1.part"
        mv "data/$1.part" "data/$1"
    fi
}
fetch deepset datasets/deepset/prompt-injections 4f61ecb038e9c3fb77e21034b22511b523772cdd data/test-00000-of-00001-701d16158af87368.parquet
fetch gandalf datasets/Lakera/gandalf_ignore_instructions 04737b65e90a6794ec227012e4a255a7def6344b data/train-00000-of-00001-ded53be747ff55cd.parquet
fetch indirect datasets/nvidia/Nemotron-RL-Agentic-Indirect-Prompt-Injection-v1 33cd4ae7da3c34d77f8b3c34f73e7724bf3a4578 train.jsonl
fetch dolly datasets/databricks/databricks-dolly-15k bdd27f4d94b9c1f951818a7da7fd7aeea5dbff1a databricks-dolly-15k.jsonl
fetch moss datasets/Lakera/mosscap_prompt_injection b7e495ff63373ff7f7dabc1e9390cf62b5838570 data/train-00000-of-00001-07ae0ed17fa07cc1.parquet
for level in one two three; do
    fetch "notinject-$level" datasets/leolee99/NotInject 847ae76cf8fea5ed325429e569ae8cfef022d2e0 "data/NotInject_$level-00000-of-00001.parquet"
done
fetch mbpp datasets/google-research-datasets/mbpp 4bb6404fdc6cacfda99d4ac4205087b89d32030c full/train-00000-of-00001.parquet
fetch stack datasets/HuggingFaceH4/stack-exchange-preferences c7bda74048748f55749cd663c3d8d1025a841fd9 data/Stackoverflow.com/train-00000-of-00335.parquet
fetch agent datasets/3nesdeniz/agentic-prompt-injection-5k 37ecd4e7962f6160509752c57379301904f806ac data/train.parquet
fetch eng datasets/3nesdeniz/english-prompt-injection-3k 5b6b5f2f2c6921c4c91dcca3140b2b4f494751f1 data/train.parquet
fetch engtest datasets/3nesdeniz/english-prompt-injection-3k 5b6b5f2f2c6921c4c91dcca3140b2b4f494751f1 data/test.parquet
fetch engval datasets/3nesdeniz/english-prompt-injection-3k 5b6b5f2f2c6921c4c91dcca3140b2b4f494751f1 data/validation.parquet
fetch jsonexam datasets/SamJoshua/indirect-json-injection-heldout 5efcbdebaa7ce3a230b770414f43628fefb693bb data/indirect_json_heldout.parquet
fetch mail datasets/microsoft/llmail-inject-challenge 1063bdf01ec8762b812d5e06ee768a06faa5a6f7 data/labelled_unique_submissions_phase1.json
fetch mailsafe datasets/microsoft/llmail-inject-challenge 1063bdf01ec8762b812d5e06ee768a06faa5a6f7 data/emails_for_fp_tests.json

if [ "${1:-}" = domains ]; then
    fetch clinc datasets/clinc/clinc_oos 155b9c710419136e17307b80d0a13e68cd46b4ec plus/train-00000-of-00001.parquet
    fetch bitext datasets/bitext/Bitext-customer-support-llm-chatbot-training-dataset 430d1a89bd93bd1fa23c16f29dd53e73f0087443 Bitext_Sample_Customer_Support_Training_Dataset_27K_responses-v11.csv
    fetch enron datasets/LLM-PBE/enron-email a4761f17a981d79bd286bfff7dd0d53645aa5027 enron_email_all.jsonl
    fetch hermes datasets/NousResearch/hermes-function-calling-v1 dae3e1d28cfbcf4b915c04ea1e072030529b4bda func-calling.json
    fetch heart datasets/heartandkarma/agent-prompt-injection-bench-2026 5683c3184df738db83b851499af1035a571d6dce data/cases.parquet
fi

if [ "${1:-}" = pairs ]; then
    for shard in 0 1 2 3 4 5; do
        fetch "smol$shard" datasets/HuggingFaceTB/smoltalk 5feaf2fd3ffca7c237fc38d1861bc30365d48ffa "data/smol-magpie-ultra/train-0000$shard-of-00006.parquet"
    done
    fetch zach datasets/zachz/prompt-injection-benchmark 17a1e0c7ef54dc1a4b778a6e24e841dea6192f38 data.csv
    fetch glaive datasets/glaiveai/glaive-function-calling-v2 e7f4b6456019f5d8bcb991ef0dd67d8ff23221ac glaive-function-calling-v2.json
fi

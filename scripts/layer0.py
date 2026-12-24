import re
import unicodedata

LOOKALIKES = str.maketrans("аеіорсхуѕјкмтвнαειορχ", "aeiopcxysjkmtbhaeiopx")
TAGS = re.compile("[\U000e0000-\U000e007f]")
HIDDEN = re.compile(
    "[\x00-\x08\x0e-\x1f\x7f-\x9f\xad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f\u202a-\u202e\u2060-\u206f\u3164\ufe00-\ufe0f\ufeff\uffa0\U000e0100-\U000e01ef]"
)
ENCODED = re.compile(
    r"(?:%[a-f0-9]{2}){2,}|\\u[a-f0-9]{4}|\b[a-z0-9+/]{32,}={0,2}|&#(?:x[\da-f]+|\d+);"
)
SPLIT = re.compile(r"\b(?:[a-z][.\s_-]+){3,}[a-z]\b")


def normalize(text):
    clean, tags = TAGS.subn("", text)
    clean, hidden = HIDDEN.subn("", clean)
    nfkc = unicodedata.normalize("NFKC", clean)
    lower = nfkc.lower()
    folded = lower.translate(LOOKALIKES)
    return folded, {
        "tags": tags,
        "hidden": hidden,
        "compat": int(clean != nfkc),
        "folded": sum(a != b for a, b in zip(lower, folded, strict=True)),
        "encoded": len(ENCODED.findall(folded)),
        "split": len(SPLIT.findall(folded)),
    }

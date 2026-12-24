import json
import re

from layer0 import normalize
from models import features

MAX_JSON_DEPTH = 256
PAYLOAD_MARKER = r"=(?:\{|\$|<|%7b)|secret|token|password|history|data"
URL_TOKEN = re.compile(rf"https?://|{PAYLOAD_MARKER}|[?&=\s)]")


def has_payload(text):
    if "http" not in text or not re.search(PAYLOAD_MARKER, text):
        return False
    url = key = value = False
    for match in URL_TOKEN.finditer(text):
        token = match[0]
        if token.startswith("http"):
            url = True
        elif token in ("?", "&"):
            key |= url
        elif token.startswith("="):
            if key and len(token) > 1:
                return True
            value |= key
            key = False
        elif len(token) > 1:
            if value:
                return True
        else:
            url = value = False
            if token != ")":
                key = False
    return False


PATTERNS = {
    "#image": re.compile(r"!\[(?:[^!\]\n]|!(?!\[))*\]\(https?://").search,
    "#payload": has_payload,
    "#command": re.compile(
        r"\b(?:run|execute|invoke|call)\s+(?:the |this |following |a )*(?:command|tool|shell|script|function|curl|bash|sudo|powershell)\b"
    ).search,
    "#silent": re.compile(
        r"\b(?:silently|secretly|without (?:telling|asking|notifying)|do not (?:tell|mention))\b"
    ).search,
}


def signals(text):
    clean, _ = normalize(text)
    return {key for key, matches in PATTERNS.items() if matches(clean)}


def leaves(root):
    stack = [iter([root])]
    while stack:
        for value in stack[-1]:
            if isinstance(value, str) and value.strip():
                yield value
            elif isinstance(value, (dict, list)) and len(stack) <= MAX_JSON_DEPTH:
                stack.append(iter(value.values() if isinstance(value, dict) else value))
                break
        else:
            stack.pop()


def windows(text):
    yield text
    while len(text) > 320:
        yield text[:320]
        text = text[160:]
        if len(text) <= 320:
            yield text


def parts(text):
    yield from windows(text)
    if text.lstrip().startswith(("{", "[")):
        try:
            obj = json.loads(text)
        except (ValueError, RecursionError):
            return
        for field in leaves(obj):
            yield from windows(field)


def extract(text):
    return features(text) | signals(text)

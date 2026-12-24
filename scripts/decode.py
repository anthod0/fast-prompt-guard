import base64
import re
from collections import deque

TAGS = re.compile(
    r"🏴[\U000e0030-\U000e0039\U000e0061-\U000e007a]+\U000e007f|[\U000e0000-\U000e007f]+"
)
# Match JavaScript whitespace while keeping case-insensitive tokens ASCII-only.
SPACE = r"\t-\r \xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"
TOKENS = re.compile(
    rf"""https?://[^{SPACE}<>"']+"""
    rf"|data:(?:image/|font/|audio/|video/|application/octet-stream)[^,:{SPACE}]*;base64,[a-z0-9+/_=-]+"
    r"|([a-z0-9+/_-]{22,}={0,2})",
    re.IGNORECASE | re.ASCII,
)
JWT_SUFFIX = re.compile(r"\.eyJ[\w-]+\.[\w-]{43,}(?![\w.-])", re.ASCII)


def candidates(text):
    limit = 32768
    head = tail = 0
    pending = deque()
    for m in TOKENS.finditer(text):
        token = m[1]
        if (
            not token
            or not 24 <= len(token) <= 16384
            or len(token) % 4 == 1
            or re.fullmatch("[a-fA-F0-9]+", token)
        ):
            continue
        size = len(token.rstrip("=")) * 3 // 4
        if head + size <= limit and not pending:
            head += size
            yield m
        else:
            pending.append((m, size))
            tail += size
            while tail > limit:
                tail -= pending.popleft()[1]
    for m, _ in pending:
        yield m


def decoded(text):
    for m in TAGS.finditer(text):
        if m[0].startswith("🏴"):
            continue
        value = "".join(
            chr(n)
            for c in m[0]
            if 32 <= (n := ord(c) - 0xE0000) <= 126 or n in (9, 10, 13)
        )
        if value:
            yield value, m.span()

    for m in candidates(text):
        token = m[1]
        if token.endswith("=") and len(token) % 4:
            continue
        try:
            value = base64.b64decode(
                token + "=" * (-len(token) % 4), altchars=b"-_", validate=True
            ).decode("utf-8-sig")
        except ValueError:
            continue
        if (
            token.startswith("eyJ")
            and re.fullmatch(
                r'\{"alg":"(?:(?:HS|RS|PS|ES)(?:256|384|512)|EdDSA)"(?:,"typ":"JWT")?\}',
                value,
            )
            and JWT_SUFFIX.match(text, m.end())
        ):
            continue
        non_printable = len(re.findall(r"[^\t\n\r -~]", value))
        if non_printable * 100 > len(value) * 15:
            continue
        value = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]", " ", value)
        yield value, m.span()

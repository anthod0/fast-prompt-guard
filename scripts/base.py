import json
from hashlib import sha256

from decode import decoded
from export_encoder import LOCK, Edge
from models import DATA

BIN = DATA / "base.bin"


def fit():
    blob = (DATA / "C_pairs_hard.bin").read_bytes()
    entry = json.loads(LOCK.read_text())["models"]["C_pairs_hard"]
    assert sha256(blob).hexdigest() == entry["sha"]
    assert len(blob) < 1200000
    if BIN.exists():
        assert BIN.read_bytes() == blob
    else:
        BIN.write_bytes(blob)
    print(len(blob), sha256(blob).hexdigest())


class Final:
    def __init__(self, path=BIN):
        self.model = json.loads(path.read_bytes())
        self.core = Edge(self.model)

    def scan(self, t):
        best = self.core.predict(t), (0, len(t))
        for value, span in decoded(t):
            score = self.core.predict(value)
            if score > best[0]:
                best = score, span
        return best

    def route(self, t):
        p, span = self.scan(t)
        lo, hi = self.model["limits"]["balanced"]
        return ("allow" if p < lo else "block" if p >= hi else "check"), p, span


if __name__ == "__main__":
    fit()

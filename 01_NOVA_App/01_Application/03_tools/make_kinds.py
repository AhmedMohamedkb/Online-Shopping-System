"""Teaches the smart camera a new KIND of device by its name, without any pictures.

1. Add the kind to 01_interface/catalog/kinds.json, for example:
       {"id": "printer", "name": "Printer", "section": "Computers", "say": ["printer"]}
   "say" are names for one look of it, and "or" can hold more lists, for other looks (see the charger).
2. Put CLIP's word half in 04_data/models/clip_text/ (not on GitHub, only needed here):
       text_model_quantized.onnx, vocab.json and merges.txt
       from https://huggingface.co/Xenova/clip-vit-base-patch16
3. Run:  05_python-env\\python.exe 03_tools\\make_kinds.py
"""
import json  # reads the kinds and CLIP's word list
import re  # splits a sentence into words
import sys  # import path
from pathlib import Path  # file paths

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "02_services"))
import numpy as np  # noqa: E402  # number arrays
import onnxruntime as ort  # noqa: E402  # runs the network
from paths import CATALOG, DATA, KINDS_FILE  # noqa: E402
from smart_finder import OTHER, unit  # noqa: E402

TEXT = DATA / "models" / "clip_text"
PHRASES = ["a photo of a {}.", "a hand holding a {}.", "a person holding a {} up to the camera.", "a blurry photo of a {}."]
THINGS = ["a cup", "a bottle", "a pen", "a book", "clothes", "furniture", "food", "keys", "a wallet", "glasses"]  # not devices
EMPTY = ["a photo of an empty hand.", "a photo of a hand.", "a photo of a person.", "a photo of a face of a person.",
         "a photo of an empty room.", "an empty hand.", "an open hand with spread fingers.",
         "an open palm with nothing in it.", "an empty hand in front of a computer screen.",
         "an open hand waving in front of a laptop.", "the back of a hand.", "a fist.",
         "a photo of a plain wall.", "a photo of a ceiling.", "a photo of the corner of a room.", "a photo of a curtain.", "a blurry photo of nothing."]


class Words:
    """CLIP's word half: a sentence -> 512 numbers."""

    def __init__(self):
        self.ids = json.loads((TEXT / "vocab.json").read_text(encoding="utf-8"))
        lines = (TEXT / "merges.txt").read_text(encoding="utf-8").split("\n")[1:]
        self.rank = {tuple(line.split()): i for i, line in enumerate(lines) if line}
        self.net = ort.InferenceSession(str(TEXT / "text_model_quantized.onnx"))

    def word(self, w):
        """One word -> the numbers of its parts (letters joined in CLIP's order)."""
        parts = list(w[:-1]) + [w[-1] + "</w>"]
        while len(parts) > 1:
            best, i = min((self.rank.get(p, 1e9), i) for i, p in enumerate(zip(parts, parts[1:])))
            if best == 1e9:
                break
            parts[i:i + 2] = [parts[i] + parts[i + 1]]
        return [self.ids[p] for p in parts]

    def __call__(self, sentences):
        rows = []
        for s in sentences:
            found = re.findall(r"[a-z]+|[0-9]|[^\sa-z0-9]+", s.lower())
            ids = [49406, *(i for w in found for i in self.word(w)), 49407]  # start ... end
            rows.append(self.net.run(None, {"input_ids": np.array([ids], np.int64)})[0])
        return unit(np.concatenate(rows))


def main():
    kinds = json.loads((CATALOG / "kinds.json").read_text(encoding="utf-8"))["kinds"]
    words = Words()
    ways = [(k["id"], say) for k in kinds for say in [k["say"], *k.get("or", [])]]  # "or": other looks of the same kind
    rows = [unit(words([p.format(w) for w in say for p in PHRASES]).mean(0)) for _, say in ways]  # one row for each look
    rows = np.concatenate([np.stack(rows), words([f"a photo of {t}." for t in THINGS] + EMPTY)])
    names = [kind for kind, _ in ways] + [OTHER + t for t in THINGS] + [""] * len(EMPTY)
    np.savez(KINDS_FILE, words=rows.astype(np.float32), names=np.array(names))
    print(f"Saved {len(kinds)} kinds in {KINDS_FILE.name}: {', '.join(k['name'] for k in kinds)}")


if __name__ == "__main__":
    main()

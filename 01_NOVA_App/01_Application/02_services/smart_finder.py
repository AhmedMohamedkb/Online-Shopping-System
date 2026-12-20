"""The smart camera: says what kind of device is held up, for devices it has never seen.

CLIP (a network trained on pictures and captions from the internet) turns a picture into 512 numbers. Words were
turned into 512 numbers in the same way and saved in kinds.npz (03_tools/make_kinds.py), so the picture can be compared
with "a photo of a smart watch", "an empty hand", "a cup" and so on. Nobody has to film or teach their products.

  SmartEye.look(frame)  one picture -> a score for every kind
  Box.update(frame)     YOLO: a box round the held thing, which follows it
  Judge.update(scores)  answers only when one kind has been clearly ahead for about a second, else None
  Ring                  a circle drawn with the product along the ring on the screen
  HeldMotion            follows the movement of whatever is held, so a circle drawn with it can be recognized

Self-test: python smart_finder.py
"""
from collections import deque  # a list that keeps only the newest items

import cv2  # resizing pictures
import numpy as np  # fast number arrays

from paths import CLIP_MODEL, KINDS_FILE, YOLO_MODEL  # model files

SQUARE = 0.92        # the square on the screen: this much of the picture's height, in the middle
VIEWS = (0.85, 0.72)  # CLIP looks at the middle in turns: wide for big things (a laptop), close for small ones (a cable)
MEAN = np.array([0.48145466, 0.4578275, 0.40821073], np.float32)  # the colors CLIP was trained with
STD = np.array([0.26862954, 0.26130258, 0.27577711], np.float32)
AVERAGE = 0.85       # seconds of pictures that are averaged
AHEAD = 0.6          # the best kind must be this far ahead of the second one ...
HOLD = 3             # ... in this many pictures in a row
NOTHING, OTHER = "", "other:"  # kinds.npz uses "" for an empty scene and "other:a cup" for things that are not devices


def square(frame, share=SQUARE):
    """A square in the middle of a picture: (left, top, size) in pixels."""
    h, w = frame.shape[:2]
    size = round(h * share)
    return (w - size) // 2, (h - size) // 2, size


def unit(v):
    """Each row made 1 long."""
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


class SmartEye:
    """CLIP's picture half, and the saved words."""

    def __init__(self):
        import onnxruntime as ort  # runs the network; loaded only when the camera page opens
        for f in (CLIP_MODEL, KINDS_FILE):
            if not f.exists():
                raise FileNotFoundError(f"The file {f.name} is missing from 04_data/models.")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4  # leave the other cores to hand tracking
        self.turn = 0  # which view is next
        self.net = ort.InferenceSession(str(CLIP_MODEL), options, providers=["CPUExecutionProvider"])
        with np.load(KINDS_FILE) as f:
            self.words, names = f["words"], [str(n) for n in f["names"]]
        self.names = list(dict.fromkeys(names))  # every name once, in order
        self.groups = [[i for i, n in enumerate(names) if n == name] for name in self.names]  # one name can have several phrases

    def numbers(self, *pictures):
        """Square BGR pictures -> one row of 512 numbers for each."""
        rows = []
        for picture in pictures:
            p = cv2.resize(picture, (224, 224), interpolation=cv2.INTER_AREA if picture.shape[0] > 224 else cv2.INTER_CUBIC)
            rows.append(((p[:, :, ::-1] / 255 - MEAN) / STD).transpose(2, 0, 1))
        return unit(self.net.run(None, {"pixel_values": np.array(rows, np.float32)})[0])

    def look(self, frame):
        """One whole picture -> (a score for each of self.names, its 512 numbers)."""
        self.turn = (self.turn + 1) % len(VIEWS)
        x, y, s = square(frame, VIEWS[self.turn])
        v = self.numbers(frame[y:y + s, x:x + s])[0]
        s = 100 * self.words @ v
        return np.array([s[g].max() for g in self.groups]), v


class Box:
    """YOLO's part: where the held thing is, so a box can follow it. YOLO finds objects of 601 everyday classes; its class
    is not used, because a mouse in a hand often looks like a phone to it, but its box is right. Naming is SmartEye's work."""

    LEAST = 0.08   # YOLO must be this sure that there is an object
    SAME = 0.2     # two boxes that overlap this much are the same object, so the box follows it smoothly
    KEEP = 0.7     # seconds a box stays when YOLO misses the object for a moment

    def __init__(self):
        self.net = cv2.dnn.readNetFromONNX(str(YOLO_MODEL))
        self.box, self.seen = None, 0.0

    def update(self, frame, t):
        """The box [left, top, right, bottom] from 0 to 1 of the whole picture, or None."""
        x, y, s = square(frame)
        self.net.setInput(cv2.dnn.blobFromImage(cv2.resize(frame[y:y + s, x:x + s], (640, 640)), 1 / 255, swapRB=True))
        found = self.net.forward()[0].T  # one row per candidate: middle x, middle y, width, height, then 601 scores
        cx, cy, w, h = found[:, :4].T / 640
        middle = (abs(cx - 0.5) < w / 2) & (abs(cy - 0.5) < h / 2) & (w * h > 0.02) & (w * h < 0.8)  # covers the middle; not a speck, not everything
        score = found[:, 4:].max(1) * middle
        best = int(score.argmax())
        if score[best] < self.LEAST:
            if t - self.seen > self.KEEP:
                self.box = None
            return self.box
        ph, pw = frame.shape[:2]
        a = np.array([(x + (cx[best] - w[best] / 2) * s) / pw, (y + (cy[best] - h[best] / 2) * s) / ph,
                      (x + (cx[best] + w[best] / 2) * s) / pw, (y + (cy[best] + h[best] / 2) * s) / ph]).clip(0, 1)
        self.box = a if self.box is None or overlap(a, self.box) < self.SAME else 0.6 * a + 0.4 * self.box
        self.seen = t
        return self.box


def overlap(a, b):
    """How much two boxes share, from 0 to 1 (intersection over union)."""
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    both = max(w, 0) * max(h, 0)
    return both / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - both + 1e-9)


class Judge:
    """Turns the scores of many pictures into one answer."""

    def __init__(self, names):
        self.names = names
        self.recent = deque()  # (time, scores)
        self.name, self.run = None, 0  # the kind ahead now, and for how many pictures

    def update(self, scores, t):
        """The name of the kind ("" for an empty scene, "other:..." for another thing), or None while it is not clear."""
        self.recent.append((t, scores))
        while t - self.recent[0][0] > AVERAGE:
            self.recent.popleft()
        if len(self.recent) < 3:
            return None
        mean = np.mean([s for _, s in self.recent], 0)
        second, first = np.argsort(mean)[-2:]
        name = self.names[first] if mean[first] - mean[second] >= AHEAD else None
        self.run = self.run + 1 if name is not None and name == self.name else int(name is not None)
        self.name = name
        return name if self.run >= HOLD else None


class HeldMotion:
    """Where the moving thing is, from 0 to 1. A spot counts when it changed in both of the last two steps, which leaves
    the place where the thing is now and not the place it left. While nothing moves, the last position stays."""

    CHANGED, SHARE = 12, 0.015  # a spot changed by this much (of 255); at least this share of the picture must change

    def __init__(self):
        self.last, self.at = deque(maxlen=3), None
        self.still = 99  # pictures in a row without movement

    def update(self, frame):
        """Returns (x, y), or None before the first movement."""
        h, w = frame.shape[:2]
        small = cv2.cvtColor(cv2.resize(frame, (160, round(160 * h / w))), cv2.COLOR_BGR2GRAY)
        self.last.append(cv2.GaussianBlur(small, (0, 0), 1.5).astype(np.float32))
        if len(self.last) == 3:
            a, b, c = self.last
            change = np.minimum(abs(c - b), abs(b - a))
            spots = change > self.CHANGED
            self.still += 1
            if spots.mean() > self.SHARE:
                self.still = 0
                y, x = np.nonzero(spots)
                self.at = np.average(x, weights=change[spots]) / small.shape[1], np.average(y, weights=change[spots]) / small.shape[0]
        return self.at


class Ring:
    """A circle drawn with the product along the ring shown on the screen. The ring has 8 parts; each one the product
    passes lights up, and 7 in a row, in one direction, are a circle. Turning the product in the middle does not count."""

    PARTS, NEED = 8, 7
    INSIDE, OUTSIDE = 0.15, 0.48  # how far from the middle counts, in picture heights
    LIMIT = 6.0  # seconds the whole circle may take

    def __init__(self):
        self.passed = []  # [(part, time)], oldest first
        self.way = 0  # 1 or -1 once the direction is clear

    def update(self, at, aspect, t):
        """at: (x, y) from 0 to 1, or None. Returns True when the circle is complete."""
        self.passed = [p for p in self.passed if t - p[1] < self.LIMIT]
        if at is None:
            return False
        x, y = (at[0] - 0.5) * aspect, at[1] - 0.5
        if not self.INSIDE < np.hypot(x, y) < self.OUTSIDE:
            return False
        part = int(np.arctan2(y, x) / (2 * np.pi) * self.PARTS) % self.PARTS if np.arctan2(y, x) >= 0 else int((np.arctan2(y, x) / (2 * np.pi) + 1) * self.PARTS) % self.PARTS
        if not self.passed:
            self.passed, self.way = [(part, t)], 0
            return False
        before = self.passed[-1][0]
        if part == before:
            return False
        ahead = (part - before) % self.PARTS
        steps = ahead if ahead <= 2 else ahead - self.PARTS  # 1 or 2 parts on, or back; a quick hand can skip one
        if abs(steps) > 2 or (self.way and np.sign(steps) != self.way):  # a jump, or it turned round: start again here
            self.passed, self.way = [(part, t)], 0
            return False
        self.way = int(np.sign(steps))
        self.passed += [((before + self.way * k) % self.PARTS, t) for k in range(1, abs(steps) + 1)]
        if len(self.passed) >= self.NEED:
            self.passed, self.way = [], 0
            return True
        return False

    def parts(self):
        """The parts that are lit now."""
        return sorted({p for p, _ in self.passed}) if len(self.passed) > 1 else []


def _self_test():
    """The judge on made-up scores, and the motion on a moving square."""
    judge, t, got = Judge(["watch", "mouse", ""]), 0.0, []
    for scores in [[25, 24.5, 20]] * 8 + [[26, 23, 20]] * 8 + [[20, 20, 25]] * 12:
        t += 0.12
        got.append(judge.update(np.array(scores, float), t))
    assert got[:8] == [None] * 8 and got[15] == "watch" and got[-1] == "" and "mouse" not in got, got
    m, ends = HeldMotion(), []
    rng = np.random.default_rng(1)
    thing = cv2.resize(rng.integers(0, 255, (6, 6, 3), np.uint8), (120, 120), interpolation=cv2.INTER_NEAREST)
    for i in range(20):
        f = np.full((480, 640, 3), 90, np.uint8)
        f[180:300, 100 + 15 * i:220 + 15 * i] = thing
        at = m.update(f)
        if at:
            ends.append(at)
    assert ends[-1][0] - ends[0][0] > 0.3 and abs(ends[-1][1] - ends[0][1]) < 0.05, (ends[0], ends[-1])
    assert m.update(f) and m.update(f) == m.update(f)  # still: it stays where it was
    for turn in (1, -1):  # a circle either way
        ring, done = Ring(), 0
        for k in range(30):
            a = turn * k / 24 * 2 * np.pi
            done += ring.update((0.5 + 0.25 * np.cos(a) / 4 * 3, 0.5 + 0.25 * np.sin(a)), 4 / 3, k * 0.1)
        assert done == 1, done
    ring = Ring()
    assert not any(ring.update((0.2 + 0.02 * k, 0.5 + 0.2 * (k % 2)), 4 / 3, k * 0.1) for k in range(30))  # waving about
    assert overlap([0, 0, 1, 1], [0, 0, 1, 1]) > 0.99 and abs(overlap([0, 0, 1, 1], [0, 0, 0.5, 1]) - 0.5) < 1e-6 and overlap([0, 0, 0.1, 0.1], [0.5, 0.5, 1, 1]) == 0
    print("smart camera self-test passed")


if __name__ == "__main__":
    _self_test()

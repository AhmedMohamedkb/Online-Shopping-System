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
STD = np.array([0.26862954, 0.26130258, 0.27577711], np.float32)  # how much these colors differ
AVERAGE = 2.5        # seconds of pictures that are averaged (long enough for a slow laptop on battery)
AHEAD = 0.6          # the best kind must be this far ahead of the second one ...
HOLD = 2             # ... in this many pictures in a row
NOTHING, OTHER = "", "other:"  # kinds.npz uses "" for an empty scene and "other:a cup" for things that are not devices


def square(frame, share=SQUARE):  # finds the middle of the picture
    """A square in the middle of a picture: (left, top, size) in pixels."""
    h, w = frame.shape[:2]  # the height and width of the picture
    size = round(h * share)  # the side of the square
    return (w - size) // 2, (h - size) // 2, size  # its corner and its side


def unit(v):  # makes every row the same length
    """Each row made 1 long."""
    return v / np.linalg.norm(v, axis=-1, keepdims=True)  # divide each row by its length


class SmartEye:  # looks at pictures with CLIP
    """CLIP's picture half, and the saved words."""

    def __init__(self):  # loads the network
        import onnxruntime as ort  # runs the network; loaded only when the camera page opens
        for f in (CLIP_MODEL, KINDS_FILE):  # the two files it needs
            if not f.exists():  # one is missing
                raise FileNotFoundError(f"The file {f.name} is missing from 04_data/models.")  # say which one
        options = ort.SessionOptions()  # the settings of the network
        options.intra_op_num_threads = 4  # leave the other cores to hand tracking
        self.turn = 0  # which view is next
        self.net = ort.InferenceSession(str(CLIP_MODEL), options, providers=["CPUExecutionProvider"])  # open the network
        with np.load(KINDS_FILE) as f:  # open the saved words
            self.words, names = f["words"], [str(n) for n in f["names"]]  # their numbers and their names
        self.names = list(dict.fromkeys(names))  # every name once, in order
        self.groups = [[i for i, n in enumerate(names) if n == name] for name in self.names]  # one name can have several phrases

    def numbers(self, *pictures):  # turns pictures into numbers
        """Square BGR pictures -> one row of 512 numbers for each."""
        rows = []  # one row for each picture
        for picture in pictures:  # go through the pictures
            # make it 224 x 224
            p = cv2.resize(picture, (224, 224), interpolation=cv2.INTER_AREA if picture.shape[0] > 224 else cv2.INTER_CUBIC)
            rows.append(((p[:, :, ::-1] / 255 - MEAN) / STD).transpose(2, 0, 1))  # change the colors the way CLIP needs them
        return unit(self.net.run(None, {"pixel_values": np.array(rows, np.float32)})[0])  # run the network

    def look(self, frame):  # looks at one camera picture
        """One whole picture -> (a score for each of self.names, its 512 numbers)."""
        self.turn = (self.turn + 1) % len(VIEWS)  # wide and close, one after the other
        x, y, s = square(frame, VIEWS[self.turn])  # the square of this view
        v = self.numbers(frame[y:y + s, x:x + s])[0]  # the numbers of the picture
        s = 100 * self.words @ v  # compare it with all the words
        return np.array([s[g].max() for g in self.groups]), v  # the best score of every kind


class Box:  # finds the place of the held thing
    """YOLO's part: where the held thing is, so a box can follow it. YOLO finds objects of 601 everyday classes; its class
    is not used, because a mouse in a hand often looks like a phone to it, but its box is right. Naming is SmartEye's work."""

    LEAST = 0.08   # YOLO must be this sure that there is an object
    SAME = 0.2     # two boxes that overlap this much are the same object, so the box follows it smoothly
    KEEP = 0.7     # seconds a box stays when YOLO misses the object for a moment

    def __init__(self):  # loads YOLO
        self.net = cv2.dnn.readNetFromONNX(str(YOLO_MODEL))  # open the network
        self.box, self.seen = None, 0.0  # no box yet

    def update(self, frame, t):  # called for every picture
        """The box [left, top, right, bottom] from 0 to 1 of the whole picture, or None."""
        x, y, s = square(frame)  # the middle of the picture
        # give the square to YOLO
        self.net.setInput(cv2.dnn.blobFromImage(cv2.resize(frame[y:y + s, x:x + s], (640, 640)), 1 / 255, swapRB=True))
        found = self.net.forward()[0].T  # one row per candidate: middle x, middle y, width, height, then 601 scores
        cx, cy, w, h = found[:, :4].T / 640  # from pixels to 0..1
        middle = (abs(cx - 0.5) < w / 2) & (abs(cy - 0.5) < h / 2) & (w * h > 0.02) & (w * h < 0.8)  # covers the middle; not a speck, not everything
        score = found[:, 4:].max(1) * middle  # the score of each candidate
        best = int(score.argmax())  # the best candidate
        if score[best] < self.LEAST:  # not sure enough
            if t - self.seen > self.KEEP:  # missing for too long
                self.box = None  # remove the box
            return self.box  # keep the old box for a moment
        ph, pw = frame.shape[:2]  # the height and width of the picture
        # the left and top side in the whole picture
        a = np.array([(x + (cx[best] - w[best] / 2) * s) / pw, (y + (cy[best] - h[best] / 2) * s) / ph,
                      # the right and bottom side
                      (x + (cx[best] + w[best] / 2) * s) / pw, (y + (cy[best] + h[best] / 2) * s) / ph]).clip(0, 1)
        # a new box, or move the old one slowly
        self.box = a if self.box is None or overlap(a, self.box) < self.SAME else 0.6 * a + 0.4 * self.box
        self.seen = t  # when it was seen
        return self.box  # give back the box


def overlap(a, b):  # compares two boxes
    """How much two boxes share, from 0 to 1 (intersection over union)."""
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])  # the width and height of the shared part
    both = max(w, 0) * max(h, 0)  # its size
    # the shared part divided by the whole
    return both / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - both + 1e-9)


class Judge:  # waits until the answer is clear
    """Turns the scores of many pictures into one answer."""

    def __init__(self, names):  # receives the names of the kinds
        self.names = names  # remember them
        self.recent = deque()  # (time, scores)
        self.name, self.run = None, 0  # the kind ahead now, and for how many pictures

    def update(self, scores, t):  # called for every new score
        """The name of the kind ("" for an empty scene, "other:..." for another thing), or None while it is not clear."""
        self.recent.append((t, scores))  # save the scores with their time
        while t - self.recent[0][0] > AVERAGE:  # go through the old ones
            self.recent.popleft()  # remove them
        if len(self.recent) < 2:  # not enough pictures yet
            return None  # no answer
        mean = np.mean([s for _, s in self.recent], 0)  # the average of the scores
        second, first = np.argsort(mean)[-2:]  # the two best kinds
        name = self.names[first] if mean[first] - mean[second] >= AHEAD else None  # the best one must be clearly ahead
        # count how often it was ahead
        self.run = self.run + 1 if name is not None and name == self.name else int(name is not None)
        self.name = name  # remember it
        return name if self.run >= HOLD else None  # answer after HOLD pictures


class HeldMotion:  # finds movement in the picture
    """Where the moving thing is, from 0 to 1. A spot counts when it changed in both of the last two steps, which leaves
    the place where the thing is now and not the place it left. While nothing moves, the last position stays."""

    CHANGED, SHARE = 12, 0.015  # a spot changed by this much (of 255); at least this share of the picture must change

    def __init__(self):  # starts without a movement
        self.last, self.at = deque(maxlen=3), None  # the last three pictures and the place
        self.still = 99  # pictures in a row without movement

    def update(self, frame):  # called for every picture
        """Returns (x, y), or None before the first movement."""
        h, w = frame.shape[:2]  # the height and width of the picture
        small = cv2.cvtColor(cv2.resize(frame, (160, round(160 * h / w))), cv2.COLOR_BGR2GRAY)  # a small grey picture
        self.last.append(cv2.GaussianBlur(small, (0, 0), 1.5).astype(np.float32))  # make it soft and keep it
        if len(self.last) == 3:  # there are three pictures
            a, b, c = self.last  # the three pictures in order
            change = np.minimum(abs(c - b), abs(b - a))  # what changed both times
            spots = change > self.CHANGED  # the spots that changed enough
            self.still += 1  # one more still picture
            if spots.mean() > self.SHARE:  # enough spots changed
                self.still = 0  # something moves
                y, x = np.nonzero(spots)  # the positions of the spots
                # their middle
                self.at = np.average(x, weights=change[spots]) / small.shape[1], np.average(y, weights=change[spots]) / small.shape[0]
        return self.at  # give back the place


class Ring:  # recognizes a circle on the screen
    """A circle drawn with the product along the ring shown on the screen. The ring has 8 parts; each one the product
    passes lights up, and 7 in a row, in one direction, are a circle. Turning the product in the middle does not count."""

    PARTS, NEED = 8, 7  # 8 parts, and 7 are enough
    INSIDE, OUTSIDE = 0.15, 0.48  # how far from the middle counts, in picture heights
    LIMIT = 6.0  # seconds the whole circle may take

    def __init__(self):  # starts empty
        self.passed = []  # [(part, time)], oldest first
        self.way = 0  # 1 or -1 once the direction is clear

    def update(self, at, aspect, t):  # called for every picture
        """at: (x, y) from 0 to 1, or None. Returns True when the circle is complete."""
        self.passed = [p for p in self.passed if t - p[1] < self.LIMIT]  # forget parts that are too old
        if at is None:  # nothing is held
            return False  # not complete
        x, y = (at[0] - 0.5) * aspect, at[1] - 0.5  # the distance from the middle
        if not self.INSIDE < np.hypot(x, y) < self.OUTSIDE:  # too close to the middle or too far out
            return False  # not complete
        # which of the 8 parts it is in
        part = int(np.arctan2(y, x) / (2 * np.pi) * self.PARTS) % self.PARTS if np.arctan2(y, x) >= 0 else int((np.arctan2(y, x) / (2 * np.pi) + 1) * self.PARTS) % self.PARTS
        if not self.passed:  # this is the first part
            self.passed, self.way = [(part, t)], 0  # begin here
            return False  # not complete
        before = self.passed[-1][0]  # the part before this one
        if part == before:  # still the same part
            return False  # not complete
        ahead = (part - before) % self.PARTS  # how many parts further
        steps = ahead if ahead <= 2 else ahead - self.PARTS  # 1 or 2 parts on, or back; a quick hand can skip one
        if abs(steps) > 2 or (self.way and np.sign(steps) != self.way):  # a jump, or it turned round: start again here
            self.passed, self.way = [(part, t)], 0  # begin again here
            return False  # not complete
        self.way = int(np.sign(steps))  # remember the direction
        # add the parts it passed
        self.passed += [((before + self.way * k) % self.PARTS, t) for k in range(1, abs(steps) + 1)]
        if len(self.passed) >= self.NEED:  # 7 parts in a row
            self.passed, self.way = [], 0  # ready for the next circle
            return True  # the circle is complete
        return False  # not complete

    def parts(self):  # used to light up the ring
        """The parts that are lit now."""
        return sorted({p for p, _ in self.passed}) if len(self.passed) > 1 else []  # no light for only one part


def _self_test():  # tests this file without a camera
    """The judge on made-up scores, and the motion on a moving square."""
    judge, t, got = Judge(["watch", "mouse", ""]), 0.0, []  # three kinds for the test
    for scores in [[25, 24.5, 20]] * 8 + [[26, 23, 20]] * 8 + [[20, 20, 25]] * 12:  # unclear, then a watch, then nothing
        t += 0.12  # the time of the next picture
        got.append(judge.update(np.array(scores, float), t))  # save the answer
    # the watch comes only when it is clear
    assert got[:3] == [None] * 3 and got[15] == "watch" and got[-1] in ("", None) and "mouse" not in got, got
    m, ends = HeldMotion(), []  # a new movement finder
    rng = np.random.default_rng(1)  # random numbers that are the same every run
    # a colorful square
    thing = cv2.resize(rng.integers(0, 255, (6, 6, 3), np.uint8), (120, 120), interpolation=cv2.INTER_NEAREST)
    for i in range(20):  # 20 pictures
        f = np.full((480, 640, 3), 90, np.uint8)  # a grey picture
        f[180:300, 100 + 15 * i:220 + 15 * i] = thing  # the square moves to the right
        at = m.update(f)  # where is it
        if at:  # it was found
            ends.append(at)  # save the place
    # it went to the right and not up or down
    assert ends[-1][0] - ends[0][0] > 0.3 and abs(ends[-1][1] - ends[0][1]) < 0.05, (ends[0], ends[-1])
    assert m.update(f) and m.update(f) == m.update(f)  # still: it stays where it was
    for turn in (1, -1):  # a circle either way
        ring, done = Ring(), 0  # a new ring
        for k in range(30):  # 30 points
            a = turn * k / 24 * 2 * np.pi  # the angle of this point
            # count the complete circles
            done += ring.update((0.5 + 0.25 * np.cos(a) / 4 * 3, 0.5 + 0.25 * np.sin(a)), 4 / 3, k * 0.1)
        assert done == 1, done  # exactly one
    ring = Ring()  # a new ring
    assert not any(ring.update((0.2 + 0.02 * k, 0.5 + 0.2 * (k % 2)), 4 / 3, k * 0.1) for k in range(30))  # waving about
    # same box, half a box and no shared part
    assert overlap([0, 0, 1, 1], [0, 0, 1, 1]) > 0.99 and abs(overlap([0, 0, 1, 1], [0, 0, 0.5, 1]) - 0.5) < 1e-6 and overlap([0, 0, 0.1, 0.1], [0.5, 0.5, 1, 1]) == 0
    print("smart camera self-test passed")  # all checks passed


if __name__ == "__main__":  # only when this file is run directly
    _self_test()  # run the test

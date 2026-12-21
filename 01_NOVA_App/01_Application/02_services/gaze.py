"""Gaze tracking (Lab 7): where on the screen the user is looking, from the face points of MediaPipe Face Landmarker.

No extra library or model: FaceWatcher already finds 478 face points, including both irises (468 and 473).
features() turns one face into 9 numbers: where each iris sits between the eye corners and lids, the eye-look
scores, and where the head is and turns. Only the face is used, never the hand. A short calibration (the user looks at 9 dots) fits a ridge regression from
those numbers to the screen; after that every face gives a gaze point (x, y from 0 to 1 of the browser window).

A webcam is not an eye tracker: the point is right to about a tenth of the screen, which is enough to
tell which product card someone is looking at. Gaze only changes what is shown; it never selects anything.

Self-test: python gaze.py
"""
import numpy as np  # math on arrays

# Face point numbers for each eye: (outer corner, inner corner, upper lid, lower lid, iris centre)
EYES = ((33, 133, 159, 145, 468), (263, 362, 386, 374, 473))
NOSE = 1          # the nose tip point, shows where the head is
BLINK = 0.6       # eyeBlink above this means the iris is hidden (open eyes score about 0.3)
MIN_DOTS = 6      # calibration dots that must have samples
MIN_SAMPLES = 3   # samples needed for a dot to count
RIDGE = 0.05      # keeps the fit steady when two features move together (head and eyes)
# The least a number must change to count as a change (same order as in features). The head is still during the
# calibration, and without this a small head movement later would throw the point to the edge of the screen.
FLOOR = np.array([0.03, 0.02, 0.03, 0.08, 0.08, 0.06, 0.06, 0.06, 0.06])
SMOOTH = 0.35     # weight of the newest point; lower is steadier but slower


def features(points, blend):  # turns a face into 9 numbers
    """points: 478 face points [x, y] (0..1). blend: blendshape scores. -> 9 numbers, or None during a blink."""
    both = lambda name: (blend.get(name + "Left", 0) + blend.get(name + "Right", 0)) / 2  # average of the left and right eye score
    if both("eyeBlink") > BLINK:  # eyes closed: no reading
        return None  # nothing to measure
    p = np.asarray(points, dtype=float) * (4 / 3, 1)  # points as a number array; the picture is 4 wide and 3 high
    across, down, opening = [], [], []  # iris position inside each eye, and how open it is
    for outer, inner, top, bottom, iris in EYES:  # do this for both eyes
        line = p[inner] - p[outer]  # from corner to corner
        wide = np.hypot(*line) or 1e-6  # the length of the eye; a tiny number avoids dividing by zero
        along, off = line / wide, np.array([-line[1], line[0]]) / wide  # along the eye, and square to it (a tilted head does not matter)
        off = off if off[1] > 0 else -off  # always downwards
        across.append((p[iris] - p[outer]) @ along / wide)  # 0 = at the outer corner, 1 = at the inner corner
        down.append((p[iris] - (p[outer] + p[inner]) / 2) @ off / wide)  # below the line between the corners
        opening.append((p[bottom] - p[top]) @ off / wide)  # the lids follow the eye up and down
    # Looking to one side moves the iris out in one eye and in in the other.
    turn = (across[1] - across[0]) / 2
    side = (blend.get("eyeLookOutLeft", 0) - blend.get("eyeLookInLeft", 0)  # the eyes look to the side: left eye
            # the same for the right eye, then the average
            + blend.get("eyeLookInRight", 0) - blend.get("eyeLookOutRight", 0)) / 2
    up = both("eyeLookUp") - both("eyeLookDown")  # positive when looking up
    left, right = p[list(EYES[0][:2])].mean(0), p[list(EYES[1][:2])].mean(0)  # the middle of each eye
    head = (p[NOSE] - (left + right) / 2) / (np.hypot(*(right - left)) or 1e-6)  # the nose moves in the face when the head turns
    return np.array([turn, np.mean(down), np.mean(opening), side, up, *head, *p[NOSE]])  # the 9 numbers


class Gaze:  # turns face numbers into a point on the screen
    """Calibration samples, the fitted regression and the smoothed gaze point."""

    def __init__(self):  # starts without a calibration
        self.samples = []      # (features, (x, y)) pairs collected while calibrating
        self.target = None     # the dot being looked at now, or None
        self.model = None      # (mean, scale, weights) after fitting
        self.point = None      # the last smoothed gaze point

    def start(self):  # called when the calibration begins
        """Forgets everything to start a new calibration."""
        self.samples, self.target, self.model, self.point = [], None, None, None  # empty everything

    def add(self, feats):  # called for every picture during the calibration
        """Saves one sample for the dot being looked at."""
        if self.target is not None and feats is not None:  # there is a dot and the eyes are open
            self.samples.append((feats, self.target))  # save the numbers together with the dot

    def fit(self):  # called when the calibration ends
        """Fits the regression to the calibration. Returns the average error (share of the screen) or None."""
        samples, dots = list(self.samples), {}  # copy of the samples; samples per dot
        for _, target in samples:  # count the samples of each dot
            dots[target] = dots.get(target, 0) + 1  # one more sample for this dot
        if sum(n >= MIN_SAMPLES for n in dots.values()) < MIN_DOTS:  # not enough dots with enough samples
            return None  # the calibration failed
        return self.solve(samples)  # calculate the model

    def solve(self, samples):  # finds the weights that turn face numbers into a point
        """The ridge regression from [(features, (x, y)), ...]. Returns its average error."""
        x = np.array([f for f, _ in samples])  # inputs: the face numbers
        y = np.array([t for _, t in samples])  # outputs: the dot positions
        mean, scale = x.mean(0), np.maximum(x.std(0), FLOOR)  # used to bring every feature to the same size
        a = np.hstack([np.ones((len(x), 1)), (x - mean) / scale])  # scaled features with a column of 1s for the offset
        penalty = RIDGE * len(x) * np.eye(a.shape[1])  # ridge penalty keeps the weights small
        penalty[0, 0] = 0  # the offset (middle of the screen) is not penalised
        weights = np.linalg.solve(a.T @ a + penalty, a.T @ y)  # solve the ridge regression
        self.model = (mean, scale, weights)  # save the model, start smoothing fresh
        return float(np.sqrt(((a @ weights - y) ** 2).sum(1).mean()))  # average distance between guess and dot

    def predict(self, feats):  # called for every picture after the calibration
        """The smoothed gaze point (x, y) for one face, or None before calibration."""
        if self.model is None or feats is None:  # not calibrated, or the eyes are closed
            return None  # no point
        mean, scale, weights = self.model  # the three saved parts of the model
        raw = np.clip(np.concatenate([[1], (feats - mean) / scale]) @ weights, 0, 1)  # the regression's guess, kept on the screen
        self.point = raw if self.point is None else SMOOTH * raw + (1 - SMOOTH) * self.point  # blend with the last point to steady it
        return round(float(self.point[0]), 4), round(float(self.point[1]), 4)  # the point with 4 decimals


def _self_test():  # tests this file without a camera
    """Checks the calibration on a made-up face."""
    rng = np.random.default_rng(1)  # random numbers that are the same every run
    # A made-up face whose eyes and head move with the gaze, plus noise.
    mix = rng.normal(size=(2, 9))
    # makes the face numbers for a point on the screen
    face = lambda x, y: np.array([x, y]) @ mix + rng.normal(scale=0.03, size=9)
    gaze = Gaze()  # a new gaze object
    gaze.start()  # begin the calibration
    dots = [(x, y) for y in (0.1, 0.5, 0.9) for x in (0.1, 0.5, 0.9)]  # the 9 calibration dots
    for dot in dots[:4]:  # look at the first 4 dots
        gaze.target = dot  # this dot is being looked at
        for _ in range(10):  # 10 samples for each dot
            gaze.add(face(*dot))  # save one sample
    assert gaze.fit() is None  # 4 dots are too few
    for dot in dots[4:]:  # and the other 5
        gaze.target = dot  # this dot is being looked at
        for _ in range(10):  # 10 samples for each dot
            gaze.add(face(*dot))  # save one sample
    gaze.target = None  # no dot is shown any more
    assert gaze.fit() < 0.08  # small error after all 9
    for x, y in ((0.3, 0.7), (0.8, 0.2)):  # look at points that were not calibrated
        gaze.point = None  # forget the last point
        for _ in range(10):  # look at it for 10 pictures
            got = gaze.predict(face(x, y))  # the point that was calculated
        assert abs(got[0] - x) < 0.1 and abs(got[1] - y) < 0.1, got  # it must be close to the real point
    # The real feature function on a face looking straight ahead, and during a blink.
    points = np.full((478, 2), 0.5)
    for outer, inner, top, bottom, iris in EYES:  # place the points of both eyes
        # an open eye with the iris in the middle
        points[[outer, inner, top, bottom, iris]] = [[0.40, 0.5], [0.46, 0.5], [0.43, 0.48], [0.43, 0.52], [0.43, 0.5]]
    f = features(points.tolist(), {})  # calculate the 9 numbers
    # 9 numbers, eyes level, and nothing during a blink
    assert len(f) == len(FLOOR) and np.allclose(f[1], 0) and features(points.tolist(), {"eyeBlinkLeft": 0.9, "eyeBlinkRight": 0.9}) is None
    print("gaze self-test passed")  # all checks passed


if __name__ == "__main__":  # only when this file is run directly
    _self_test()  # run the test

"""Gaze tracking (Lab 7): where on the screen the user is looking, from the face points of MediaPipe Face Landmarker.

No extra library or model: FaceWatcher already finds 478 face points, including both irises (468 and 473).
features() turns one face into 6 numbers: where each iris sits between the eye corners and lids, the eye-look
scores, and where the head is. A short calibration (the user looks at 9 dots) fits a ridge regression from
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
SMOOTH = 0.35     # weight of the newest point; lower is steadier but slower


def features(points, blend):
    """points: 478 face points [x, y] (0..1). blend: blendshape scores. -> 6 numbers, or None during a blink."""
    both = lambda name: (blend.get(name + "Left", 0) + blend.get(name + "Right", 0)) / 2  # average of the left and right eye score
    if both("eyeBlink") > BLINK:  # eyes closed: no reading
        return None
    p = np.asarray(points, dtype=float)  # points as a number array
    across, down = [], []  # iris position inside each eye
    for outer, inner, top, bottom, iris in EYES:
        across.append((p[iris, 0] - p[outer, 0]) / (p[inner, 0] - p[outer, 0] or 1e-6))  # 0 = at the outer corner, 1 = at the inner corner
        down.append((p[iris, 1] - p[top, 1]) / (p[bottom, 1] - p[top, 1] or 1e-6))  # 0 = at the upper lid, 1 = at the lower lid
    # Looking to one side turns one eye out and the other in.
    side = (blend.get("eyeLookOutLeft", 0) - blend.get("eyeLookInLeft", 0)
            + blend.get("eyeLookInRight", 0) - blend.get("eyeLookOutRight", 0)) / 2
    up = both("eyeLookUp") - both("eyeLookDown")  # positive when looking up
    return np.array([np.mean(across), np.mean(down), side, up, p[NOSE, 0], p[NOSE, 1]])  # the 6 numbers


class Gaze:
    """Calibration samples, the fitted regression and the smoothed gaze point."""

    def __init__(self):
        self.samples = []      # (features, (x, y)) pairs collected while calibrating
        self.target = None     # the dot being looked at now, or None
        self.model = None      # (mean, scale, weights) after fitting
        self.point = None      # the last smoothed gaze point

    def start(self):
        """Forgets everything to start a new calibration."""
        self.samples, self.target, self.model, self.point = [], None, None, None

    def add(self, feats):
        """Saves one sample for the dot being looked at."""
        if self.target is not None and feats is not None:
            self.samples.append((feats, self.target))

    def fit(self):
        """Fits the regression to the calibration. Returns the average error (share of the screen) or None."""
        samples, dots = list(self.samples), {}  # copy of the samples; samples per dot
        for _, target in samples:  # count the samples of each dot
            dots[target] = dots.get(target, 0) + 1
        if sum(n >= MIN_SAMPLES for n in dots.values()) < MIN_DOTS:  # not enough dots with enough samples
            return None
        x = np.array([f for f, _ in samples])  # inputs: the face numbers
        y = np.array([t for _, t in samples])  # outputs: the dot positions
        mean, scale = x.mean(0), x.std(0) + 1e-6  # used to bring every feature to the same size
        a = np.hstack([np.ones((len(x), 1)), (x - mean) / scale])  # scaled features with a column of 1s for the offset
        penalty = RIDGE * len(x) * np.eye(a.shape[1])  # ridge penalty keeps the weights small
        penalty[0, 0] = 0  # the offset (middle of the screen) is not penalised
        weights = np.linalg.solve(a.T @ a + penalty, a.T @ y)  # solve the ridge regression
        self.model, self.point = (mean, scale, weights), None  # save the model, start smoothing fresh
        return float(np.sqrt(((a @ weights - y) ** 2).sum(1).mean()))  # average distance between guess and dot

    def predict(self, feats):
        """The smoothed gaze point (x, y) for one face, or None before calibration."""
        if self.model is None or feats is None:
            return None
        mean, scale, weights = self.model
        raw = np.clip(np.concatenate([[1], (feats - mean) / scale]) @ weights, 0, 1)  # the regression's guess, kept on the screen
        self.point = raw if self.point is None else SMOOTH * raw + (1 - SMOOTH) * self.point  # blend with the last point to steady it
        return round(float(self.point[0]), 4), round(float(self.point[1]), 4)


def _self_test():
    """Checks the calibration on a made-up face."""
    rng = np.random.default_rng(1)  # random numbers that are the same every run
    # A made-up face whose eyes and head move with the gaze, plus noise.
    mix = rng.normal(size=(2, 6))
    face = lambda x, y: np.array([x, y]) @ mix + rng.normal(scale=0.03, size=6)
    gaze = Gaze()
    gaze.start()
    dots = [(x, y) for y in (0.1, 0.5, 0.9) for x in (0.1, 0.5, 0.9)]  # the 9 calibration dots
    for dot in dots[:4]:  # look at the first 4 dots
        gaze.target = dot
        for _ in range(10):
            gaze.add(face(*dot))
    assert gaze.fit() is None  # 4 dots are too few
    for dot in dots[4:]:  # and the other 5
        gaze.target = dot
        for _ in range(10):
            gaze.add(face(*dot))
    gaze.target = None
    assert gaze.fit() < 0.08  # small error after all 9
    for x, y in ((0.3, 0.7), (0.8, 0.2)):  # look at points that were not calibrated
        gaze.point = None
        for _ in range(10):
            got = gaze.predict(face(x, y))
        assert abs(got[0] - x) < 0.1 and abs(got[1] - y) < 0.1, got
    # The real feature function on a face looking straight ahead, and during a blink.
    points = np.full((478, 2), 0.5)
    for outer, inner, top, bottom, iris in EYES:
        points[[outer, inner, top, bottom, iris]] = [[0.40, 0.5], [0.46, 0.5], [0.43, 0.48], [0.43, 0.52], [0.43, 0.5]]
    f = features(points.tolist(), {})
    assert np.allclose(f[:2], [0.5, 0.5]) and features(points.tolist(), {"eyeBlinkLeft": 0.9, "eyeBlinkRight": 0.9}) is None
    print("gaze self-test passed")


if __name__ == "__main__":  # only when this file is run directly
    _self_test()

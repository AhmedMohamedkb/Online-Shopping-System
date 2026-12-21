"""Gesture logic, kept apart from the camera so it can be tested on its own.

- PoseTracker turns the 21 MediaPipe hand points into a steady hand shape:
  palm, point, pinch or fist (the four gestures in the NOVA gesture guide).
- StrokeDetector records the path of an open palm while it moves and classifies the
  path with DollarPy ($P point-cloud recognizer): a horizontal line, a vertical line or a
  circle. $P ignores the direction of a stroke, so the direction of a line comes from its
  start and end points.
- The DollarPy templates come from the dataset you record with record_dataset.py
  (04_data/gesture_dataset/<gesture>/sample_NN.mp4, read by video_dataset.py), as in Lab 5.
  A shape with no recorded samples uses a template drawn in code.

Run `python gestures.py` for the self-test.
"""
import math  # distances, sine and cosine

from dollarpy import Point, Recognizer, Template  # the $P gesture recognizer (Lab 5)

# Recorded gesture -> DollarPy shape. Left and right look the same to $P,
# so they share one shape and the direction is read from the start and end points.
GESTURE_SHAPES = {"swipe_right": "line_h", "swipe_left": "line_h",
                  # up and down share a shape too, and the circle has its own
                  "swipe_down": "line_v", "swipe_up": "line_v", "circle": "circle"}

# Numbers of the MediaPipe hand points we use
WRIST, THUMB_TIP, INDEX_MCP, INDEX_TIP, MIDDLE_MCP = 0, 4, 5, 8, 9
FINGERS = ((8, 6), (12, 10), (16, 14), (20, 18))  # (tip, middle joint) of the index, middle, ring and little finger


def _dist(a, b):  # measures how far two points are apart
    """Distance between two (x, y) points."""
    return math.hypot(a[0] - b[0], a[1] - b[1])  # the straight line between them


def to_stroke(p):  # makes a small hand movement bigger
    """Like to_screen, but not cut off at the screen edges: cutting would flatten a circle or bend a swipe."""
    return (p[0] - 0.18) / 0.64, (p[1] - 0.12) / 0.56  # stretch the middle part of the camera picture to 0..1


def to_screen(p):  # turns a place in the camera picture into a place on the screen
    """Maps the comfortable middle of the camera picture onto the whole screen (so the arm moves less)."""
    x, y = to_stroke(p)  # stretch it first
    return min(max(x, 0.0), 1.0), min(max(y, 0.0), 1.0)  # keep it on the screen


def straightness(world, finger):  # measures one finger
    """How straight a finger (0 index .. 3 little finger) is in real space: 1 straight, about 0.5 or less curled.

    Unlike lengths on the picture, this does not change when the finger points at the camera.
    """
    mcp = 5 + 4 * finger  # the finger's knuckle point
    bones = sum(math.dist(world[i], world[i + 1]) for i in range(mcp, mcp + 3))  # length of the 3 finger bones added up
    return math.dist(world[mcp], world[mcp + 3]) / (bones or 1e-6)  # knuckle-to-tip distance / bone length


def raw_pose(lm, pinching=False, world=None):  # names the shape of the hand in one picture
    """Classifies one picture's hand points [(x, y), ...] into a hand shape.

    world: the same points in real space. With it, a finger pointing at the camera (which looks short,
    like a curled one) is not taken for a fist or a pinch.
    """
    size = _dist(lm[WRIST], lm[MIDDLE_MCP]) or 1e-6  # hand size: wrist to middle knuckle
    extended = [_dist(lm[WRIST], lm[tip]) > _dist(lm[WRIST], lm[pip]) * 1.12 for tip, pip in FINGERS]  # a finger is out if its tip is farther from the wrist than its middle joint
    gap = _dist(lm[THUMB_TIP], lm[INDEX_TIP]) / size  # thumb-to-index gap, in hand sizes
    index_curled = _dist(lm[WRIST], lm[INDEX_TIP]) < _dist(lm[WRIST], lm[INDEX_MCP]) * 1.3  # index tip close to the palm
    pinch_ok = True  # a pinch is possible unless real space says no
    if world:  # real-space points are available
        index, others = straightness(world, 0), sum(straightness(world, f) for f in (1, 2, 3)) / 3  # index straightness, and the average of the others
        gap_3d = math.dist(world[THUMB_TIP], world[INDEX_TIP]) / (math.dist(world[WRIST], world[MIDDLE_MCP]) or 1e-6)  # real thumb-index gap
        pinch_ok = gap_3d < (0.6 if pinching else 0.45)  # a pinch needs the real tips close together
        # Not "extended": seen end-on, curled fingers can look long on the picture.
        if not pinch_ok and index > 0.85 and others < 0.8:  # straight index, other fingers curled
            return "point"  # pointing at the camera
        index_curled = index_curled and index < 0.75 and index - others < 0.2  # a fist curls the index like the rest
    if not any(extended) and index_curled:  # no finger out
        return "fist"  # a closed hand
    # Hysteresis: a pinch starts below 0.30 hand sizes and ends above 0.45, so it does not flicker.
    if pinch_ok and gap < (0.45 if pinching else 0.30):
        return "pinch"  # thumb and index together
    if extended[0] and not any(extended[1:]):  # only the index is out
        return "point"  # pointing
    if all(extended):  # all four fingers out
        return "palm"  # an open hand
    return "other"  # any other shape


class PoseTracker:  # makes the hand shape steady
    """Waits until a hand shape is steady, and turns pinch and fist into one-time events."""

    STABLE_FRAMES = 3  # pictures in a row a new shape must be seen
    SLOW_FRAME = 0.09  # with a slow camera (dim room) two pictures are enough, or every action would feel late
    FIST_HOLD = 0.35  # seconds a fist must be held before it counts as "back"
    FIST_HOLD_AFTER_POINT = 0.7  # longer right after pointing, so a wobbling finger does not go back
    POINT_MEMORY = 1.0  # seconds since the last point that count as "right after"

    def __init__(self):  # starts without a hand
        self.pose = "none"  # the current steady shape
        self._candidate, self._count, self._before = "none", 0, None  # the newest raw shape, how many times in a row, time of the last picture
        self._fist_since, self._fist_fired = None, False  # when the fist started, and whether "back" was already sent
        self._last_point, self._fist_hold = -10.0, self.FIST_HOLD  # when the hand last pointed, and the fist time needed now

    def update(self, lm, t, world=None):  # called for every picture
        """Returns (steady shape, event) where event is 'pinch', 'fist' or None."""
        raw = raw_pose(lm, pinching=self.pose == "pinch", world=world) if lm else "none"  # this picture's shape ("none" without a hand)
        if raw == self._candidate:  # same as last picture: count it
            self._count += 1  # one more picture with this shape
        else:  # a new shape: start counting again
            self._candidate, self._count = raw, 1  # count from 1 again
        slow = self._before is not None and t - self._before > self.SLOW_FRAME  # the camera is slow
        self._before = t  # the time of this picture
        needed = 2 if slow else self.STABLE_FRAMES  # pictures needed to accept the shape
        event = None  # nothing happened yet
        if raw == "point":  # remember when the hand pointed
            self._last_point = t  # the time of the last point
        if self._count >= needed and raw != self.pose:  # the shape is steady and different from before
            if raw == "pinch":  # a new pinch is an event
                event = "pinch"  # tell the store to select
            self.pose = raw  # this is the shape now
            if raw == "fist":  # a new fist: choose how long it must be held
                after_point = t - self._last_point < self.POINT_MEMORY  # it pointed a moment ago
                # then the fist needs more time
                self._fist_hold = self.FIST_HOLD_AFTER_POINT if after_point else self.FIST_HOLD
            self._fist_since, self._fist_fired = (t if raw == "fist" else None), False  # start the fist timer (or clear it)
        if self.pose == "fist" and not self._fist_fired and t - self._fist_since >= self._fist_hold:  # fist held long enough
            self._fist_fired = True  # send "back" only once per fist
            event = "fist"  # tell the store to go back
        return self.pose, event  # give back both


class SmoothCursor:  # makes the cursor calm
    """Smooth when the hand is slow, quick when it is fast (a One Euro filter), at any camera speed.

    The cursor follows the palm or the fingertip. Switching between them, or letting go of a pinch,
    glides over instead of jumping.
    """

    MIN_CUTOFF, SPEED_GAIN = 1.2, 4.0  # lower cutoff: steadier; higher gain: less lag in fast movements
    GLIDE = 0.2  # seconds to glide over after switching between palm and fingertip

    def __init__(self):  # starts without a place
        self.pos = None  # the smoothed cursor position
        self._raw = self._t = self._anchor = None  # last raw position, its time, and which hand part is followed
        self._speed, self._offset = 0.0, (0.0, 0.0)  # smoothed speed, and the gap still to glide over

    def hold(self):  # stops the cursor
        """Stay here; the next move glides on from this place."""
        self._anchor = None  # the next place counts as a new start

    def move(self, target, anchor, t):  # called for every picture
        """Moves the cursor toward target (x, y). anchor: the hand part followed ("palm" or "tip")."""
        if self.pos is None:  # first position: jump straight there
            self.pos, self._raw, self._t, self._anchor = target, target, t, anchor  # start at this place
            return  # done for this picture
        dt = max(t - self._t, 1e-3)  # time since the last update
        if anchor != self._anchor:  # switched to another hand part
            self._offset = (self.pos[0] - target[0], self.pos[1] - target[1])  # keep the cursor where it is for now
            self._raw, self._speed, self._anchor = target, 0.0, anchor  # start again from the new hand part
        else:
            fade = math.exp(-dt / self.GLIDE)  # shrink the gap a little every picture
            self._offset = (self._offset[0] * fade, self._offset[1] * fade)  # make the remaining distance smaller
        self._speed += self._alpha(1.5, dt) * (_dist(target, self._raw) / dt - self._speed)  # smoothed hand speed
        self._raw, self._t = target, t  # remember the place and the time
        a = self._alpha(self.MIN_CUTOFF + self.SPEED_GAIN * self._speed, dt)  # faster hand -> follow more quickly
        self.pos = tuple(p + a * (g + o - p) for p, g, o in zip(self.pos, target, self._offset))  # move part of the way

    @staticmethod  # needs nothing from the object itself
    def _alpha(cutoff, dt):  # calculates how fast to follow
        """How much of the way to move in one step, for a filter cutoff frequency."""
        return 1 / (1 + 1 / (2 * math.pi * cutoff * dt))  # a number between 0 and 1


class PinchGuard:  # protects the cursor during a pinch
    """Notices the thumb and index closing, before the pinch itself is recognized.

    Closing the hand pulls it down, which would move the cursor and could count as a swipe down. While
    update() returns True the cursor must stay where it was and swipes do not count. It looks for the gap
    getting smaller, not just small, because the gap also looks small when pointing at the camera.
    """

    CLOSING, OPEN, DROP = 0.65, 0.80, 0.20  # thumb-index gaps in hand sizes
    WINDOW = 0.8   # seconds in which the gap has to shrink by DROP
    TIMEOUT = 0.8  # stop waiting if no pinch follows

    def __init__(self):  # starts with an empty memory
        self._gaps, self._since = [], None  # recent (gap, time) values; when closing started

    def update(self, lm, pose, t):  # called for every picture
        """True while the hand is closing into a pinch."""
        if not lm:  # no hand: reset
            self._gaps, self._since = [], None  # forget everything
            return False  # not closing
        gap = _dist(lm[THUMB_TIP], lm[INDEX_TIP]) / (_dist(lm[WRIST], lm[MIDDLE_MCP]) or 1e-6)  # gap in hand sizes
        self._gaps = [(g, at) for g, at in self._gaps if t - at <= self.WINDOW] + [(gap, t)]  # keep only the last WINDOW seconds
        if self._since is not None:  # already closing
            if pose == "pinch":  # pinching: keep the guard on
                self._since = t  # start the time again
            elif gap > self.OPEN or t - self._since > self.TIMEOUT:  # opened again, or no pinch came
                self._gaps, self._since = [(gap, t)], None  # the guard ends
        elif pose == "pinch" or (gap < self.CLOSING and max(g for g, _ in self._gaps) - gap > self.DROP):  # small gap that shrank quickly
            self._since = t  # the guard begins
        return self._since is not None  # True while it is on


def _line(x0, y0, x1, y1, n=24, bend=0.0):  # draws a line for a template
    """DollarPy points along a straight (or slightly bent) line."""
    pts = []  # the points of the line
    for i in range(n):  # make n points
        t = i / (n - 1)  # 0 at the start, 1 at the end
        off = bend * math.sin(math.pi * t)  # a swipe made by turning the arm is a shallow arc
        dx, dy = x1 - x0, y1 - y0  # line direction
        length = math.hypot(dx, dy)  # how long the line is
        nx, ny = -dy / length, dx / length  # direction square to the line, for the bend
        pts.append(Point(1 + x0 + dx * t + nx * off, 1 + y0 + dy * t + ny * off, 1))  # +1 keeps coordinates positive; 1 = stroke number
    return pts  # give back the points


def _circle(n=32, wide=1.0):  # draws a circle for a template
    """DollarPy points around a circle (narrower when wide < 1)."""
    # a point on the circle
    return [Point(1.5 + 0.5 * wide * math.cos(2 * math.pi * i / n), 1.5 + 0.5 * math.sin(2 * math.pi * i / n), 1)
            for i in range(n + 1)]  # all the way round and back to the start


SYNTHETIC_TEMPLATES = [  # templates drawn in code, used when nothing was recorded
    *(Template("line_h", _line(0, 0, 1, s, bend=b)) for s in (0, 0.12, -0.12) for b in (0, 0.1, -0.1)),  # horizontal lines, a bit tilted or bent
    *(Template("line_v", _line(0, 0, s, 1, bend=b)) for s in (0, 0.12, -0.12) for b in (0, 0.1, -0.1)),  # vertical lines, a bit tilted or bent
    *(Template("circle", _circle(wide=w)) for w in (1, 0.85, 0.7)),  # circles (screen units are taller than wide)
]


def to_points(points):  # changes our points into DollarPy points
    """[(x, y), ...] in screen coordinates -> DollarPy Points (one stroke), as in Lab 5."""
    return [Point(1 + x, 1 + y, 1) for x, y in points]  # one DollarPy point for each of ours


def build_templates(samples):  # makes the examples that movements are compared with
    """DollarPy templates from recorded samples, plus code-drawn ones for shapes nobody recorded."""
    templates = [Template(GESTURE_SHAPES[g], to_points(pts)) for g, runs in samples.items() for pts in runs]  # one template per recorded sample
    recorded = {GESTURE_SHAPES[g] for g in samples}  # shapes that have recordings
    # Drawn circles always help: hand-made ones differ a lot, and a few recordings do not cover that.
    templates += [t for t in SYNTHETIC_TEMPLATES if t.name not in recorded or t.name == "circle"]
    return templates  # give back all templates


class StrokeDetector:  # finds movements of the open hand
    """Cuts open-palm movements into strokes and classifies them with DollarPy."""

    # Tuned on 25 recorded swipes and circles run through this class.
    START_SPEED = 0.5   # screen widths per second to start a stroke
    STOP_SPEED = 0.25   # below this speed for STOP_TIME the stroke ends
    STOP_TIME = 0.2  # seconds
    GRACE = 0.6         # seconds the hand may be lost in the middle of a stroke (a fast hand blurs)
    WAY_BACK = 1.5      # seconds after a swipe in which the opposite swipe is only the hand coming back
    # the opposite of each swipe
    OPPOSITE = {"swipe_left": "swipe_right", "swipe_right": "swipe_left", "swipe_up": "swipe_down", "swipe_down": "swipe_up"}
    MIN_LENGTH = 0.22   # shorter paths are hand shaking, not gestures
    MAX_DURATION = 3.2  # a stroke is ended after this many seconds
    MIN_SCORE = 0.80    # lowest DollarPy score accepted for a line
    # $P scores two hand-drawn circles far lower than two lines, while a line against a circle scores about 0.
    MIN_SCORE_CIRCLE = 0.35
    COOLDOWN = 0.5      # seconds after a stroke before a new one can start

    def __init__(self, templates=None):  # starts without a movement
        self.templates = templates if templates is not None else SYNTHETIC_TEMPLATES  # the templates to compare with
        self._path, self._prev, self._slow_since = None, None, None  # stroke in progress, previous position, when it slowed down
        self._cooldown_until = 0.0  # no new stroke before this time
        self._last = (None, -9.0)  # the last swipe and when

    def update(self, pos, pose, t):  # called for every picture
        """pos: (x, y) of the palm in screen coordinates (0..1). Returns a gesture dict or None."""
        if pose != "palm" or pos is None:  # strokes are only made with an open palm
            if pos and pose in ("pinch", "point", "fist"):  # the hand was changing shape, not swiping
                self._prev = None  # forget the last place
                return self.cancel()  # no gesture
            if self._path and t - self._path[-1][1] <= self.GRACE:  # the hand was there a very short time ago
                return None  # lost for a moment: wait for it to come back
            self._prev = None  # forget the last place
            return self._finish(t) if self._path else None  # lost for good: end the stroke
        prev, self._prev = self._prev, (pos, t)  # remember this position for next time
        if prev is None or t <= prev[1]:  # need two positions to know the speed
            return None  # no gesture yet
        speed = _dist(pos, prev[0]) / (t - prev[1])  # screen widths per second
        if self._path is None:  # no stroke yet
            if speed > self.START_SPEED and t >= self._cooldown_until:  # fast enough: start one
                self._path = [(prev[0], prev[1]), (pos, t)]  # the first two places of the movement
            return None  # no gesture yet
        self._path.append((pos, t))  # add the position to the stroke
        if speed < self.STOP_SPEED:  # slowing down
            self._slow_since = self._slow_since or t  # since when it is slow
            if t - self._slow_since >= self.STOP_TIME:  # slow long enough: the stroke is over
                return self._finish(t)  # give back the gesture
        else:
            self._slow_since = None  # it is fast again
        if t - self._path[0][1] > self.MAX_DURATION:  # too long: end it
            return self._finish(t)  # give back the gesture
        return None  # the movement goes on

    def travelled(self):  # how far the hand went
        """Length of the movement in progress, in screen widths."""
        # add up all the small steps
        return sum(_dist(a[0], b[0]) for a, b in zip(self._path, self._path[1:])) if self._path else 0.0

    def cancel(self):  # stops without a gesture
        """Forgets the movement in progress."""
        self._path, self._slow_since = None, None  # forget the path

    def _finish(self, t):  # called when the hand stops
        """Ends the stroke and classifies it."""
        path, self._path, self._slow_since = self._path, None, None  # take the path and make room for the next one
        self._cooldown_until = t + self.COOLDOWN  # short pause before the next stroke
        return self._no_way_back(self.on_stroke([p for p, _ in path]), path[0][1], t)  # name it, and leave out the way back

    def _no_way_back(self, result, began, t):  # a hand has to come back after a swipe
        """Drops a movement that only brings the hand back after a swipe."""
        if not isinstance(result, dict):  # it is not a gesture with a name
            return result  # a subclass that collects the path itself
        name, at = self._last  # the last swipe and its time
        if name and began - at < self.WAY_BACK and result["name"] in (self.OPPOSITE[name], "unrecognized"):  # opposite swipe right after a swipe
            self._last = (None, -9.0)  # the way back is over
            return None  # no gesture
        self._last = (result["name"], t) if result["name"] in self.OPPOSITE else (None, -9.0)  # remember swipes only
        return result  # give back the gesture

    def on_stroke(self, points):  # decides what to do with a path
        """Called with each finished stroke. The recorder overrides this to save the points."""
        return self.classify(points)  # find its name

    def classify(self, points):  # finds the name of a path
        """DollarPy result for a path: {"name", "shape", "score"}, "unrecognized", or None for small movements."""
        length = sum(_dist(a, b) for a, b in zip(points, points[1:]))  # path length
        if len(points) < 4 or length < self.MIN_LENGTH:  # too short to be a gesture
            return None  # no gesture
        # dollarpy adds points to the templates it is given, so without copies it gets slower every time.
        templates = [Template(t.name, list(t)) for t in self.templates]
        shape, score = Recognizer(templates).recognize(to_points(points))  # the best matching shape and its score
        if shape is None or score < (self.MIN_SCORE_CIRCLE if shape == "circle" else self.MIN_SCORE):  # not a good match
            # Only a large deliberate movement is reported as "not recognized"; small ones are ignored.
            return {"name": "unrecognized", "score": round(score, 2)} if length > 0.4 else None
        dx, dy = points[-1][0] - points[0][0], points[-1][1] - points[0][1]  # from the start to the end
        if shape == "line_h":  # a line to the side
            name = "swipe_right" if dx > 0 else "swipe_left"  # the direction gives the name
        elif shape == "line_v":  # a line up or down
            name = "swipe_down" if dy > 0 else "swipe_up"  # the direction gives the name
        else:
            name = "circle"  # it is round
        return {"name": name, "shape": shape, "score": round(score, 2)}  # the name, the shape and how sure it is


def _self_test():  # tests this file without a camera
    """Checks the shapes and strokes on made-up hands."""
    import random  # random noise for the test
    random.seed(4)  # the same noise every run
    det = StrokeDetector(SYNTHETIC_TEMPLATES)  # fixed templates, so the test does not depend on the dataset

    def noisy(pts, amount=0.012):  # makes a path less perfect
        """The points with a little random shake."""
        # move every point a little
        return [(x + random.uniform(-amount, amount), y + random.uniform(-amount, amount)) for x, y in pts]

    def line(x0, y0, x1, y1, n=14):  # makes a straight path
        """n points on a straight line."""
        # the points from start to end
        return [(x0 + (x1 - x0) * i / (n - 1), y0 + (y1 - y0) * i / (n - 1)) for i in range(n)]

    cases = {  # expected name -> path
        "swipe_right": line(0.2, 0.5, 0.7, 0.53),  # a line to the right
        "swipe_left": line(0.75, 0.4, 0.25, 0.45),  # a line to the left
        "swipe_down": line(0.5, 0.2, 0.47, 0.7),  # a line down
        "swipe_up": line(0.4, 0.8, 0.43, 0.35),  # a line up
        "circle": [(0.5 + 0.2 * math.cos(a / 10), 0.5 + 0.2 * math.sin(a / 10)) for a in range(64)],  # points round a circle
    }
    for expected, pts in cases.items():  # test every path
        got = det.classify(noisy(pts))  # find its name
        assert got and got["name"] == expected, (expected, got)  # it must be the right one
    assert det.classify(line(0.5, 0.5, 0.55, 0.5)) is None, "jitter must be ignored"  # a tiny movement is no gesture

    # Cutting strokes from timed samples: a fast right swipe of an open palm.
    det, out = StrokeDetector(SYNTHETIC_TEMPLATES), None
    # stand still, move to the right, stand still
    samples = [(0.2, 0.5)] * 3 + line(0.2, 0.5, 0.75, 0.5, 12) + [(0.75, 0.5)] * 12
    for i, p in enumerate(samples):  # go through the points
        out = det.update(p, "palm", i / 30) or out  # 30 pictures a second
    assert out and out["name"] == "swipe_right", out  # it was a swipe to the right

    # Shapes from simple made-up hands (y grows downwards, wrist at the bottom).
    def hand(tips_out, thumb=(0.38, 0.62)):
        """21 points of a hand; tips_out says which fingers are out."""
        lm = [(0.5, 0.9)] * 21  # all points start at the wrist
        lm[WRIST], lm[MIDDLE_MCP], lm[THUMB_TIP] = (0.5, 0.9), (0.5, 0.65), thumb  # place the wrist, the palm and the thumb
        for k, ((tip, pip), x) in enumerate(zip(FINGERS, (0.44, 0.5, 0.56, 0.62))):  # do it for four fingers
            lm[tip - 3] = (x, 0.66)       # knuckle
            lm[pip] = (x, 0.55)           # middle joint
            lm[tip] = (x, 0.38) if tips_out[k] else (x, 0.7)  # tip up (out) or down (curled)
        return lm  # give back the hand

    assert raw_pose(hand([1, 1, 1, 1])) == "palm"  # four fingers out
    assert raw_pose(hand([1, 0, 0, 0])) == "point"  # only the index out
    assert raw_pose(hand([0, 0, 0, 0])) == "fist"  # no finger out
    assert raw_pose(hand([1, 1, 1, 1], thumb=(0.445, 0.40))) == "pinch"  # the thumb touches the index

    # The same fist-like picture, told apart by the real-space finger shapes.
    def hand_3d(tips_out):
        """Real-space points of a hand; tips_out says which fingers are straight."""
        w = [(0.0, 0.0, 0.0)] * 21  # all points start at the same place
        w[THUMB_TIP] = (-0.03, -0.07, -0.02)  # place the thumb
        for k in range(4):  # do it for four fingers
            x, m = 0.02 * k - 0.03, 5 + 4 * k  # its place from left to right, and its first point
            # a straight finger
            joints = ((0, 0), (0, -0.04), (0, -0.065), (0, -0.085)) if tips_out[k] else \
                     ((0, 0), (0, -0.04), (0.02, -0.035), (0.02, -0.015))  # or a curled one
            for j, (dy, dz) in enumerate(joints):  # its four points
                w[m + j] = (x, -0.09 + dy, dz)  # place each one
        return w  # give back the hand

    flat = hand([0, 0, 0, 0])  # on the picture it looks like a fist
    assert raw_pose(flat, world=hand_3d([0, 0, 0, 0])) == "fist"  # it really is a fist
    assert raw_pose(flat, world=hand_3d([1, 0, 0, 0])) == "point"  # it is a finger that points at the camera
    # the thumb is close, but it is still pointing
    assert raw_pose(hand([0, 0, 0, 0], thumb=(0.44, 0.69)), world=hand_3d([1, 0, 0, 0])) == "point", "not a pinch"
    # A real fist after pointing still goes back, only a little later; a short flicker does not.
    for frames, expected in ((8, 0), (30, 1)):  # 8 pictures are too short and 30 are enough
        tracker, events = PoseTracker(), []  # a new tracker
        for i in range(10 + frames):  # 10 pictures of pointing, then the fist
            shape = [1, 0, 0, 0] if i < 10 else [0, 0, 0, 0]  # which fingers are out
            events.append(tracker.update(flat, i / 30, hand_3d(shape))[1])  # save the event
        assert events.count("fist") == expected, (frames, events)  # the number of fists must be right

    tracker, events = PoseTracker(), []  # a new tracker
    for i in range(6):  # a pinch held for 6 pictures gives one event only
        events.append(tracker.update(hand([1, 1, 1, 1], thumb=(0.445, 0.40)), i / 30)[1])  # save the event
    assert events.count("pinch") == 1, events  # only one pinch

    # Closing an open palm while it sinks: the guard starts before the pinch, and it is not a swipe down.
    guard, poses, strokes, first, pinch_at = PinchGuard(), PoseTracker(), StrokeDetector(SYNTHETIC_TEMPLATES), None, None
    for i in range(14):  # 14 pictures
        k = min(max(i - 4, 0) / 5, 1)  # 0 = open, 1 = closed
        # the hand sinks while the thumb comes closer
        t, lm = i / 10, [(x, y + 0.3 * k) for x, y in hand([1, 1, 1, 1], thumb=(0.2 + 0.235 * k, 0.6 - 0.2 * k))]
        pose, event = poses.update(lm, t)  # the shape in this picture
        closing = guard.update(lm, pose, t)  # is it closing
        if closing and first is None:  # the first time
            first = i  # remember the picture
        if event == "pinch":  # the pinch was found
            pinch_at = i  # remember the picture
        # a closing hand makes no movement
        got = strokes.cancel() if closing else strokes.update(to_stroke(lm[MIDDLE_MCP]), pose, t)
        assert got is None, got  # it must never be a swipe
    # the guard was earlier than the pinch
    assert first is not None and pinch_at is not None and first < pinch_at, (first, pinch_at)
    print("gestures self-test passed")  # all checks passed


if __name__ == "__main__":  # only when this file is run directly
    _self_test()  # run the test

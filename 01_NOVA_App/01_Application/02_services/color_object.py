"""Follows one colored object (the control object) in the laptop camera's picture by its color.

learn() compares the object's colors with everything else in view (room, clothes, face, empty hand), so a color that is
also in the background does not count. It needs no neural network: finding the object takes a few milliseconds.

Only the color table is saved (04_data/control_object.npz), never a picture.   Self-test: python color_object.py
"""
import cv2  # OpenCV: color conversion and shape finding
import numpy as np  # math on arrays

from paths import DATA  # the data folder

FILE = DATA / "control_object.npz"  # where the learned color table is saved
SIZE = (320, 240)        # pictures are searched at this size
BINS = (8, 32, 32)       # color table size: brightness, green-red, blue-yellow (Lab); color counts more than brightness
BOX = (0.43, 0.25, 0.57, 0.75)  # where the object is held while its color is learned (x0, y0, x1, y1)
MAYBE = 0.4              # pixels this likely to belong to it count when they touch sure ones
SURE = 0.75              # a color surely belongs to the object above this score
DIRECTIONS = ("up", "down", "left", "right")  # the four moves
DEFAULT_FIT = {"home": (.5, .55), "up": (0, -.3), "down": (0, .3), "left": (-.35, 0), "right": (.35, 0)}  # used when no moves were practised
MIN_AREA = 0.0015        # smallest object, as a share of the picture
MAX_AREA = 0.08          # and the largest: a wall or a shirt is not something in the hand
HUE, GREY = 16, 15       # its shade may differ this many degrees; colors weaker than GREY are nobody's color
LOST = 0.6               # seconds in which it is looked for near its last place first


def _bins(frame):  # turns the colors of a picture into table positions
    """The color table cell of every pixel: three arrays (brightness, green-red, blue-yellow)."""
    lab = cv2.cvtColor(cv2.GaussianBlur(cv2.resize(frame, SIZE), (5, 5), 0), cv2.COLOR_BGR2LAB).astype(int)  # small, softened, in Lab colors
    return tuple(lab[..., k] * BINS[k] // 256 for k in range(3))  # 0..255 -> table index


def _count(bins, mask=None):  # counts the colors of a picture
    """How many pixels fall in each table cell (only inside mask, if given)."""
    table = np.zeros(BINS, np.float64)  # an empty color table
    picked = tuple(b[mask] if mask is not None else b.ravel() for b in bins)  # the pixels that count
    np.add.at(table, picked, 1)  # add 1 for every pixel
    return table  # give back the counts


def _box_mask():  # marks where the object is held
    """True inside BOX, where the object is held while learning."""
    w, h = SIZE  # the width and height of the search picture
    mask = np.zeros((h, w), bool)  # everything starts as "outside"
    mask[int(BOX[1] * h):int(BOX[3] * h), int(BOX[0] * w):int(BOX[2] * w)] = True  # the box is "inside"
    return mask  # give back the marked picture


def _wide(table, sides=(.35, .5, .5)):  # makes a color table more tolerant
    """Spreads a color table to its neighbours: the same object is a little lighter, darker or warmer elsewhere."""
    for axis, side in enumerate(sides):  # for each of the three color directions
        up, down = np.zeros_like(table), np.zeros_like(table)  # empty tables for the two neighbours
        cut = lambda lo, hi: tuple(slice(lo, hi) if k == axis else slice(None) for k in range(3))  # a slice along one axis
        up[cut(1, None)], down[cut(None, -1)] = table[cut(None, -1)], table[cut(1, None)]  # the table shifted one cell each way
        table = np.maximum(table, side * np.maximum(up, down))  # a cell gets part of its neighbour's value
    return table  # give back the wider table


def _shades():  # the shade of every table cell
    """The hue (degrees) and strength of every color in the table."""
    a, b = ((np.arange(BINS[k]) + 0.5) * 256 / BINS[k] - 128 for k in (1, 2))  # centre of each cell, -128..128
    a, b = np.meshgrid(a, b, indexing="ij")  # every combination of the two color directions
    return np.degrees(np.arctan2(b, a)), np.hypot(a, b)  # angle = hue, distance = strength


def only_hue(table, centre):  # removes all other shades
    """Keeps the shades around one hue. Spreading a green also reaches beige and tan, which skin, wood and a wall in
    lamp light have too."""
    hue, strength = _shades()  # the shade and strength of every cell
    off = np.abs((hue - centre + 180) % 360 - 180)  # how far each hue is from the centre hue
    return table * ((off <= HUE) & (strength >= GREY))  # zero for other hues and greys


class Learner:  # learns the object's color
    """Collects colors: room() without the object, held() with the object inside BOX, more() while it is followed."""

    def __init__(self):  # starts with empty counts
        self.other, self.obj = np.zeros(BINS), np.zeros(BINS)  # color counts of the room, and of the object
        self.rooms = self.helds = 0  # how many pictures of each

    def room(self, frame):  # called while the object is not in the picture
        """Adds a picture without the object."""
        self.other += _count(_bins(frame))  # count the colors of the room
        self.rooms += 1  # one more picture of the room

    def held(self, frame):  # called while the object is held in the box
        """Adds a picture with the object held in BOX."""
        self.obj += _count(_bins(frame), _box_mask())  # count only the colors in the box
        self.helds += 1  # one more picture of the object

    def more(self, frame, thing):  # called while the object is being moved
        """Learns the object's color in this light and angle too, from just around where it was found."""
        if thing.last_mask is None:  # not found in this picture
            return  # nothing to learn
        around = cv2.dilate(thing.last_mask, np.ones((5, 5), np.uint8)).astype(bool)  # the object plus a small border
        bins = _bins(frame)  # the color cell of every pixel
        rare = self.other[bins] / max(self.rooms, 1) < 8  # colors the room has too are never added
        self.obj += _count(bins, around & rare)  # count the object's colors
        self.helds += 1  # one more picture of the object

    def table(self):  # makes the final color table
        """For every color, how surely it belongs to the object (0..1)."""
        # Pixels per picture: the box is part of the picture, so room, face or clothes behind it can never reach SURE.
        obj, other = self.obj / max(self.helds, 1), self.other / max(self.rooms, 1)
        other = _wide(other, (.8, 1, 1)) * 1.5  # the room's colors shift with the light as well: keep clear of them
        obj = np.maximum(obj - other, 0)        # what is left is really the object, not the room seen inside the box
        obj = np.where(obj < obj.sum() * 0.002, 0, obj)  # a few stray pixels are not its color
        hue, strength = _shades()  # the shade and strength of every cell
        weight = obj.sum(0) * strength  # how much each shade counts
        x, y = (weight * np.cos(np.radians(hue))).sum(), (weight * np.sin(np.radians(hue))).sum()  # average hue as a direction
        obj = _wide(obj)  # allow small color changes
        table = obj / (obj + other + 0.4)  # share that belongs to the object
        return only_hue(table, np.degrees(np.arctan2(y, x)))  # keep only the object's main hue


def learn(without, with_object):  # learns from pictures that were saved before
    """A table from lists of pictures: without the object, and with it held inside BOX."""
    learner = Learner()  # a new learner
    for f in without:  # every picture without the object
        learner.room(f)  # learn the room
    for f in with_object:  # every picture with the object
        learner.held(f)  # learn the object
    return learner.table()  # give back the color table


class ColorObject:  # finds the object in pictures
    """find(frame, t) -> {"x", "y", "angle", "area"} (positions 0..1) or None when the object is not in view."""

    def __init__(self, table, fit=None):  # receives the learned colors
        self.table = table  # the color table
        self.fit = fit  # this person's home and four directions (learn_moves), or None
        self.last, self.seen_at, self.last_mask = None, -9.0, None  # last place, when, and its pixels

    @classmethod  # called on the class itself, without an object
    def load(cls):  # opens the saved file
        """The saved object, or None if no color was learned."""
        if not FILE.exists():  # no file
            return None  # nothing was learned
        with np.load(FILE) as f:  # open the file
            # read the colors, and the moves if they were practised
            return cls(f["table"], {k: f[k] for k in DEFAULT_FIT} if "home" in f.files else None)

    def save(self):  # writes the file
        """Saves the color table (and the practised moves)."""
        np.savez_compressed(FILE, table=self.table, **(self.fit or {}))  # save everything in one small file

    def find(self, frame, t, avoid=()):  # looks for the object in one picture
        """avoid: [(x, y), ...] of things of the same color that only stand or hang there."""
        score = self.table[_bins(frame)]  # how likely each pixel belongs to the object
        # Clear pixels (SURE) start an object, less clear ones next to them (MAYBE) belong to it: a blurred or shaded
        # part of it does not make it disappear.
        mask = (score > MAYBE).astype(np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))  # remove single stray pixels
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))  # join parts that fingers split in two
        count, labels, stats, centres = cv2.connectedComponentsWithStats(mask)  # separate blobs
        sure = np.bincount(labels[score > SURE], minlength=count)  # sure pixels in each blob
        w, h = SIZE  # the width and height of the search picture
        following = self.last is not None and t - self.seen_at < LOST  # we saw it a moment ago
        best, best_score = None, 0.0  # the best blob so far
        for i in range(1, count):  # every blob (0 is the background)
            area = stats[i, cv2.CC_STAT_AREA] / (w * h)  # its size as a share of the picture
            x, y = centres[i][0] / w, centres[i][1] / h  # its centre (0..1)
            if area > MAX_AREA or any(np.hypot(x - ax, y - ay) < 0.05 for ax, ay in avoid):  # too big, or a thing that stands there
                continue  # go to the next blob
            away = np.hypot(x - self.last["x"], y - self.last["y"]) if following else 9.0  # distance from the last place
            near = away < 0.25  # close to its last place
            if following and away > 0.3 and t - self.seen_at < 0.3:  # it jumped too far in a very short time
                continue  # nobody is that fast: it is something else
            if area < MIN_AREA * (0.4 if near else 1) or sure[i] < (4 if near else MIN_AREA * w * h * 0.5):  # too small or not sure enough
                continue  # go to the next blob
            value = area * (1 / (1 + 4 * away) if following else 1)  # bigger and closer to the last place is better
            if value > best_score:  # better than the others
                best, best_score = (i, x, y, area), value  # remember this one
        if best is None:  # not found
            self.last_mask = None  # no pixels
            return None  # nothing found
        i, x, y, area = best  # the blob that won
        self.last_mask = (labels == i).astype(np.uint8)  # its pixels
        ys, xs = np.where(labels == i)  # the position of each of its pixels
        dx, dy = xs - xs.mean(), ys - ys.mean()  # the distance of each pixel from the middle
        angle = 0.5 * np.degrees(np.arctan2(2 * (dx * dy).mean(), (dx * dx).mean() - (dy * dy).mean()))  # direction of its long side
        # remember its place, angle and size
        self.last, self.seen_at = {"x": float(x), "y": float(y), "angle": float(angle), "area": float(area)}, t
        return self.last  # give it back


class Moves:  # turns movement into up, down, left and right
    """The object as a joystick: a home spot, and one learned direction each for up, down, left and right.

    A move counts when the object gets well on its way to one of the four end spots. It has to be home again before
    the next move counts, so the way back, however long it rested out there, is never a move.
    """

    OUT = 0.55       # this far towards an end spot (1 = there) is a move ...
    HOME = 0.35      # ... and closer than this to home in every direction is home
    ALIKE = 0.8      # how well the direction must fit (cosine): in between two directions is no move
    HOLD = 0.1       # seconds it must be out there: something passing through on its way out of view is not a move
    DRIFT = 0.1      # home follows a person who sits a little differently, at most this far

    def __init__(self, fit=None):  # receives the practised moves
        fit = fit or DEFAULT_FIT  # use the normal moves if none were practised
        self.home = np.array(fit["home"], float)  # current home spot
        self.start = self.home.copy()  # the learned home spot
        self.ends = np.array([fit[d] for d in DIRECTIONS], float)  # vectors from home to the end spots
        self.stick, self.armed, self.out = (0.0, 0.0), False, None  # joystick value; ready for a move; (direction, since when) out there

    def lost(self):  # called when the object is gone
        """Out of view: it has to come home before a move counts."""
        self.armed, self.out, self.stick = False, None, (0.0, 0.0)  # not ready, not out there, joystick in the middle

    def update(self, x, y, t):  # called for every picture
        """The object is at (x, y): returns "up" / "down" / "left" / "right" when a move is made, else None."""
        away = np.array([x, y]) - self.home  # from home to the object
        lengths = np.linalg.norm(self.ends, axis=1)  # how far each end spot is from home
        far = self.ends @ away / lengths ** 2                          # 1 = at that end spot
        fits = self.ends @ away / lengths / (np.linalg.norm(away) + 1e-9)  # how well the direction matches each move
        k = int(np.argmax(fits))  # the best matching direction
        up, down, left, right = np.clip(far, 0, 1)  # how far it is in each direction, from 0 to 1
        self.stick = (round(float(right - left), 2), round(float(down - up), 2))  # joystick x, y from -1 to 1
        if far.max() < self.HOME:  # at home
            self.armed, self.out = True, None  # ready for the next move
            self.home = np.clip(self.home + 0.02 * away, self.start - self.DRIFT, self.start + self.DRIFT)  # follow the person slowly
            return None  # no move
        if not self.armed or far[k] < self.OUT or fits[k] < self.ALIKE:  # not ready, not far enough, or unclear direction
            self.out = None  # forget that it was out there
            return None  # no move
        if self.out is None or self.out[0] != k:  # just arrived out there
            self.out = (k, t)  # remember the direction and the time
        if t - self.out[1] < self.HOLD:  # not long enough yet
            return None  # no move yet
        self.armed, self.out = False, None  # the move counts; it must come home before the next
        return DIRECTIONS[k]  # give back the name of the move


class Controller:  # decides who controls the store: the object or the hand
    """The control object from picture to picture: is it in the hand, and which move did it make?"""

    APPEAR = 4    # pictures in a row before it takes over from the hand
    GONE = 1.0    # seconds out of view before the hand takes over again
    MOVED = 0.05  # it must have travelled this far first: a green picture on the wall never does, a thing picked up does
    WAITS, STILL = 2.0, 0.015  # not in use and this still for so many seconds: remembered as part of the room
    STANDS, BARELY = 6.0, 0.02  # moving less than this for so many seconds: it lies there, nobody holds it (a hand moves
                                # 0.04 in 3 seconds even when it tries to be still)
    CARRIED = 0.15  # without a hand in view it must travel this far (share of the picture)
    HELD = 4      # pictures in which it must be in a hand, moving with it, before it takes over
    ALONE = 1.0   # seconds that a hand is seen without it: it is not in the hand

    def __init__(self, thing):  # receives the object finder
        self.thing, self.on, self.count, self.seen, self.moves = thing, False, 0, -9.0, Moves(thing.fit)  # object; in use; pictures seen in a row; last seen; joystick
        self.track, self.standing = [], []  # recent places; places of things that only stand there
        self.grip, self.alone = [], None  # recent (time, its place, its place from the palm) in a hand; since when a hand is seen without it

    @staticmethod  # needs nothing from the object itself
    def in_hand(got, hand):  # checks if the hand holds it
        """Its place from the palm if it is in the hand (21 points), else None. A watch strap is at the wrist, not in the hand."""
        p = np.array([q[:2] for q in hand], float) * (4 / 3, 1)  # the picture is 4 wide and 3 high
        # the place of the object and the middle of the palm
        it, palm = np.array([got["x"] * 4 / 3, got["y"]]), p[[5, 9, 13, 17]].mean(0)
        size = np.hypot(*(p[9] - p[0])) + 1e-6  # from the wrist to the middle knuckle
        near = np.hypot(*(p[5:] - it).T).min()  # to the closest finger point
        # too far from the fingers, or too close to the wrist
        if min(near, np.hypot(*(it - palm))) > 0.9 * size or np.hypot(*(it - p[0])) < 0.35 * size:
            return None  # not in the hand
        return it - palm  # its place from the palm

    def held(self, got, hand, t):  # checks several pictures, not only one
        """Is it in a hand and does it move with it? A green card on the wall behind the hand does not."""
        place = self.in_hand(got, hand) if hand else None  # its place in the hand, if there is a hand
        if hand and place is None:  # a hand is in view and this is not in it
            self.grip = []  # start again
            return False  # not held
        # add this picture and forget those older than 1.5 seconds
        self.grip = [g for g in self.grip if t - g[0] < 1.5] + [(t, (got["x"] * 4 / 3, got["y"]), place)]
        if len(self.grip) < self.HELD:  # not enough pictures yet
            return False  # not held yet
        its = np.ptp([g[1] for g in self.grip], axis=0).max()  # how far it went
        seen = [g[2] for g in self.grip if g[2] is not None]  # the pictures in which the hand was seen
        if len(seen) >= self.HELD:  # the hand was seen holding it: it has to move with the hand
            # it moved far enough, and the hand moved with it
            return its >= self.MOVED and np.ptp(seen, axis=0).max() < 0.6 * its
        # A fist round it often hides the hand from the hand finder. Then only a big movement counts: a thing on the wall
        # or the table never travels this far.
        return its >= self.CARRIED

    def update(self, frame, t, hand="any"):  # called for every picture
        """hand: its 21 points in this picture, None without a hand ("any": do not check). Returns (on, move or None)."""
        got = self.thing.find(frame, t, self.standing)  # find the object
        if not got:  # not in view
            self.count = 0  # start counting again
            if not self.on and t - self.seen > 0.5:  # it has been gone for half a second
                self.track = []  # forget where it was
            if self.on and t - self.seen > self.GONE:  # gone long enough: give control back to the hand
                self.on = False  # the hand controls the store again
                self.moves.lost()  # the next move has to start at home
            return self.on, None  # no move
        self.count, self.seen = self.count + 1, t  # seen once more, at this time
        keep = self.STANDS if self.on else self.WAITS  # how much history to look at
        # add this place and forget the old ones
        self.track = [p for p in self.track if t - p[0] <= keep + 0.5] + [(t, got["x"], got["y"])]
        travelled = np.ptp([p[1:] for p in self.track], axis=0).max()  # how far it moved in that time
        check = not isinstance(hand, str)  # "any" means: do not look at the hand
        held = not check or self.held(got, hand, t)  # is it held
        # A hand is in view and this is not in it: it is something else.
        self.alone = (self.alone or t) if check and hand and self.in_hand(got, hand) is None else None
        lone = self.on and self.alone and t - self.alone > self.ALONE  # the hand has been without it for too long
        if lone or t - self.track[0][0] >= keep and travelled < (self.BARELY if self.on else self.STILL):  # or hardly moved for a long time
            self.standing = [*self.standing[-3:], (got["x"], got["y"])]  # it hangs or lies there: not the one in the hand
            self.on, self.count, self.track, self.thing.last = False, 0, [], None  # let go of it and forget where it was
            self.grip, self.alone = [], None  # forget the hand too
            self.moves.lost()  # the next move has to start at home
            return False, None  # the hand controls the store
        if not self.on:  # not in use yet
            if self.count < self.APPEAR or travelled < self.MOVED or not held:  # not seen long enough, never moved, or not in a hand
                return False, None  # the hand controls the store
            self.on, self.track = True, []  # it takes over from the hand
            self.moves.lost()  # the next move has to start at home
        return True, self.moves.update(got["x"], got["y"], t)  # the object controls the store: is this a move


def learn_moves(practice):  # learns how this person moves the object
    """Home and the four end spots from practice: {"up": [(t, x, y), ...], ...}, each going out and back several times.

    Every direction's path goes between two spots. One of them is the same for all four: that is home. So it does not
    matter at which end somebody started, how fast they moved, or whether they paused out there.
    """
    import itertools  # tries every combination
    spots = []  # the two end spots of each direction
    for name in DIRECTIONS:  # for each of the four directions
        path = np.array(practice[name], float)  # the path of the practice
        p = path[:, 1:]  # positions only
        axis = np.linalg.svd(p - p.mean(0), full_matrices=False)[2][0]  # the line it goes out and back on
        along = (p - p.mean(0)) @ axis  # position along that line
        low, high = np.percentile(along, (2, 98))  # its two ends (ignoring a few outliers)
        one, two = p[along < low + 0.2 * (high - low)], p[along > high - 0.2 * (high - low)]  # points near each end
        spots.append((np.median(one, axis=0), np.median(two, axis=0)))  # the middle of each end
    pick = min(itertools.product((0, 1), repeat=4), key=lambda k: np.ptp([s[i] for s, i in zip(spots, k)], axis=0).sum())  # the choice of ends that are closest together = home
    home = np.median([s[i] for s, i in zip(spots, pick)], axis=0)  # the middle of the four home spots
    fit = {"home": home}  # save home first
    for name, s, i in zip(DIRECTIONS, spots, pick):  # then the four directions
        fit[name] = s[1 - i] - home  # the other end, as a vector from home
    return fit  # give back home and the directions


def practice_score(practice, fit):  # tests the learned moves on the practice itself
    """{"up": (right moves, wrong moves), ...}"""
    result = {}  # the score of each direction
    for name in DIRECTIONS:  # for each of the four directions
        moves = Moves(fit)  # a new joystick with these moves
        made = [m for t, x, y in practice[name] if (m := moves.update(x, y, t))]  # moves found in the practice
        result[name] = (made.count(name), len(made) - made.count(name))  # count the right ones and the wrong ones
    return result  # give back the scores


def fit_problem(fit):  # checks if the practice was good enough
    """Why a fit cannot work, or None: two directions alike, or a move that is too small."""
    for name in DIRECTIONS:  # for each of the four directions
        if np.linalg.norm(fit[name]) < 0.1:  # it hardly moved
            return f"the {name} move is too small"  # say which one
    for i, one in enumerate(DIRECTIONS):  # compare every direction
        for two in DIRECTIONS[i + 1:]:  # with every other direction
            a, b = np.array(fit[one]), np.array(fit[two])  # the two directions
            if a @ b / np.linalg.norm(a) / np.linalg.norm(b) > 0.7:  # nearly the same direction
                return f"{one} and {two} look the same"  # say which two
    return None  # everything is fine


def _test_moves():  # tests the moves without a camera
    """Somebody practising at their own speed, resting at both ends, starting at either end, hand shaking."""
    truth = {"up": (0, -.32), "down": (0, .33), "left": (-.36, .2), "right": (.45, 0)}  # the real end spots
    home = np.array([.48, .55])  # the real home spot

    def path(steps, rng, first=0.6):  # makes a movement for the test
        """steps: places (dx, dy) to go to one after the other. 16 pictures a second, 5% of them missing."""
        points, t, here = [], 0.0, home + steps[0]  # the points, the time and the first place
        for step in steps:  # go to each place
            there = home + np.array(step)  # where it goes now
            rest, way = rng.uniform(.25, .7), rng.uniform(.3, .6)  # random rest and travel times
            for k in np.arange(0, way + rest, 1 / 16):  # 16 pictures in each second
                p = here + (there - here) * min(k / way, 1) + rng.normal(0, .006, 2)  # move with a little shake
                t += 1 / 16  # the time of the next picture
                if rng.random() > .05 and 0 < p[0] < 1 and 0 < p[1] < 1:  # drop 5% and anything out of view
                    points.append((t, *p))  # save the point
            here = there  # start the next step from here
        return points  # give back the movement

    for seed in range(30):  # 30 different practice sessions
        rng = np.random.default_rng(seed)  # random numbers for this session
        practice = {}  # the practice of this session
        for name, end in truth.items():  # for each direction
            steps = [(0, 0), end] * 5 + [(0, 0)]  # go out and come back 5 times
            practice[name] = path(steps[1:] if rng.random() < .5 else steps, rng)  # start at home or outside
        fit = learn_moves(practice)  # learn the moves
        # home was found and the moves are good
        assert np.abs(fit["home"] - home).max() < .03 and fit_problem(fit) is None, (seed, fit)
        order = rng.choice(DIRECTIONS, 12)  # 12 random moves
        steps = [(0, 0)] + [s for n in order for s in (truth[n], (0, 0))]  # go to each end spot and back home
        moves = Moves(fit)  # a new joystick
        got = [m for t, x, y in path(steps, rng) if (m := moves.update(x, y, t))]  # the moves that were found
        assert got == list(order), (seed, list(order), got)  # they must be the same 12 moves
        # two cases that are not a move
        for what, steps in {"picked up from below": [(0, .44), (0, 0)], "still": [(0, 0)] * 6}.items():
            moves = Moves(fit)  # a new joystick
            got = [m for t, x, y in path(steps, rng) if (m := moves.update(x, y, t))]  # the moves that were found
            assert got == [], (what, seed, got)  # there must be none
    print("control moves self-test passed")  # all checks passed


def _self_test():  # tests the colors without a camera
    """Checks color learning and finding on drawn pictures."""
    rng = np.random.default_rng(1)  # random numbers that are the same every run

    def room(stick=None, hand=(150, 330)):  # draws a test picture
        """A drawn picture of a room, with a green stick held in the hand if `stick` is given."""
        f = np.full((480, 640, 3), (190, 205, 215), np.uint8)            # wall
        cv2.rectangle(f, (200, 330), (440, 480), (45, 35, 110), -1)      # dark red clothes
        cv2.circle(f, (320, 250), 70, (110, 140, 190), -1)               # face
        cv2.rectangle(f, (0, 420), (140, 480), (140, 180, 170), -1)      # pale green blanket
        if stick:  # the object is in this picture
            cv2.line(f, (stick[0], stick[1] - 90), (stick[0], stick[1] + 90), (70, 130, 50), 26)  # green stick
            hand = (stick[0], stick[1] + 70)  # the hand is at the lower end of the stick
        cv2.circle(f, hand, 36, (115, 145, 195), -1)  # hand
        return np.clip(f + rng.normal(0, 7, f.shape), 0, 255).astype(np.uint8)  # add camera noise

    # learn from 10 pictures without it and 10 with it
    table = learn([room(hand=(100 + 40 * i, 300)) for i in range(10)], [room((320, 240)) for _ in range(10)])
    thing = ColorObject(table)  # a finder for this color
    for i, x in enumerate(range(80, 570, 35)):  # the stick moves across the picture
        got = thing.find(room((x, 200)), i * 0.07)  # look for the stick
        # the place and the angle must be right
        assert got and abs(got["x"] - x / 640) < 0.03 and abs(abs(got["angle"]) - 90) < 15, (x, got)
    # nothing may be found without the stick
    assert not any(thing.find(room(hand=(60 + 25 * i, 200)), 5 + i * 0.07) for i in range(20)), "nothing there"
    for light in (0.8, 0.9, 1.1, 1.2):  # darker and brighter rooms
        dim = lambda f: np.clip(f * light, 0, 255).astype(np.uint8)  # changes the light of a picture
        # how often the stick was found
        hits = sum(bool(thing.find(dim(room((100 + 22 * i, 220))), 20 + light * 50 + i * 0.07)) for i in range(20))
        # how often something else was found
        false = sum(bool(thing.find(dim(room(hand=(60 + 25 * i, 200))), 500 + light * 50 + i)) for i in range(20))
        assert hits >= 18 and false == 0, (light, hits, false)  # at least 18 of 20, and never something else
    # A thing of the same color that only stands there lets go again, and the real one still works next to it.
    control, states = Controller(ColorObject(table)), []
    for i in range(200):  # 200 pictures, about 12 seconds
        f = room(hand=(150, 330))  # a room without the stick
        cv2.rectangle(f, (560, 380), (600, 440), (70, 130, 50), -1)  # a green box standing in the room
        states.append(control.update(f, i / 16)[0])  # does it control the store
    assert not any(states), "a thing that only stands there must never take over"  # it must never do that
    states = []  # start again with an empty list
    for i in range(60):  # 60 pictures, about 4 seconds
        f = room((320 + int(30 * np.sin(i / 4)), 240))  # the held stick moves
        cv2.rectangle(f, (560, 380), (600, 440), (70, 130, 50), -1)  # the green box still stands there
        states.append(control.update(f, 20 + i / 16)[0])  # does the held stick control the store
    assert all(states[20:]), "the held one must still be seen"  # it must, after the first 20 pictures
    print("color object self-test passed")  # all checks passed


if __name__ == "__main__":  # only when this file is run directly
    _self_test()  # test the colors
    _test_moves()  # test the moves

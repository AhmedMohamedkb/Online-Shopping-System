"""The gesture dataset: video clips -> MediaPipe hand skeleton -> DollarPy points (like Lab 5's getPoints).

Clips are 04_data/gesture_dataset/<gesture>/sample_NN.mp4, made by 03_tools/record_dataset.py. They are
already mirrored, so moving right in the clip is moving right on the screen.

Reading the skeleton out of a clip takes about a second, so the points are kept in
04_data/gesture_points_cache.npz. That file only makes starting faster: it is rebuilt from the videos when missing.
"""
import cv2  # OpenCV: reads the video files
import mediapipe as mp  # MediaPipe: finds the hand points
import numpy as np  # saves and loads the points cache
from mediapipe.tasks import python as mp_python  # MediaPipe model options
from mediapipe.tasks.python import vision  # MediaPipe Hand Landmarker

from gestures import (GESTURE_SHAPES, MIDDLE_MCP, SYNTHETIC_TEMPLATES, StrokeDetector, _dist,  # gesture logic
                      build_templates, to_stroke)  # more parts of the gesture logic
from paths import DATA, GESTURE_DATASET as DATASET, HAND_MODEL as MODEL  # folders and the hand model

CACHE = DATA / "gesture_points_cache.npz"  # file that keeps the points read from the videos


def create_landmarker():  # opens the hand finder
    """A MediaPipe Hand Landmarker for video (one hand)."""
    return vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(  # make it with these settings
        base_options=mp_python.BaseOptions(model_asset_path=str(MODEL)),  # the hand model file
        running_mode=vision.RunningMode.VIDEO, num_hands=1,  # video mode follows the hand between pictures; only one hand
        min_hand_detection_confidence=0.5, min_hand_presence_confidence=0.5, min_tracking_confidence=0.5))  # how sure it must be


def detect(landmarker, frame, ts):  # finds the hand in one picture
    """One BGR picture -> 21 hand points [(x, y), ...], or None without a hand. ts: milliseconds, always growing."""
    return detect_3d(landmarker, frame, ts)[0]  # only the points on the picture


def detect_3d(landmarker, frame, ts):  # finds the hand also in real space
    """Like detect, plus the same 21 points in real space [(x, y, z), ...] in metres: (points, world)."""
    return detect_hand(landmarker, frame, ts)[:2]  # without the side of the hand


def detect_hand(landmarker, frame, ts):  # finds everything about the hand
    """Like detect_3d, plus which hand it is ("Left" or "Right", as MediaPipe names it): (points, world, side)."""
    image = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))  # OpenCV uses BGR, MediaPipe wants RGB
    result = landmarker.detect_for_video(image, ts)  # find the hand
    if not result.hand_landmarks:  # no hand in the picture
        return None, None, None  # nothing found
    return ([(p.x, p.y) for p in result.hand_landmarks[0]],  # points on the picture (0..1)
            [(p.x, p.y, p.z) for p in result.hand_world_landmarks[0]],  # the same points in metres
            result.handedness[0][0].category_name)  # points in real space (metres)


def direction_ok(gesture, points):  # checks a recorded clip
    """A swipe must go the way its name says; a circle must be round (either way), not a straight line."""
    dx, dy = points[-1][0] - points[0][0], points[-1][1] - points[0][1]  # from the start to the end
    if gesture.startswith("swipe"):  # it should be a swipe
        # left or right
        name = ("swipe_right" if dx > 0 else "swipe_left") if abs(dx) > abs(dy) else \
               ("swipe_down" if dy > 0 else "swipe_up")  # the direction it really went
        return name == gesture  # the same as its name
    xs, ys = zip(*points)  # all x values and all y values
    sides = sorted((max(xs) - min(xs), max(ys) - min(ys)))  # width and height of the path, smaller first
    return sides[0] > 0.4 * sides[1]  # round enough: not much narrower than it is long


class _StrokeCollector(StrokeDetector):  # cuts the movement out of a clip
    """The live service's stroke cutting, but it returns the raw path instead of a name. More forgiving,
    because a clip is known to contain a gesture: slower movements count too."""

    COOLDOWN = 0.0  # no pause between strokes
    START_SPEED = 0.6  # speed to start a stroke
    MAX_DURATION = 2.2  # longest stroke in seconds

    def __init__(self):  # starts with the drawn shapes
        super().__init__(SYNTHETIC_TEMPLATES)  # prepare it like the live one

    def on_stroke(self, points):  # called at the end of a movement
        """Returns the path itself if it is long enough."""
        length = sum(_dist(a, b) for a, b in zip(points, points[1:]))  # the length of the path
        return points if len(points) >= 4 and length >= self.MIN_LENGTH else None  # the path, or nothing if it is too short


def get_points(video, gesture):  # reads one clip
    """The palm path of the gesture in a clip, or None if the clip does not show one."""
    cap = cv2.VideoCapture(str(video))  # open the video
    fps = cap.get(cv2.CAP_PROP_FPS) or 30  # its pictures per second (30 if unknown)
    strokes, found, i = _StrokeCollector(), [], 0  # stroke cutter, paths found, picture number
    with create_landmarker() as landmarker:  # a fresh hand finder for this clip
        while True:  # repeat for every picture
            ok, frame = cap.read()  # next picture
            if not ok:  # end of the video
                break  # stop reading
            t = i / fps  # time of this picture in seconds
            lm = detect(landmarker, frame, int(t * 1000) + i)  # hand points (+i keeps the time always growing)
            if lm:  # a blurred picture can lose the hand for a moment; the movement goes on
                found.append(strokes.update(to_stroke(lm[MIDDLE_MCP]), "palm", t))  # follow the middle knuckle
            i += 1  # the number of the next picture
    cap.release()  # close the video
    if strokes._path:  # still moving when the clip ended
        found.append(strokes._finish(i / fps))  # finish the movement
    found = [p for p in found if p and direction_ok(gesture, p)]  # keep paths in the right direction
    # The biggest movement is the gesture; smaller ones are the hand getting into position.
    return max(found, key=lambda p: sum(_dist(a, b) for a, b in zip(p, p[1:])), default=None)


def clips(gesture, dataset=DATASET):  # lists the clips
    """The video files of one gesture, sorted by name."""
    return sorted((dataset / gesture).glob("sample_*.mp4"))  # in order of their numbers


def load_samples(dataset=DATASET, cache_file=CACHE):  # reads all clips
    """Points of every clip: {gesture: [[(x, y), ...], ...]} sorted by file name."""
    try:
        with np.load(cache_file) as f:  # load the saved points
            cache = dict(f)  # every saved entry
    except Exception:  # missing or damaged: rebuild it from the videos
        cache = {}  # an empty cache
    samples, used = {}, {}  # result, and the cache entries still in use
    for gesture in GESTURE_SHAPES:  # every gesture
        for video in clips(gesture, dataset):  # every clip of it
            stat = video.stat()  # the date and the size of the file
            key = f"{gesture}|{video.stem}|{stat.st_mtime_ns}|{stat.st_size}"  # changes if the video file changes
            if key not in cache:  # new or changed video: read it
                print(f"[dataset] reading {gesture}/{video.name}")  # show which clip is being read
                cache[key] = np.array(get_points(video, gesture) or [], dtype=float)  # save its points
            used[key] = cache[key]  # this entry is still needed
            if len(used[key]):  # the clip has a gesture
                samples.setdefault(gesture, []).append([tuple(map(float, p)) for p in used[key]])  # add it to the samples
            else:
                print(f"[dataset] no clear {gesture} in {video.name}, skipped")  # say that it was skipped
    if used:  # there are clips
        np.savez(cache_file, **used)  # save the cache (without deleted videos)
    else:
        cache_file.unlink(missing_ok=True)  # no videos at all: remove the cache
    return samples  # give back the samples


def load_templates(dataset=DATASET):  # used when the camera starts
    """DollarPy templates from the dataset, and how many samples each gesture has."""
    samples = load_samples(dataset)  # read all clips
    return build_templates(samples), {g: len(runs) for g, runs in samples.items()}  # the templates and the number of samples

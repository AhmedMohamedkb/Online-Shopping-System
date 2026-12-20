"""Finds store products in the camera picture with YOLO (Lab 8), for the "Show me a product" screen.

It runs only while that screen is open (hub commands scan_start / scan_stop), in its own thread so
hand tracking keeps its speed. It sends `scan` messages with the boxes it found, the product category
and a small live picture. The picture goes only to the page on this computer and is never saved.

Products you taught it (see product_learner.py) come first; YOLO's own classes cover the others.

$1 for objects: ObjectMoves follows the centre of the held product's box and classifies its path with the same
DollarPy recognizer as the palm (gestures.StrokeDetector): drawing a circle with the product opens its page, and
lines left / right / up / down are recognized too. They are sent as `object_gesture` messages.
The model is YOLOv8s trained on Open Images V7, converted to ONNX, so only OpenCV is needed to run it.
"""
import base64  # turns the JPEG picture into text for the message
import threading  # runs the finder in the background
import time  # clock and waiting
from collections import deque  # a short list of the latest results

import cv2  # OpenCV: runs YOLO and handles pictures
import numpy as np  # math on arrays

import product_learner as learner  # the products you taught it
from gestures import StrokeDetector  # DollarPy strokes, reused for the product's path

# Open Images class number -> (name shown, store category)
CLASS_IDS = {339: ("Phone", "phone"), 526: ("Phone", "phone"), 304: ("Laptop", "laptop"), 129: ("Mouse", "mouse"),
             577: ("Watch", "watch"), 527: ("TV", "tv"), 128: ("TV", "tv"),  # 128 is "Computer monitor"
             244: ("Headphones", "headphones"), 516: ("Tablet", "tablet"), 405: ("Charger head", "charger")}  # 516 is "Tablet computer", 405 is "Power plugs and sockets"
# YOLO itself does not know charger cables: teach them with 4_TEACH_PRODUCTS.bat.
LABELS = {"phone": "Phone", "laptop": "Laptop", "mouse": "Mouse", "watch": "Watch", "tv": "TV",  # name shown for each category
          "headphones": "Headphones", "charger": "Charger head", "cable": "Charger cable",
          "tablet": "Tablet"}  # name shown for the tablet
MIN_SCORE = 0.20  # low, because AGREE filters out one-off mistakes
CLEAR = 0.45      # YOLO must be this sure of a product nobody taught
AGREE, WINDOW = 3, 5  # a category counts once it is seen in 3 of the last 5 pictures
MAX_FPS = 10      # pictures checked per second at most
IMAGE_WIDTH = 480  # width of the live picture sent to the page


def decode(out):
    """YOLO's raw output -> products, best first: [{label, cat, score, box in the guide square 0..1}]."""
    out, ids = out[0].T, list(CLASS_IDS)  # one row per candidate: centre x, centre y, width, height, class scores
    scores = out[:, [4 + i for i in ids]]  # only the scores of our product classes
    best, score = scores.argmax(1), scores.max(1)  # best class and its score for each candidate
    keep = score >= MIN_SCORE  # drop weak candidates
    if not keep.any():
        return []
    out, best, score = out[keep], best[keep], score[keep]
    boxes = [[float(x - w / 2), float(y - h / 2), float(w), float(h)] for x, y, w, h in out[:, :4]]  # centre boxes -> corner boxes
    found = []
    for i in np.array(cv2.dnn.NMSBoxes(boxes, score.tolist(), MIN_SCORE, 0.45)).flatten():  # remove overlapping boxes of the same thing
        x, y, w, h = boxes[i]
        label, cat = CLASS_IDS[ids[best[i]]]
        found.append({"label": label, "cat": cat, "score": round(float(score[i]), 2),
                      "box": [x / 640, y / 640, (x + w) / 640, (y + h) / 640]})  # YOLO works on 640 x 640; make it 0..1
    return sorted(found, key=lambda f: -f["score"])[:4]  # best 4


def find(net, tracker, taught, frame):
    """Products in the guide square of one BGR picture, best first, with boxes in the whole picture (0..1).

    tracker: follows the taught products (product_learner.Tracker), or None. taught: their names.
    """
    out, cells = learner.look(net, frame)  # run YOLO once: its output and its feature cells
    found = decode(out)  # YOLO's own products
    if tracker:  # some products were taught
        name, sure, box = tracker.update(cells)  # the taught product in view, if any
        others = [f for f in found if f["cat"] not in taught]  # YOLO finds of products that were not taught
        if others and others[0]["score"] >= CLEAR and not name:  # YOLO is sure of an untaught product
            found = others
        else:
            found = [{"label": LABELS[name], "cat": name, "score": round(sure, 2), "box": box}] if name else []
    x, y, s = learner.guide(frame)  # where the guide square is in the picture
    h, w = frame.shape[:2]
    for f in found:  # turn guide-square boxes into whole-picture boxes
        a, b, c, d = (min(max(float(v), 0), 1) for v in f["box"])
        f["box"] = [round(v, 4) for v in ((x + a * s) / w, (y + b * s) / h, (x + c * s) / w, (y + d * s) / h)]
    return found


class ObjectMoves:
    """$1 (DollarPy) for objects: the path of the held product's box centre, classified like the palm's."""

    LOST = 0.3  # YOLO misses a fast-moving product now and then; only a longer gap ends the movement

    def __init__(self):
        self.strokes = StrokeDetector()
        # Pictures come 10 times a second, not 30, and a held product moves slower than an empty hand.
        self.strokes.START_SPEED, self.strokes.STOP_SPEED, self.strokes.STOP_TIME = 0.6, 0.2, 0.25
        self.lost = None  # since when the product is missing

    def update(self, box, t):
        """box: [x0, y0, x1, y1] of the product (0..1, mirrored like the screen) or None. Returns a gesture or None."""
        if box:
            self.lost = None
            move = self.strokes.update(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), "palm", t)  # follow the box centre
        else:
            self.lost = self.lost or t
            move = self.strokes.update(None, "palm", t) if t - self.lost > self.LOST else None  # missing long enough: end the stroke
        return move if move and move["name"] != "unrecognized" else None


class ObjectFinder:
    """camera: "auto" uses a phone camera (Iriun, DroidCam) when one sends a picture, else the laptop camera's
    pictures from offer(); a number uses that camera; None always uses the laptop camera."""

    def __init__(self, send, camera="auto"):
        self.send = send  # function that sends a message to the hub
        self.camera = camera  # which camera to use for products
        self._own = None  # the phone camera while it is open
        self.source, self.phone_lost = "laptop", False  # where pictures come from; the phone's picture went black
        self.active = threading.Event()  # set while the screen is open
        self._frame, self._lock = None, threading.Lock()  # newest picture waiting to be checked
        self._net = None  # YOLO, loaded the first time it is needed
        threading.Thread(target=self._run, name="object-finder", daemon=True).start()  # start the background thread

    def start(self):
        """The "Show me a product" screen opened."""
        self.active.set()

    def stop(self):
        """The screen closed."""
        self.active.clear()

    def offer(self, frame):
        """Called with every laptop camera picture; only the newest one is kept."""
        if self.active.is_set() and self._own is None:  # only while scanning, and not when the phone is used
            with self._lock:
                self._frame = frame

    def _run(self):
        """Background thread: waits for the screen to open, then scans."""
        while True:
            self.active.wait()  # sleep until scan_start
            try:
                if self._net is None:  # first time: load YOLO and the taught products
                    self._net = learner.load_net()
                    self._model = learner.train(self._net)
                    taught = set(self._model.names) if self._model else set()
                    self._taught = taught
                    print(f"[finder] taught products: {', '.join(sorted(taught)) or 'none yet (4_TEACH_PRODUCTS.bat)'}")
                self._open_own()  # use the phone camera if there is one
                self._scan()  # scan until the screen closes
            except Exception as exc:  # tell the page what went wrong
                print(f"[finder] {exc}")
                self.send({"type": "scan", "error": str(exc)[:200]})
                self.active.clear()
            finally:
                if self._own is not None:  # free the phone camera while the page is closed
                    self._own.release()
                    self._own = None

    def _open_own(self):
        """Opens the phone camera, if there is one, and keeps its newest picture in self._frame."""
        from camera import open_camera, product_camera
        index = product_camera() if self.camera == "auto" else self.camera  # find a working phone camera
        cap = open_camera(index, tune=False) if index is not None else None
        self.source = "phone" if cap is not None else "laptop"
        if cap is None:  # no phone camera
            if learner.taught_with() == "phone":
                # Products learned with the phone are not recognized in the laptop's picture: say so, do not guess.
                raise RuntimeError("The phone camera is not sending a picture. Open Iriun on the phone (screen on, "
                                   "app in front) and on the PC, then open this page again.")
            print("[finder] products: the laptop camera")
            return
        print(f"[finder] products: camera {index} (phone)")
        self._own = cap

        def read():
            """Reads the phone camera in its own thread."""
            dark_since = None  # since when the picture is black
            while self._own is cap and self.active.is_set():
                ok, frame = cap.read()
                if not ok:
                    break
                # Iriun keeps sending a black picture when the phone's screen turns off or the app goes to the back.
                dark = frame[::16, ::16].mean() < 8
                dark_since = (dark_since or time.monotonic()) if dark else None
                self.phone_lost = bool(dark_since and time.monotonic() - dark_since > 1.5)  # black for over 1.5 s
                if not dark:
                    with self._lock:
                        self._frame = frame  # a phone's back camera is not mirrored, and should not be
        self.phone_lost = False
        threading.Thread(target=read, name="product-camera", daemon=True).start()

    def _scan(self):
        """Checks pictures with YOLO and sends the results, up to MAX_FPS times a second."""
        recent, moves, held = deque(maxlen=WINDOW), ObjectMoves(), None  # last categories; path tracker; the product being held
        tracker = learner.Tracker(self._model) if self._model else None
        while self.active.is_set():
            with self._lock:
                frame, self._frame = self._frame, None  # take the newest picture
            if self._own is not None and self.phone_lost:  # the phone's picture is black
                self.send({"type": "scan", "source": "phone", "error": "The phone camera stopped: its picture is black. "
                           "Turn the phone's screen on and bring Iriun to the front."})
                time.sleep(1)
                continue
            if frame is None:  # no new picture yet
                time.sleep(0.01)
                continue
            began = time.monotonic()
            boxes = find(self._net, tracker, self._taught, frame)  # products in the picture
            recent.append(boxes[0]["cat"] if boxes else None)  # remember the best category
            seen = [c for c in recent if c]
            cat = max(set(seen), key=seen.count) if seen else None  # the category seen most often lately
            if cat and seen.count(cat) < AGREE:  # not seen often enough yet
                cat = None
            if boxes and boxes[0]["cat"] in self._taught:
                cat = boxes[0]["cat"]  # the tracker is steady by itself
            held = cat or held  # keep the last known product
            move = moves.update(boxes[0]["box"] if boxes else None, time.monotonic())  # did the product draw a shape?
            if move and held:
                print(f"[finder] {held}: {move['name']} ({move['score']})")
                self.send({"type": "object_gesture", "name": move["name"], "cat": held, "score": move["score"]})
            h, w = frame.shape[:2]
            small = cv2.resize(frame, (IMAGE_WIDTH, round(h * IMAGE_WIDTH / w)))  # smaller picture for the page
            ok, jpg = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 60])
            if not self.active.is_set():  # the screen closed meanwhile
                break
            # The hub reads at most 64 KB per message; this picture is about 20 KB.
            image = base64.b64encode(jpg).decode() if ok and len(jpg) < 40000 else None
            self.send({"type": "scan", "boxes": boxes, "cat": cat, "image": image, "source": self.source})
            time.sleep(max(0, 1 / MAX_FPS - (time.monotonic() - began)))  # wait so we check at most MAX_FPS a second
        with self._lock:
            self._frame = None


def _self_test():
    """A product carried round in a circle, then left to right, as YOLO boxes 10 times a second."""
    import math
    moves, got, t = ObjectMoves(), [], 0.0

    def carry(points):
        """Moves a box along the points, holds it still, then takes it away."""
        nonlocal t
        for x, y in points:
            t += 0.1
            got.append(moves.update([x - 0.1, y - 0.1, x + 0.1, y + 0.1], t))
        for _ in range(4):  # held still, then put down
            t += 0.1
            got.append(moves.update([x - 0.1, y - 0.1, x + 0.1, y + 0.1], t))
        for _ in range(5):
            t += 0.1
            got.append(moves.update(None, t))
        t += 1  # the cooldown
    carry([(0.5 + 0.18 * math.cos(a * math.pi / 7), 0.5 + 0.18 * math.sin(a * math.pi / 7)) for a in range(16)])  # a circle
    carry([(0.2 + 0.06 * i, 0.5) for i in range(11)])  # left to right
    carry([(0.5, 0.5)] * 10)  # held still: no movement
    names = [g["name"] for g in got if g]
    assert names == ["circle", "swipe_right"], names
    print("object self-test passed")


if __name__ == "__main__":  # only when this file is run directly
    _self_test()

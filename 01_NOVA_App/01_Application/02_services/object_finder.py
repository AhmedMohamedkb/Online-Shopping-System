"""Finds out what is held up to the camera, for the "Show me a device" screen.

It runs only while that screen is open (hub commands scan_start / scan_stop), in its own thread so
hand tracking keeps its speed. YOLO finds the held thing and follows it with a box, and CLIP (smart_finder.py) says what KIND of device it is, for devices it has never seen. It answers
only when it is clear; until then the page asks to move the device closer or turn it. If the store has several products
of that kind, the ones that look most like the picture come first. It sends `scan` messages with the answer and a
small live picture. The picture goes only to the page on this computer and is never saved.

$1 for objects: ObjectMoves follows what is held and classifies its path with the same DollarPy recognizer as the palm
(gestures.StrokeDetector): drawing a circle with the product opens its page, and lines left / right / up / down are
recognized too. They are sent as `object_gesture` messages.
"""
import base64  # turns the JPEG picture into text for the message
import threading  # runs the finder in the background
import time  # clock and waiting
from collections import deque  # a short list of the latest results

import cv2  # OpenCV: handles pictures
import numpy as np  # math on arrays

from gestures import StrokeDetector  # the DollarPy movement recognizer
from paths import CATALOG  # product photos
from smart_finder import NOTHING, OTHER, Box, HeldMotion, Judge, Ring, SmartEye  # what is held up, and where it moves
from store import Store  # the products

MAX_FPS = 12      # pictures checked per second at most
STILL = 40        # pictures without movement (about 4 seconds) after which the square counts as empty
CHANGE = 0.8      # seconds a different answer must last to replace the first one
IMAGE_WIDTH = 480  # width of the live picture sent to the page


class ObjectMoves:  # recognizes movements of the product
    """$1 (DollarPy) for objects: the path of the held product's box centre, classified like the palm's."""

    LOST = 0.3  # YOLO misses a fast-moving product now and then; only a longer gap ends the movement

    def __init__(self):  # starts without a movement
        self.strokes = StrokeDetector()  # the same recognizer as for the hand
        # Pictures come 10 times a second, not 30, and a held product moves slower than an empty hand.
        self.strokes.START_SPEED, self.strokes.STOP_SPEED, self.strokes.STOP_TIME = 0.6, 0.2, 0.25
        self.lost = None  # since when the product is missing

    def update(self, box, t):  # called for every picture
        """box: [x0, y0, x1, y1] of the product (0..1, mirrored like the screen) or None. Returns a gesture or None."""
        if box:  # the product was found
            self.lost = None  # it is not missing
            move = self.strokes.update(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), "palm", t)  # follow the box centre
        else:
            self.lost = self.lost or t  # since when it is missing
            move = self.strokes.update(None, "palm", t) if t - self.lost > self.LOST else None  # missing long enough: end the stroke
        return move if move and move["name"] != "unrecognized" else None  # only a movement with a name counts


class ObjectFinder:  # the "Show me a device" part of NOVA
    """camera: "auto" uses a phone camera (Iriun, DroidCam) when one sends a picture, else the laptop camera's
    pictures from offer(); a number uses that camera; None always uses the laptop camera."""

    def __init__(self, send, camera="auto"):  # receives the function that sends messages
        self.send = send  # function that sends a message to the hub
        self.camera = camera  # which camera to use for products
        self._own = None  # the phone camera while it is open
        self.source, self.phone_lost = "laptop", False  # where pictures come from; the phone's picture went black
        self.active = threading.Event()  # set while the screen is open
        self._frame, self._lock = None, threading.Lock()  # newest picture waiting to be checked
        self._eye = self._yolo = None  # CLIP and YOLO, loaded when the screen first opens
        self._other = (None, 0.0, 0.0)  # a different answer: (name, since, last seen)
        self._photos = {}  # product id -> (photo time, its 512 numbers)
        threading.Thread(target=self._run, name="object-finder", daemon=True).start()  # start the background thread

    def start(self):  # called when the page asks for it
        """The "Show me a product" screen opened."""
        self.active.set()  # wake up the background thread

    def stop(self):  # called when the page is closed
        """The screen closed."""
        self.active.clear()  # the background thread stops looking

    def offer(self, frame):  # receives the camera pictures
        """Called with every laptop camera picture; only the newest one is kept."""
        if self.active.is_set() and self._own is None:  # only while scanning, and not when the phone is used
            with self._lock:  # one thread at a time
                self._frame = frame  # keep this one

    def _run(self):  # runs in the background
        """Background thread: waits for the screen to open, then scans."""
        while True:  # repeat until NOVA stops
            self.active.wait()  # sleep until scan_start
            try:
                if self._eye is None:  # first time: load the network
                    self._eye, self._yolo = SmartEye(), Box()  # load CLIP and YOLO
                    # show how many kinds it knows
                    print(f"[finder] the camera knows {sum(n != NOTHING and not n.startswith(OTHER) for n in self._eye.names)} kinds of devices")
                self._open_own()  # use the phone camera if there is one
                self._scan()  # scan until the screen closes
            except Exception as exc:  # tell the page what went wrong
                print(f"[finder] {exc}")  # show the error in the log
                self.send({"type": "scan", "error": str(exc)[:200]})  # tell the page
                self.active.clear()  # stop looking
            finally:
                if self._own is not None:  # free the phone camera while the page is closed
                    self._own.release()  # close the phone camera
                    self._own = None  # it is closed

    def _open_own(self):  # looks for a phone camera
        """Opens the phone camera, if there is one, and keeps its newest picture in self._frame."""
        from camera import open_camera, product_camera  # the camera functions
        index = product_camera() if self.camera == "auto" else self.camera  # find a working phone camera
        cap = open_camera(index, tune=False) if index is not None else None  # open it, if there is one
        self.source = "phone" if cap is not None else "laptop"  # remember which camera is used
        if cap is None:  # no phone camera
            print("[finder] products: the laptop camera")  # show it in the log
            return  # offer() gives the pictures
        print(f"[finder] products: camera {index} (phone)")  # show it in the log
        self._own = cap  # keep the open camera

        def read():  # a small helper for the thread
            """Reads the phone camera in its own thread."""
            dark_since = None  # since when the picture is black
            while self._own is cap and self.active.is_set():  # while this camera is in use
                ok, frame = cap.read()  # take one picture
                if not ok:  # the phone stopped
                    break  # end the loop
                # Iriun keeps sending a black picture when the phone's screen turns off or the app goes to the back.
                dark = frame[::16, ::16].mean() < 8  # almost no light in the picture
                dark_since = (dark_since or time.monotonic()) if dark else None  # remember when it became dark
                self.phone_lost = bool(dark_since and time.monotonic() - dark_since > 1.5)  # black for over 1.5 s
                if not dark:  # a real picture
                    with self._lock:  # one thread at a time
                        self._frame = frame  # a phone's back camera is not mirrored, and should not be
        self.phone_lost = False  # no phone camera is used any more
        threading.Thread(target=read, name="product-camera", daemon=True).start()  # read it in the background

    def _doubt(self, name, now):  # stops the answer from jumping
        """Whether a different answer is still too new: it must last CHANGE seconds before it replaces the first one."""
        if self._other[0] != name or now - self._other[2] > 0.5:  # another name, or a pause
            self._other = (name, now, now)  # start timing this name
        self._other = (name, self._other[1], now)  # seen again now
        return now - self._other[1] < CHANGE  # not long enough yet

    def _ranked(self, kind, numbers):  # sorts the products of one kind
        """The store's products of this kind, the ones whose photo looks most like the picture first."""
        found = [p for p in Store().products() if p["kind"] == kind]  # all products of this kind
        if len(found) < 2:  # none or only one
            return [p["id"] for p in found]  # no sorting needed
        like = {}  # how alike each product is
        for p in found:  # go through them
            if p["photo"] and self._photos.get(p["id"], (0,))[0] != p["photo"]:  # a new photo: read it once
                picture = cv2.imread(str(CATALOG / p["id"] / "photo.jpg"))  # open the photo
                if picture is not None:  # it could be opened
                    self._photos[p["id"]] = (p["photo"], self._eye.numbers(whole(picture))[0])  # save its numbers
            # compare it with the camera's picture
            like[p["id"]] = float(self._photos[p["id"]][1] @ numbers) if p["photo"] and p["id"] in self._photos else 0.0
        return sorted(like, key=lambda k: -like[k])  # equal ones keep the store's order

    def _think(self, judge, done):  # runs CLIP in the background
        """Says what is held up, in its own thread: it takes about 0.1 s a picture, and the live picture must not wait."""
        last = None  # the picture it looked at last
        while not done.is_set():  # until the screen closes
            frame = self._view  # the newest picture
            if frame is None or frame is last:  # nothing new to look at
                time.sleep(0.005)  # wait a very short time
                continue  # and look again
            last = frame  # remember this picture
            scores, numbers = self._eye.look(frame)  # a score for every kind
            self._answer = judge.update(scores, time.monotonic()), numbers  # the answer, or nothing while it is not clear

    def _track(self, done):  # runs YOLO in the background
        """YOLO: keeps a box on the held thing, in its own thread."""
        last = None  # the picture it looked at last
        while not done.is_set():  # until the screen closes
            frame = self._view  # the newest picture
            if frame is None or frame is last:  # nothing new to look at
                time.sleep(0.005)  # wait a very short time
                continue  # and look again
            last = frame  # remember this picture
            self._box = self._yolo.update(frame, time.monotonic())  # the place of the held thing
            time.sleep(0.05)  # leave some time for the hand

    def _scan(self):  # one visit to the screen
        """Looks at pictures and sends what it sees, up to MAX_FPS times a second."""
        judge, motion, moves, ring = Judge(self._eye.names), HeldMotion(), ObjectMoves(), Ring()  # everything starts fresh
        held, products, since = None, [], time.monotonic()  # the kind found last, its products, and when the screen opened
        self._view, self._answer, self._box = None, (None, None), None  # the picture to look at, what it is, and where
        self._yolo.box = None  # no box yet
        done = threading.Event()  # tells the two threads to stop
        threading.Thread(target=self._think, args=(judge, done), name="smart-eye", daemon=True).start()  # start CLIP
        threading.Thread(target=self._track, args=(done,), name="yolo", daemon=True).start()  # start YOLO
        try:
            self._follow(motion, moves, ring, held, products, since)  # work until the screen closes
        finally:
            done.set()  # stop both threads
            with self._lock:  # one thread at a time
                self._frame = None  # forget the last picture

    def _follow(self, motion, moves, ring, held, products, since):  # repeats until the screen closes
        """Follows what is held and sends the live picture with the newest answer."""
        while self.active.is_set():  # while the screen is open
            with self._lock:  # take the newest picture
                frame, self._frame = self._frame, None  # and make the place empty
            if self._own is not None and self.phone_lost:  # the phone's picture is black
                # tell the user
                self.send({"type": "scan", "source": "phone", "error": "The phone camera stopped: its picture is black. "
                           "Turn the phone's screen on and bring Iriun to the front."})  # what the user can do
                time.sleep(1)  # wait a second
                continue  # and look again
            if frame is None:  # no new picture yet
                time.sleep(0.01)  # wait a very short time
                continue  # and look again
            began = time.monotonic()  # when this picture started
            self._view = frame  # give it to CLIP and YOLO
            name, numbers = self._answer  # None while it is not clear
            at = motion.update(frame)  # where the moving thing is
            if held is None and motion.still > STILL:  # nothing moved for a while: a wall, not something in a hand
                name = NOTHING  # nothing is held up
            message = {"type": "scan", "state": "thinking", "cat": None, "source": self.source}  # the message for the page
            if name == NOTHING:  # nothing is held up
                message["state"], held = "empty", None  # put down: the next one starts fresh
            elif name and name.startswith(OTHER):  # it is not a device
                message.update(state="other", thing=name[len(OTHER):])  # say what it is
            elif name and held and name != held and self._doubt(name, began):  # a different answer that is still too new
                name = held  # one odd side of the same device must not change the answer
                message.update(state="found", cat=held, products=products)  # keep the first answer
            elif name:  # a kind of device
                if name != held:  # a new kind: look up what the store has
                    held, products = name, self._ranked(name, numbers)  # remember it and sort its products
                    # show it in the log
                    print(f"[finder] {name}, {began - since:.1f} s after the screen opened; products: {products or 'none'}")
                message.update(state="found", cat=name, products=products)  # tell the page what was found
            # follow the movement with a small box
            move = moves.update([at[0] - 0.1, at[1] - 0.1, at[0] + 0.1, at[1] + 0.1] if at else None, time.monotonic())
            h, w = frame.shape[:2]  # the height and width of the picture
            if held and products:  # a movement means something only once the product is known
                if ring.update(at if motion.still == 0 else None, w / h, began):  # the circle on the screen is complete
                    move = {"name": "circle", "score": 1.0}  # count it as a circle
                if move:  # there was a movement
                    print(f"[finder] {held}: {move['name']} ({move['score']})")  # show it in the log
                    # send it to the page
                    self.send({"type": "object_gesture", "name": move["name"], "cat": products[0], "score": move["score"]})
                message["ring"] = ring.parts()  # the parts of the ring that are lit
                message["at"] = [round(float(v), 3) for v in at] if at and motion.still < 3 else None  # where the product is
            # there is something to put a box on
            if message["state"] in ("found", "thinking") and self._box is not None and motion.still <= STILL:
                message["box"] = [round(float(v), 3) for v in self._box]  # the box for the page
            small = cv2.resize(frame, (IMAGE_WIDTH, round(h * IMAGE_WIDTH / w)))  # small live picture for the page
            ok, jpg = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 60])  # make a JPEG picture
            if not self.active.is_set():  # the screen closed while this picture was checked
                break  # stop here
            # The hub reads one message per line, up to 64 KB, so a picture that is too big is left out.
            message["image"] = base64.b64encode(jpg).decode() if ok and len(jpg) < 40000 else None
            self.send(message)  # send everything
            time.sleep(max(0, 1 / MAX_FPS - (time.monotonic() - began)))  # wait, so it is at most 12 times a second


def whole(picture):  # makes a photo square
    """A photo of any shape on a white square, so nothing of it is cut off."""
    h, w = picture.shape[:2]  # the height and width of the photo
    s = max(h, w)  # the longer side
    page = np.full((s, s, 3), 255, np.uint8)  # a white square
    page[(s - h) // 2:(s - h) // 2 + h, (s - w) // 2:(s - w) // 2 + w] = picture  # put the photo in the middle
    return page  # give it back


def _self_test():  # tests the movements
    """A product carried round in a circle, then left to right, as YOLO boxes 10 times a second."""
    import math  # for drawing a circle
    moves, got, t = ObjectMoves(), [], 0.0  # a new recognizer, no results yet

    def carry(points):  # makes one movement
        """Moves a box along the points, holds it still, then takes it away."""
        nonlocal t  # use the time from outside
        for x, y in points:  # go to each point
            t += 0.1  # a tenth of a second later
            got.append(moves.update([x - 0.1, y - 0.1, x + 0.1, y + 0.1], t))  # save the result
        for _ in range(4):  # held still, then put down
            t += 0.1  # a tenth of a second later
            got.append(moves.update([x - 0.1, y - 0.1, x + 0.1, y + 0.1], t))  # save the result
        for _ in range(5):  # the product is gone
            t += 0.1  # a tenth of a second later
            got.append(moves.update(None, t))  # save the result
        t += 1  # the cooldown
    carry([(0.5 + 0.18 * math.cos(a * math.pi / 7), 0.5 + 0.18 * math.sin(a * math.pi / 7)) for a in range(16)])  # a circle
    carry([(0.2 + 0.06 * i, 0.5) for i in range(11)])  # left to right
    carry([(0.5, 0.5)] * 10)  # held still: no movement
    names = [g["name"] for g in got if g]  # the names that were found
    assert names == ["circle", "swipe_right"], names  # one circle and one swipe, nothing else
    print("object self-test passed")  # all checks passed


if __name__ == "__main__":  # only when this file is run directly
    _self_test()  # run the test

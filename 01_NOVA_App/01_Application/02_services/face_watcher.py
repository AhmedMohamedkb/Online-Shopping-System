"""Face watcher (Lab 6): who is in front of the camera, and how they feel about what they see.

It runs inside the gesture service, which owns the webcam, in its own thread. Face ID is heavy and slows hand
tracking down, so each part runs only while the page asks for it (`face_mode` command): Face ID on the "Sign in with
your face" screen, expressions and gaze on Home and product pages. Otherwise
the watcher does nothing.

  Face ID     face_recognition, as in Lab 6: the face is compared with the saved faces of registered users.
              dlib's work runs in its own process (FaceIdProcess): Python lets only one thread of a process run at a
              time (the GIL), so in a thread it held hand tracking up; a separate process uses another CPU core.
              A steady match signs that user in with the same `user` message the Bluetooth sign-in sends.
              A user who signed in with their phone saves their face with the `face_enroll` command.
              Only the 128 numbers that describe a face are saved (04_data/faces.json), never a picture.
  Expression  MediaPipe Face Landmarker blendshapes: happy (smile), unhappy (frown) or neutral, sent as a `face`
              message when it changes ("none": no face in view). A frown is small and different for everybody, so it
              is compared with the person's own resting face. It only changes what is shown; it never selects or buys anything.
  Gaze        gaze.py (Lab 7): the iris points and eye blendshapes of the same Face Landmarker, mapped to the screen
              after a 9-dot calibration (`gaze_point` / `gaze_fit` commands), sent as `gaze` messages about 10
              times a second.

Camera: the laptop webcam by default (pictures handed over by the gesture service), or the phone's camera when NOVA
is started with --face-camera (PhoneCamera: the Android app IP Webcam). Then the laptop camera only follows the hands,
and the phone, on a stand near the screen at eye level, sees the face closer and sharper.

`latest` holds the newest 478 face points (x, y from 0 to 1) and their time while the Face Landmarker runs.

Self-test: python face_watcher.py --test
"""
import importlib.util  # checks whether a module is installed
import json  # reads and writes faces.json
import os  # file paths
import pickle  # sends pictures and results through the pipe to the Face ID process
import subprocess  # starts the Face ID process
import sys  # command line, stdin and stdout
import threading  # the watcher runs in its own thread
import time  # clock and waiting
import types  # used to build a small stand-in module
from collections import deque  # a list that keeps only the newest items

import cv2  # OpenCV: pictures and the phone camera stream
import numpy as np  # math on arrays

from gaze import Gaze, features  # gaze tracking
from paths import APP, FACE_MODEL, FACES_FILE  # folders, the face model and the saved faces

if importlib.util.find_spec("pkg_resources") is None:  # setuptools 81+ no longer has pkg_resources
    # face_recognition_models still imports pkg_resources, so give it a small stand-in with the one function it uses.
    _shim = types.ModuleType("pkg_resources")
    # it only has to find the folder of a module
    _shim.resource_filename = lambda pkg, path: os.path.join(os.path.dirname(importlib.util.find_spec(pkg).origin), path)
    sys.modules["pkg_resources"] = _shim  # Python now uses this small module

MATCH = 0.5          # face distance below this is the same person (face_recognition's own default is 0.6)
SAME_FOR = 3         # the same person must be recognized this many times in a row
ID_EVERY = 0.4       # seconds between face ID checks
ID_SCALE = 0.5       # face ID reads a half-size picture, as Lab 6 does, to stay fast
ENROLL_SAMPLES = 3   # face descriptions saved per enrollment
KEEP = 6             # descriptions kept per user (the newest)
MOOD_EVERY = 0.1     # seconds between expression checks
MOOD_HOLD = 1.0      # seconds a new expression must last before it is reported
SMILE = 0.5          # a smile score above this is a smile (0 to 1)
FROWNING = ("browDown", "mouthFrown", "mouthShrugLower")  # what moves in a frown: brows down, mouth corners down, chin up
FROWN = 0.16         # so much more than the resting face is a frown ...
FROWN_ENDS = 0.09    # ... until it falls below this
MOST_REST = 0.25     # a resting face never counts for more than this
NO_FACE_AFTER = 1.5  # seconds without a face before the page is told


def average(blend, name):  # one score for both sides of the face
    """The score of one movement; most have a left and a right side."""
    if name in blend:  # this movement has only one score
        return blend[name]  # use it as it is
    return (blend.get(name + "Left", 0) + blend.get(name + "Right", 0)) / 2  # the middle of left and right


class Expression:  # turns the scores of a face into one word
    """'happy', 'unhappy' or 'neutral'. Faces differ, so a frown is compared with this person's own resting face."""

    def __init__(self):  # starts without knowing the person
        self.recent = deque(maxlen=300)  # the last frown scores, about 30 seconds
        self.level, self.frowns = 0.0, False  # the smoothed frown, and whether it is one

    def read(self, blend):  # called for every picture
        """The word for this face."""
        score = sum(average(blend, name) for name in FROWNING)  # all frown movements together
        self.recent.append(score)  # remember it
        rest = min(float(np.percentile(self.recent, 20)), MOST_REST)  # the resting face: the calm part of the last 30 seconds
        self.level += 0.4 * (score - rest - self.level)  # how much more than at rest, without small jumps
        self.frowns = self.level > (FROWN_ENDS if self.frowns else FROWN)  # it starts higher than it ends, so it does not flicker
        if average(blend, "mouthSmile") > SMILE:  # smiling
            return "happy"  # a smile always wins
        return "unhappy" if self.frowns else "neutral"  # a frown, or nothing special


class MoodTracker:  # waits until an expression is steady
    """Reports an expression only after it has lasted MOOD_HOLD seconds, so a blink or a word does not count.
    The first neutral face is reported at once, so the page shows from the start that it works."""

    def __init__(self):  # nothing was reported yet
        self.mood, self.candidate, self.since = None, None, 0.0  # reported mood; newest mood; since when

    def update(self, mood, now):  # called for every picture
        """Returns the new mood when it changes, else None."""
        if mood != self.candidate:  # a different expression: start timing it
            self.candidate, self.since = mood, now  # remember the new one and the time
        first = self.mood in (None, "none") and mood == "neutral"  # the face was just found
        hold = NO_FACE_AFTER if mood == "none" else MOOD_HOLD  # a lost face waits a little longer
        if self.candidate != self.mood and (first or now - self.since >= hold):  # it lasted long enough
            self.mood = self.candidate  # this is the expression now
            return self.mood  # report it
        return None  # nothing new


def load_faces():  # reads the saved faces
    """The saved faces: [{"userId", "name", "encodings"}], or [] if there are none."""
    try:
        return json.loads(FACES_FILE.read_text(encoding="utf-8")).get("faces", [])  # the list of faces
    except (OSError, ValueError):  # no file, or it is broken
        return []  # no faces yet


def save_face(faces, user, encodings):  # adds a face to the file
    """Adds a user's new face descriptions (the newest KEEP are kept) and writes the file."""
    entry = next((f for f in faces if f["userId"] == user["userId"]), None)  # the user's entry, if any
    if entry is None:  # a new user
        entry = {"userId": user["userId"], "name": user["name"], "encodings": []}  # an empty entry
        faces.append(entry)  # add it to the list
    entry["name"] = user["name"]  # the name may have changed
    entry["encodings"] = (entry["encodings"] + [[round(float(v), 5) for v in e] for e in encodings])[-KEEP:]  # add the new ones, keep the newest
    FACES_FILE.write_text(json.dumps({"faces": faces}), encoding="utf-8")  # write the file


def identify(encoding, faces):  # finds out whose face it is
    """The saved face closest to this one, if it is close enough: (entry, distance) or (None, distance)."""
    best, best_d = None, 1.0  # the closest face so far
    for entry in faces:  # go through the saved faces
        if entry["encodings"]:  # this user has saved numbers
            d = float(np.linalg.norm(np.array(entry["encodings"]) - encoding, axis=1).min())  # distance to the user's closest saved face
            if d < best_d:  # closer than the others
                best, best_d = entry, d  # remember this one
    return (best, best_d) if best_d < MATCH else (None, best_d)  # only a face that is close enough counts


class FaceIdProcess:  # the helper program for faces
    """Face ID in a separate process (this file run with --worker). Pictures go in and face descriptions come back
    as pickles through the process's stdin and stdout, as in Lab 4. Waiting for the answer does not block other threads."""

    def __init__(self):  # starts the helper program
        self.proc = subprocess.Popen([sys.executable, __file__, "--worker"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)  # start the worker
        if pickle.load(self.proc.stdout) != "ready":  # wait for it (loading dlib's models takes 1-2 s)
            raise RuntimeError("the face ID process did not start")  # stop here

    def encodings(self, rgb):  # asks the helper about one picture
        """The 128-number description of every face in an RGB picture."""
        pickle.dump(rgb, self.proc.stdin)  # send the picture
        self.proc.stdin.flush()  # send it now
        return pickle.load(self.proc.stdout)  # read the answer

    def close(self):  # ends the helper program
        """Stops the worker process."""
        try:
            self.proc.stdin.close()  # the worker stops at the end of its input
            self.proc.wait(timeout=3)  # give it 3 seconds
        except (OSError, subprocess.TimeoutExpired):  # it did not stop: kill it
            self.proc.kill()  # end it at once


def _worker():  # runs inside the helper program
    """The face ID process: reads pictures from stdin until it closes, answers with their face descriptions."""
    inp, out = sys.stdin.buffer, sys.stdout.buffer  # the pipe, as bytes
    sys.stdout = sys.stderr  # print() goes to the error stream: only pickles may go into the pipe
    import face_recognition  # Lab 6 library (slow to load)
    pickle.dump("ready", out)  # tell the main process we are ready
    out.flush()  # send it now
    while True:  # repeat until the pipe closes
        try:
            rgb = pickle.load(inp)  # wait for a picture
        except EOFError:  # the main process closed the pipe
            return  # end the helper program
        pickle.dump(face_recognition.face_encodings(rgb, face_recognition.face_locations(rgb)), out)  # find faces and describe them
        out.flush()  # send the answer now


def camera_source(text):  # reads the address the user typed
    """What --face-camera means: '1' is a camera on this computer, '192.168.1.5' or '192.168.1.5:8080' or a full URL
    is IP Webcam on a phone (its stream is http://<phone>:8080/video)."""
    text = text.strip()  # remove the spaces
    if text.isdigit():  # a camera number
        return int(text)  # the number of the camera
    if "://" not in text:  # an address: build the IP Webcam URL (port 8080 if none is given)
        text = f"http://{text}{'' if ':' in text else ':8080'}/video"  # the full address of the video
    return text  # give it back


class PhoneCamera:  # the phone as a camera
    """Reads the phone's camera for the face watcher, only while the watcher wants pictures."""

    WIDTH = 960      # bigger pictures only cost time; the eyes are big enough at this size
    IDLE = 10        # seconds without a wish before the stream is closed (opening it again takes a second)
    RETRY = 3        # seconds between attempts to reach the phone

    def __init__(self, source, watcher):  # receives the address and the face watcher
        self.source, self.watcher = camera_source(source), watcher  # save the camera's address and the face watcher

    def start(self):  # called at the start
        """Starts reading in a background thread."""
        threading.Thread(target=self._run, name="phone-camera", daemon=True).start()  # a thread of its own

    def _run(self):  # runs in the background
        """Opens the stream when wanted, passes pictures on, and closes it when idle."""
        cap, unwanted_since, warned = None, None, False  # the stream; since when nothing is wanted; error already shown
        while True:  # repeat until NOVA stops
            if not self.watcher.wanted():  # no face feature is on
                unwanted_since = unwanted_since or time.monotonic()  # since when it is not needed
                if cap is not None and time.monotonic() - unwanted_since > self.IDLE:  # idle long enough: close the stream
                    cap = cap.release()  # close the stream
                time.sleep(0.1)  # wait a little
                continue  # and look again
            unwanted_since = None  # it is needed now
            if cap is None:  # open the stream
                # a camera of this computer, or the phone's address
                cap = cv2.VideoCapture(self.source) if isinstance(self.source, int) else cv2.VideoCapture(
                    self.source, cv2.CAP_FFMPEG, [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 3000, cv2.CAP_PROP_READ_TIMEOUT_MSEC, 3000])  # URL with 3 s timeouts
                if not cap.isOpened():  # the phone cannot be reached
                    cap = cap.release()  # close it
                    if not warned:  # tell the page once
                        print(f"[faces] cannot open the phone camera {self.source}")  # show it in the log
                        self.watcher.send({"type": "face_camera", "state": "error", "message":  # tell the page that it failed
                                           # what the user can do
                                           "I can't reach the phone camera. In IP Webcam tap Start server, and keep the "
                                           "phone on the same Wi-Fi as this laptop."})  # the second half of the sentence
                    warned = True  # do not say it again
                    time.sleep(self.RETRY)  # wait 3 seconds
                    continue  # try again
                print(f"[faces] reading the phone camera {self.source}")  # show it in the log
                if warned:  # it works again
                    self.watcher.send({"type": "face_camera", "state": "on"})  # tell the page that it works
                warned = False  # ready to warn again
            ok, frame = cap.read()  # reading as fast as it comes keeps only fresh pictures in the stream's buffer
            if not ok:  # stream broke: open it again next time
                cap = cap.release()  # close the stream
                continue  # open it again
            h, w = frame.shape[:2]  # the height and width of the picture
            if w > self.WIDTH:  # make it smaller
                frame = cv2.resize(frame, (self.WIDTH, round(h * self.WIDTH / w)))  # 960 pixels wide
            self.watcher.offer(cv2.flip(frame, 1))  # mirrored, like the laptop camera


class FaceWatcher:  # the face part of NOVA
    """Runs Face ID, expressions and gaze on the newest camera picture, when the page asks for them."""

    def __init__(self, send):  # starts with everything off
        self.send = send  # function that sends a message to the hub
        self.latest = None   # (time, [[x, y] * 478]) newest face points
        self.user = None     # the signed-in user, from the hub
        self.enroll = False  # saving the user's face right now
        self.want_id = self.want_mood = self.want_gaze = False  # set by the page with the face_mode command
        self.gaze = Gaze()  # gaze calibration and prediction
        self.moods = MoodTracker()  # steady expressions
        self.look = Expression()  # reads the expression, and learns this person's resting face
        self.mood_page = None  # the product page the expressions are read for
        self._frame = None  # newest picture waiting
        self._lock = threading.Lock()  # protects _frame
        self._wake = threading.Event()  # wakes the thread when there is work

    def start(self):  # called at the start
        """Starts the watcher thread."""
        threading.Thread(target=self._run, name="faces", daemon=True).start()  # a thread of its own

    def wanted(self):  # is there any work
        """True while any face feature is on."""
        return self.want_id or self.want_mood or self.want_gaze or self.enroll  # one of the four is on

    def offer(self, frame):  # receives the camera pictures
        """Called with every camera picture; only the newest one is kept, and only while something is wanted."""
        if not self.wanted():  # nothing needs the face
            return  # ignore the picture
        with self._lock:  # one thread at a time
            self._frame = frame  # keep only the newest one
        self._wake.set()  # wake the thread

    def on_message(self, msg):  # called for every message from the hub
        """Handles the hub messages meant for the face watcher."""
        if msg.get("type") == "user" and msg.get("state") == "signed_in":  # someone signed in
            if not self.user or self.user.get("userId") != msg.get("userId"):  # a different person
                self.look = Expression()  # with another resting face
            self.user = msg  # remember who it is
        elif msg.get("type") == "command" and msg.get("cmd") == "face_mode":  # the page says which features it needs
            if msg.get("mood") and msg["mood"] != self.mood_page:  # another product page was opened
                self.moods = MoodTracker()  # each product page starts new
            self.mood_page = msg.get("mood")  # remember which page it is
            # what the page needs right now
            self.want_id, self.want_mood, self.want_gaze = bool(msg.get("id")), bool(msg.get("mood")), bool(msg.get("gaze"))
            if self.want_id and not load_faces():  # Face ID asked but no face saved
                # tell the user what to do first
                self.send({"type": "face_id", "state": "failed", "message": "No saved face yet. Sign in with your phone, then save your face."})
        elif msg.get("type") == "command" and msg.get("cmd") == "gaze_start":  # calibration begins
            self.gaze.start()  # forget the old calibration
        elif msg.get("type") == "command" and msg.get("cmd") == "gaze_point":  # the dot the user looks at, or None
            self.gaze.target = (msg["x"], msg["y"]) if msg.get("x") is not None else None  # where the dot is, or no dot
        elif msg.get("type") == "command" and msg.get("cmd") == "gaze_fit":  # calibration ends: fit the model
            self.gaze.target = None  # no dot is shown any more
            error = self.gaze.fit()  # calculate the model
            # show the result in the log
            print(f"[faces] gaze calibration: {'error %.3f' % error if error is not None else 'not enough samples'}")
            # tell the page if it worked
            self.send({"type": "gaze_calibrated", "ok": error is not None, "error": round(error, 3) if error is not None else None})
        elif msg.get("type") == "command" and msg.get("cmd") == "face_enroll":  # "Save my face"
            if not self.user or self.user.get("userId") == "GUEST":  # only a phone-signed-in user can save a face
                # tell the user what to do first
                self.send({"type": "face_id", "state": "failed", "message": "Sign in with your phone first."})
            else:
                self.enroll = True  # begin to save the face
        self._wake.set()  # so the loop can start or stop the face ID process

    def _run(self):  # runs in the background
        """The watcher thread: checks expressions and gaze about 10 times a second, and Face ID when needed."""
        import mediapipe as mp  # loaded here so starting the service stays fast
        from mediapipe.tasks import python as mp_python  # the settings of MediaPipe
        from mediapipe.tasks.python import vision  # the face finder of MediaPipe

        # which model file to use
        options = vision.FaceLandmarkerOptions(base_options=mp_python.BaseOptions(model_asset_path=str(FACE_MODEL)),
                                               output_face_blendshapes=True, num_faces=1)  # one face, with expression scores
        faces = load_faces()  # saved faces
        # show in the log whose faces are saved
        print(f"[faces] saved faces: {', '.join(f['name'] for f in faces) or 'none yet'}")
        streak, samples, worker = (None, 0), [], None  # (who, times in a row); enrollment samples; the Face ID process
        next_id = next_mood = 0.0  # when the next checks may run
        with vision.FaceLandmarker.create_from_options(options) as landmarker:  # open the face finder
            while True:  # repeat until NOVA stops
                self._wake.wait()  # sleep until there is a picture or a command
                self._wake.clear()  # ready for the next picture
                need_id = self.enroll or (self.want_id and not self.user and faces)  # Face ID is needed now
                if worker and not need_id:  # left the face screen: free the process and its memory
                    worker = worker.close()  # end the helper program
                with self._lock:  # one thread at a time
                    frame, self._frame = self._frame, None  # take the newest picture
                if frame is None:  # there was no picture
                    continue  # wait for the next one
                now = time.monotonic()  # the current time
                rgb = None  # the picture in RGB, made only when needed
                if (self.want_mood or self.want_gaze) and now >= next_mood:  # time for an expression / gaze check
                    next_mood = now + MOOD_EVERY  # when to look again
                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)  # MediaPipe wants RGB
                    found = landmarker.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))  # find the face
                    if not found.face_landmarks and self.want_mood and self.user and self.moods.update("none", now):  # the face is gone
                        self.send({"type": "face", "mood": "none"})  # tell the page
                    if found.face_landmarks:  # a face is in view
                        self.latest = (now, [[p.x, p.y] for p in found.face_landmarks[0]])  # its 478 points
                        blend = {c.category_name: c.score for c in found.face_blendshapes[0]}  # expression scores by name
                        word = self.look.read(blend)  # read on every page that uses the face, to learn the resting face
                        changed = self.want_mood and self.moods.update(word, now)  # new steady mood, if any
                        if changed and self.user:  # it changed and somebody is signed in
                            self.send({"type": "face", "mood": changed})  # tell the page
                        if self.want_gaze:  # the page wants to know where the user looks
                            feats = features(self.latest[1], blend)  # the 9 gaze numbers
                            if self.gaze.target is not None:  # calibrating: save a sample
                                self.gaze.add(feats)  # save it for the calibration
                            elif (point := self.gaze.predict(feats)):  # calibrated: send where the user looks
                                self.send({"type": "gaze", "x": point[0], "y": point[1]})  # send the point on the screen
                if need_id and now >= next_id:  # time for a Face ID check
                    small = cv2.resize(rgb if rgb is not None else cv2.cvtColor(frame, cv2.COLOR_BGR2RGB), None, fx=ID_SCALE, fy=ID_SCALE)  # half size
                    try:
                        worker = worker or FaceIdProcess()  # start the process if needed
                        encodings = worker.encodings(small)  # descriptions of the faces in the picture
                    except (OSError, EOFError, RuntimeError, pickle.UnpicklingError) as exc:  # the process failed
                        print(f"[faces] face ID process failed: {exc}")  # show the error in the log
                        # tell the page
                        self.send({"type": "face_id", "state": "failed", "message": "Face ID is not available right now."})
                        self.want_id = self.enroll = False  # stop asking for it
                        worker = worker and worker.close()  # end the helper program
                        continue  # wait for the next picture
                    next_id = time.monotonic() + ID_EVERY  # when to look again
                    if self.enroll:  # saving the user's face
                        if len(encodings) == 1:  # exactly one face in view
                            samples.append(encodings[0])  # keep the numbers of this face
                        if len(samples) >= ENROLL_SAMPLES:  # enough samples: save them
                            save_face(faces, self.user, samples)  # write them to the file
                            self.enroll, samples = False, []  # done
                            print(f"[faces] saved the face of {self.user['name']}")  # show it in the log
                            self.send({"type": "face_id", "state": "saved", "name": self.user["name"]})  # tell the page
                        continue  # wait for the next picture
                    entry = identify(encodings[0], faces)[0] if len(encodings) == 1 else None  # who is it?
                    who = entry["userId"] if entry else None  # the number of that user, or nobody
                    streak = (who, streak[1] + 1 if who and who == streak[0] else 1)  # count matches in a row
                    if who and streak[1] >= SAME_FOR and not self.user:  # the same person several times: sign them in
                        self.user = {"type": "user", "state": "signed_in", "userId": entry["userId"],  # sign this person in
                                     "name": entry["name"], "device": "Face ID"}  # the name, and that it was by face
                        print(f"[faces] {entry['name']} signed in with Face ID")  # show it in the log
                        self.send(self.user)  # tell the page and the other services


def _self_test():  # tests the face part
    """Checks expressions, face matching, camera addresses and the Face ID process."""
    blend = lambda **k: {f"{n}{s}": v for n, v in k.items() for s in ("Left", "Right")}  # same score for both sides
    look = lambda *faces: [e.read(blend(**f)) for e in [Expression()] for f in faces][-1]  # the word after several pictures
    calm = [{"browDown": 0.02, "mouthFrown": 0.01}] * 20  # two seconds of a resting face
    assert look(*calm) == "neutral" and look(*calm, {"mouthSmile": 0.86}) == "happy"  # at rest, and a wide smile
    assert look(*calm, *[{"browDown": 0.25}] * 5) == "unhappy"  # the brows go down
    assert look(*calm, *[{"mouthFrown": 0.15, "mouthShrugLower": 0.1}] * 5) == "unhappy"  # the mouth goes down
    assert look(*calm, {"browDown": 0.3}) == "neutral" and look(*calm, {"mouthSmile": 0.2}) == "neutral"  # one picture, or a small smile, is not enough
    assert look(*[{"browDown": 0.2}] * 20) == "neutral"  # somebody whose brows are always low
    m = MoodTracker()  # a new tracker
    assert m.update("neutral", 0.0) == "neutral" and m.update("neutral", 0.1) is None  # shown at once, but only once
    assert m.update("happy", 1.0) is None and m.update("happy", 1.5) is None and m.update("happy", 2.0) == "happy"  # it has to last
    assert m.update("neutral", 2.1) is None and m.update("happy", 2.2) is None  # a short change is ignored
    assert m.update("none", 3.0) is None and m.update("none", 4.6) == "none" and m.update("neutral", 4.7) == "neutral"  # the face left and came back
    me, other = np.zeros(128), np.full(128, 0.1)  # two made-up faces, distance 1.13
    faces = [{"userId": "U001", "name": "Adham", "encodings": [list(me)]}]  # one saved face
    # the same face is found and the other one is not
    assert identify(me + 0.01, faces)[0]["userId"] == "U001" and identify(other, faces)[0] is None
    # a camera number and a phone address
    assert camera_source("1") == 1 and camera_source("192.168.1.5") == "http://192.168.1.5:8080/video"
    # an address with a port and a full address
    assert camera_source(" 10.0.0.7:4747 ") == "http://10.0.0.7:4747/video" and camera_source("http://x/y") == "http://x/y"
    worker = FaceIdProcess()  # the real face ID process, through its pipe
    try:
        assert worker.encodings(np.zeros((240, 320, 3), np.uint8)) == []  # a black picture has no face
        photo = APP.parent / "03_Course_Materials/01_Labs/Lab 6 - Face Detection and Recognition/Face Recognition/people/Mazen.jpg"  # optional test photo
        if photo.exists():  # the photo is on this computer
            rgb = cv2.cvtColor(cv2.imread(str(photo)), cv2.COLOR_BGR2RGB)  # open it
            found = worker.encodings(cv2.resize(rgb, (480, round(480 * rgb.shape[0] / rgb.shape[1]))))  # look for faces in it
            assert len(found) == 1 and len(found[0]) == 128  # one face with 128 numbers
    finally:
        worker.close()  # end the helper program
    print("face self-test passed")  # all checks passed


if __name__ == "__main__":  # only when this file is run directly
    _worker() if "--worker" in sys.argv else _self_test()  # the helper program, or the test

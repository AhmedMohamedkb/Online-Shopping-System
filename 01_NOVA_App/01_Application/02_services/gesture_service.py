"""Gesture service: webcam -> MediaPipe hand skeleton -> hand shapes and DollarPy movements -> hub.

The camera starts right away, so the user can point and pinch to choose their phone and
sign in. Only the 21 hand points, the hand shape and recognized gestures are sent to the
hub. While the "Find a product" screen is open, a small live picture is also sent to the page on this
computer (see object_finder.py), and the same on the "Try it on" screen, with where the 3D watch or phone goes
on the hand (tryon.py). Nothing is saved.

This is the only program that opens the laptop webcam.
Usage: python gesture_service.py [--camera 0] [--preview]
"""
import argparse  # reads the command-line options
import base64  # turns the JPEG picture into text for the message
import time  # clock and waiting

from camera import open_camera  # must come before cv2: it sets an option cv2 reads when it loads
import cv2  # OpenCV: pictures and drawing
import mediapipe as mp  # MediaPipe
from mediapipe.tasks import python as mp_python  # MediaPipe Tasks
from mediapipe.tasks.python import vision  # the face finder for try-on

from bus import BusClient  # connection to the hub
from color_object import ColorObject, Controller  # the colored control object
from face_watcher import FaceWatcher, PhoneCamera  # Face ID, expressions and gaze
from gestures import INDEX_TIP, MIDDLE_MCP, PinchGuard, PoseTracker, SmoothCursor, StrokeDetector, raw_pose, to_screen, to_stroke  # gesture logic
from object_finder import ObjectFinder  # YOLO product finding
from tryon import Smoother, head_pose, poses  # where the 3D products go on the hand and the head
from video_dataset import create_landmarker, detect_hand, load_templates  # MediaPipe hand finder and the recorded dataset

from paths import FACE_MODEL, HAND_MODEL as MODEL  # the MediaPipe model files
PINCH_REWIND = 0.25  # seconds the cursor goes back when the hand starts to pinch
NO_HAND_AFTER = 0.5  # seconds without a hand before the status becomes "no hand"
TRYON_WIDTH = 560    # width of the try-on picture; the hub reads at most 64 KB per message
CONNECTIONS = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (5, 9), (9, 10), (10, 11),  # pairs of hand points joined by a bone, for drawing
               # the rest of the lines between the hand points
               (11, 12), (9, 13), (13, 14), (14, 15), (15, 16), (13, 17), (0, 17), (17, 18), (18, 19), (19, 20)]


class GestureService:  # the service itself
    """Reads the camera, finds the hand, and sends shapes, gestures and the cursor to the hub."""

    def __init__(self, camera_index, preview, face_camera=None, product_camera="auto"):  # receives the options of the program
        self.camera_index = camera_index  # which webcam
        self.face_camera = face_camera  # the phone (IP Webcam) for the face watcher, or None to use this camera
        self.preview = preview  # show the debug window
        self.want_camera = True  # the page can switch the camera off
        self.tryon = None  # a Smoother while the "Try it on" screen is open
        self.tryon_head, self.face_finder = False, None  # try-on on the head, and the face finder it needs
        self.bus = BusClient("gesture", on_message=self.on_message)  # connection to the hub
        self.finder = ObjectFinder(self.bus.send, product_camera)  # YOLO product finder
        self.faces = FaceWatcher(self.bus.send)  # face features

    def on_message(self, msg):  # called for every message from the hub
        """Handles the page's commands."""
        self.faces.on_message(msg)  # the face watcher has its own commands
        if msg.get("type") == "command" and msg.get("cmd") in ("camera_start", "camera_stop"):  # camera on or off
            self.want_camera = msg["cmd"] == "camera_start"  # on or off
        elif msg.get("type") == "command" and msg.get("cmd") == "scan_start":  # "Show me a product" opened
            self.finder.start()  # start looking for products
        elif msg.get("type") == "command" and msg.get("cmd") == "scan_stop":  # and closed
            self.finder.stop()  # stop looking for products
        elif msg.get("type") == "command" and msg.get("cmd") in ("tryon_start", "tryon_stop"):  # "Try it on" opened or closed
            self.tryon = None  # first stop, so the old pose is not mixed with the new one
            self.tryon_head = msg.get("on") == "head"  # headphones go on the head, the others on the hand
            self.tryon = Smoother() if msg["cmd"] == "tryon_start" else None  # its smoother while "Try it on" is open

    def run(self):  # repeats until NOVA stops
        """The main loop: read a picture, process it, repeat."""
        if not MODEL.exists():  # the hand model is missing
            # stop and say which file is missing
            raise SystemExit(f"Missing model file: {MODEL}\nDownload hand_landmarker.task from the MediaPipe "
                             "Hand Landmarker page and place it there.")  # and where it belongs
        self.bus.start()  # connect to the hub
        self.faces.start()  # start the face watcher thread
        if self.face_camera:  # the face uses the phone camera
            PhoneCamera(self.face_camera, self.faces).start()  # start the phone camera
        with create_landmarker() as landmarker:  # the MediaPipe hand finder
            cap = None  # the open camera
            while True:  # repeat forever
                if not self.want_camera:  # the page asked for the camera to be off
                    if cap is not None:  # close it if open
                        cap.release()  # free the camera
                        cap = None  # no camera is open
                        cv2.destroyAllWindows()  # close the test window
                        self.bus.send({"type": "camera", "state": "off"})  # tell the page
                    time.sleep(0.1)  # wait a little
                    continue  # and look again
                if cap is None:  # the camera is not open yet
                    cap = self.open_camera()  # open it
                    if cap is None:  # failed: try again in 2 seconds
                        time.sleep(2)  # wait 2 seconds
                        continue  # and try again
                    self.reset()  # fresh trackers and templates
                ok, frame = cap.read()  # read one picture
                if not ok:  # the camera stopped
                    # tell the page
                    self.bus.send({"type": "camera", "state": "error", "message": "Camera stopped sending frames"})
                    cap.release()  # free the camera
                    cap = None  # no camera is open
                    time.sleep(1)  # wait a second
                    continue  # and open it again
                frame = cv2.flip(frame, 1)  # mirror it, so moving right moves right on the screen
                self.finder.offer(frame)  # give the picture to the product finder
                if not self.face_camera:  # and to the face watcher, unless it uses the phone
                    self.faces.offer(frame)  # give the picture to the face watcher
                self.process(landmarker, frame)  # find the hand and send the results

    def open_camera(self):  # opens the laptop camera
        """Opens the webcam and tells the page whether it worked."""
        cap = open_camera(self.camera_index)  # try to open it
        if cap is None:  # it did not work
            # tell the page why
            self.bus.send({"type": "camera", "state": "error", "message": "No camera found or it is in use"})
            return None  # no camera
        self.bus.send({"type": "camera", "state": "on"})  # tell the page that it works
        return cap  # give back the camera

    def reset(self):  # starts everything fresh
        """Fresh trackers each time the camera starts, and the newest gesture dataset."""
        templates, counts = load_templates()  # read the recorded dataset again
        # show how many recorded gestures there are
        print(f"[gesture] DollarPy templates from your dataset: {counts or 'none yet (using built-in shapes)'}")
        self.poses = PoseTracker()  # steady hand shapes
        self.strokes = StrokeDetector(templates)  # swipes and circles
        self.smooth = SmoothCursor()  # smooth cursor
        self.guard = PinchGuard()  # notices a pinch starting
        self.closing = False  # the hand is closing into a pinch
        self.trail = []  # recent (time, cursor) positions
        self.cursor = None  # cursor position (0..1)
        self.hand_state = None  # "tracked" or "none"
        self.last_seen = 0.0  # when the hand was last seen
        self.last_ts = 0  # last MediaPipe timestamp
        # The control object (its color is learned by 03_tools/test_control_object.py): while it is in view, its moves
        # drive the store and the hand's own gestures are ignored.
        thing = ColorObject.load()  # the learned color, or None
        self.control = Controller(thing) if thing else None  # the controller, if a color was learned
        self.control_on, self.hand_waits, self.hand_free = False, False, 0.0  # object in view; hand still ignored; since when the hand is empty
        # show in the log if it is ready
        print(f"[gesture] control object: {'ready' if thing else 'none (5_TEST_CONTROL_OBJECT.bat)'}")

    def process(self, landmarker, frame):  # works on one picture
        """Finds the hand in one picture and sends shape, gestures and cursor."""
        now = time.monotonic()  # current time in seconds
        ts = max(int(now * 1000), self.last_ts + 1)  # MediaPipe needs timestamps that always grow
        self.last_ts = ts  # remember it
        lm, world, self.side = detect_hand(landmarker, frame, ts)  # hand points on the picture and in real space
        if self.control and self.follow_control(frame, now, lm, world):  # the control object is in use
            if lm:  # the hand was seen too
                self.last_seen = now  # remember when
            lm = world = None  # this hand is holding the control object: it makes no gestures
            self.strokes.cancel()  # forget the swipe that was being made

        if lm:  # a hand is in view
            self.last_seen = now  # remember when
        state = "tracked" if now - self.last_seen < NO_HAND_AFTER else "none"  # hand status
        if state != self.hand_state:  # tell the page only when it changes
            self.hand_state = state  # remember the new status
            self.bus.send({"type": "hand", "state": state})  # send it

        pose, event = self.poses.update(lm, now, world)  # steady shape, and pinch / fist events
        if event:  # a pinch or a fist
            self.bus.send({"type": "gesture", "name": event})  # send it

        was_closing, self.closing = self.closing, self.guard.update(lm, pose, now)  # is the hand closing into a pinch?
        if self.closing and not was_closing and self.trail:  # it just started closing
            # The hand already sank a little before the closing showed: go back to just before it.
            self.cursor = next((c for at, c in reversed(self.trail) if now - at >= PINCH_REWIND), self.trail[0][1])

        if lm:  # a hand is in view
            target = to_screen(lm[INDEX_TIP] if pose in ("point", "pinch") else lm[MIDDLE_MCP])  # follow the fingertip when pointing, else the palm
            if self.closing:  # hold the cursor still while pinching so the focus does not slip
                self.smooth.pos = self.cursor  # stay at this place
                self.smooth.hold()  # do not move
            else:
                # move towards the finger or the palm
                self.smooth.move(target, "tip" if pose in ("point", "pinch") else "palm", now)
                self.cursor = self.smooth.pos  # the new place
        elif state == "none":  # the hand left: start fresh where it comes back
            self.smooth, self.cursor = SmoothCursor(), None  # no cursor
        if self.closing and self.strokes.travelled() < 0.4:  # a hand closing into a pinch moves less than this; a swipe goes on
            swipe = self.strokes.cancel()  # so it is not a swipe
        else:
            if lm:  # a hand is in view
                self.trail = [(at, c) for at, c in self.trail if now - at < 1.0] + [(now, self.cursor)]  # keep the last second
            else:
                self.trail = []  # no places to remember
            swipe = self.strokes.update(to_stroke(lm[MIDDLE_MCP]) if lm else None, pose, now)  # swipe or circle?
        if swipe:  # a swipe or a circle
            self.bus.send({"type": "gesture", **swipe})  # send it

        self.bus.send({  # the state of the hand in this picture
            "type": "frame", "pose": pose, "steady": self.closing and was_closing,  # the first closing picture re-focuses the rewound spot
            "cursor": [round(c, 4) for c in self.cursor] if lm and self.cursor else None,  # cursor position
            "stick": self.control.moves.stick if self.control_on else None,  # the control object: x, y from -1 to 1
            "landmarks": [[round(x, 4), round(y, 4)] for x, y in lm] if lm else None,  # the 21 points, to draw the hand
        })
        if self.tryon:  # "Try it on" is open
            self.send_tryon(frame, lm, world)  # send the picture and the place of the product
        if self.preview:  # debug window
            self.show_preview(frame, lm, pose)  # show the test window

    def follow_control(self, frame, now, lm, world):  # looks for the control object
        """Sends the control object's moves. Returns whether the hand's own gestures must be ignored."""
        on, move = self.control.update(frame, now, lm)  # is it in the hand, and did it move?
        if on != self.control_on:  # it appeared or went away
            self.control_on = on  # remember it
            self.hand_waits = not on  # it was put away: a hand still closed round it is not a fist
            self.bus.send({"type": "control", "on": on})  # tell the page
        if move:  # up / down / left / right
            print(f"[gesture] control object: {move}")  # show it in the log
            self.bus.send({"type": "control_move", "name": move})  # send it
        # The hand counts again once it is clearly empty: open or pointing, or out of view for half a second.
        free = raw_pose(lm, world=world) in ("palm", "point") if lm else None
        self.hand_free = 0.0 if free is False else self.hand_free or now  # since when the hand is empty (0 = not empty)
        # the hand is empty for long enough
        if self.hand_waits and now - self.hand_free > (0.15 if free else 0.5) and self.hand_free:
            self.hand_waits = False  # the hand may make gestures again
        return on or self.hand_waits  # the hand's gestures do not count now

    def find_face(self, frame):  # finds the face for the headphones
        """The 478 face points [(x, y, z), ...] of the nearest face, or None. Only used while headphones are tried on."""
        if self.face_finder is None:  # the first time only
            self.face_finder = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(  # open the face finder
                # one face, in a video
                base_options=mp_python.BaseOptions(model_asset_path=str(FACE_MODEL)), running_mode=vision.RunningMode.VIDEO, num_faces=1))
        found = self.face_finder.detect_for_video(  # look for the face
            # in this picture
            mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)), self.last_ts)
        return [(p.x, p.y, p.z) for p in found.face_landmarks[0]] if found.face_landmarks else None  # its points, or nothing

    def send_tryon(self, frame, lm, world):  # sends one picture of the try-on
        """Sends the camera picture and where the watch and the phone go on the hand (AR try-on)."""
        smoother, head = self.tryon, self.tryon_head  # keep them: another thread can change them
        if smoother is None:  # it was just closed
            return  # nothing to send
        h, w = frame.shape[:2]  # picture height and width
        if head:  # headphones
            face = self.find_face(frame)  # find the face
            pose = smoother.update(head_pose(face, w, h) if face else None)  # where the headphones go
        else:
            pose = smoother.update(poses(lm, world, w, h, self.side) if lm and world else None)  # smooth the pose
        small = cv2.resize(frame, (TRYON_WIDTH, round(h * TRYON_WIDTH / w)))  # smaller picture
        jpg = None  # the picture as text
        for quality in (70, 50, 35):  # a busy picture compresses less: lower the quality until it fits
            ok, data = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, quality])  # make a JPEG picture
            if ok and len(data) < 40000:  # small enough for one hub message
                jpg = base64.b64encode(data).decode()  # turn it into text
                break  # small enough: stop here
        self.bus.send({"type": "tryon", "image": jpg, "pose": pose})  # send both

    def show_preview(self, frame, lm, pose):  # only used for testing
        """Shows the camera with the hand skeleton in a window (nothing is recorded)."""
        h, w = frame.shape[:2]  # the height and width of the picture
        if lm:  # a hand is in view
            pts = [(int(x * w), int(y * h)) for x, y in lm]  # points in pixels
            for a, b in CONNECTIONS:  # draw the bones
                cv2.line(frame, pts[a], pts[b], (255, 144, 161), 2)  # one line
            for p in pts:  # draw the joints
                cv2.circle(frame, p, 4, (255, 255, 255), -1)  # one dot
        cv2.putText(frame, pose, (12, 32), cv2.FONT_HERSHEY_SIMPLEX, 1, (56, 178, 255), 2)  # write the shape name
        cv2.imshow("NOVA gesture preview (not recorded)", frame)  # show the picture
        cv2.waitKey(1)  # lets the window draw


if __name__ == "__main__":  # only when this file is run directly
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])  # the first line of the text above
    parser.add_argument("--camera", type=int, default=0, help="camera index (default 0)")  # the --camera option
    # the --preview option
    parser.add_argument("--preview", action="store_true", help="show a debug window with the skeleton")
    # the --product-camera option
    parser.add_argument("--product-camera", default="auto", type=lambda v: v if v in ("auto", "none") else int(v),
                        # its help text
                        help="camera for products: auto (a phone through Iriun if it sends a picture), a number, or none")
    # the --face-camera option
    parser.add_argument("--face-camera", help="camera for Face ID, expressions and gaze: the phone's IP Webcam "
                        # its help text
                        "address (192.168.1.5:8080) or a camera number; default: the same camera as the hands")
    args = parser.parse_args()  # read the options
    try:
        # start the service
        GestureService(args.camera, args.preview, args.face_camera, (None if args.product_camera == "none" else args.product_camera)).run()
    except KeyboardInterrupt:  # Ctrl+C: stop quietly
        pass  # nothing more to do

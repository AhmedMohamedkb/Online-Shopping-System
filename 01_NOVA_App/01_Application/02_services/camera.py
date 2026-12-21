"""The webcam, set up for hand tracking.

In a dim room the camera's automatic mode keeps each picture open for about 1/8 second: only 8 pictures a
second, and a moving hand is blurred. Then NOVA uses a shorter exposure and brightens the picture itself,
if there is enough light for that.

The short exposure stays in the camera after a program closes, so it is put back when NOVA stops, and
again at the next start if NOVA was killed. By hand: python camera.py --restore
"""
import os  # used to set an environment option

os.environ.setdefault("OPENCV_VIDEOIO_MSMF_ENABLE_HW_TRANSFORMS", "0")  # makes Media Foundation open in 1 s instead of 7 (must be set before cv2 loads)

import sys  # reads the command line
import time  # timing and short waits

import cv2  # OpenCV: camera and image functions

from paths import DATA  # the data folder

CHANGED = DATA / "camera_changed.tmp"  # this file exists only while the camera's own settings are changed
GOOD_FPS = 20                  # automatic mode is fine if it gives at least this many pictures a second
SHORT_EXPOSURE = -4            # exposure of 1/16 second
ENOUGH_LIGHT = 9               # with the short exposure the picture must be at least this bright (0-255)
TARGET_BRIGHTNESS, MAX_GAIN = 105, 12  # brightness we aim for, and the most we may brighten the picture


def restore(index=0):  # puts the camera back to normal
    """Puts the camera back to its own automatic settings, if NOVA changed them."""
    if not CHANGED.exists():  # nothing was changed
        return  # nothing to do
    cap = cv2.VideoCapture(index, cv2.CAP_MSMF)  # open with Media Foundation (DirectShow cannot turn auto exposure back on)
    done = cap.isOpened() and cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 1)  # switch automatic exposure on
    cap.release()  # close the camera
    time.sleep(0.4)  # give the driver a moment
    if done:  # the camera accepted the setting
        CHANGED.unlink(missing_ok=True)  # remove the marker file


class Camera:  # wraps the open camera
    """The laptop camera, with a short exposure and brightening in a dim room."""

    def __init__(self, cap, index):  # receives the open camera and its number
        self._cap, self._index, self._gain = cap, index, 1.0  # the open camera, its number, and the current brightening
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)  # ask for 640 x 480 pictures
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)  # the height of the pictures
        self.mode = self._choose()  # pick automatic or short exposure

    def _measure(self):  # measures the speed and the brightness
        """(pictures per second, brightness) once the picture has settled: it starts fast, then slows down."""
        mean, settle = 0.0, time.monotonic() + 1.5  # read for 1.5 s first so the camera settles
        while time.monotonic() < settle and self._cap.read()[0]:  # read pictures until the 1.5 seconds are over
            pass  # the pictures themselves are not used
        start = time.monotonic()  # now time 8 pictures
        for _ in range(8):  # read 8 pictures
            ok, frame = self._cap.read()  # ok is False if the camera gave no picture
            if not ok:  # camera failed
                return 0.0, 0.0  # no speed and no brightness
            mean = float(frame.mean())  # average brightness of the picture
        return 8 / max(time.monotonic() - start, 1e-3), mean  # pictures per second, brightness

    def _choose(self):  # chooses the camera mode
        """Keeps automatic mode if it is fast enough, else tries a short exposure."""
        fps, _ = self._measure()  # speed in automatic mode
        if fps >= GOOD_FPS:  # fast enough
            return f"automatic, {fps:.0f} pictures per second"  # keep the automatic mode
        CHANGED.touch()  # remember that we change the camera's settings
        self._cap.set(cv2.CAP_PROP_EXPOSURE, SHORT_EXPOSURE)  # shorter exposure
        faster, mean = self._measure()  # measure again
        if faster > fps * 1.15 and mean >= ENOUGH_LIGHT:  # clearly faster and still bright enough
            return f"dim room, {faster:.0f} pictures per second (automatic gave {fps:.0f})"  # keep the short exposure
        self._cap.release()  # it did not help: go back to automatic
        time.sleep(0.4)  # give the driver a moment
        restore(self._index)  # put the automatic settings back
        self._cap.open(self._index, cv2.CAP_DSHOW)  # open the camera again
        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)  # the width of the pictures
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)  # the height of the pictures
        return f"automatic, only {fps:.0f} pictures per second: turn on a light"  # stay slow and ask for more light

    def read(self):  # used by the services to get a picture
        """Reads one picture and brightens it if it is dark."""
        ok, frame = self._cap.read()  # take one picture
        if ok:  # the camera gave a picture
            want = min(max(TARGET_BRIGHTNESS / max(float(frame[::8, ::8].mean()), 1.0), 1.0), MAX_GAIN)  # how much to brighten (1 to MAX_GAIN), from every 8th pixel
            self._gain += 0.2 * (want - self._gain)  # change slowly so the picture does not flicker
            if self._gain > 1.15:  # only brighten when it makes a difference
                frame = cv2.convertScaleAbs(cv2.GaussianBlur(frame, (3, 3), 0), alpha=self._gain)  # soften the noise, then multiply the brightness
        return ok, frame  # give the picture to the caller

    def release(self):  # called when the service stops
        """Closes the camera and puts its settings back."""
        self._cap.release()  # close the camera
        time.sleep(0.4)  # give the driver a moment
        restore(self._index)  # put the automatic settings back


def product_camera(candidates=(1, 2)):  # looks for a phone that is used as a camera
    """The number of a second camera that sends a real picture (a phone through Iriun or DroidCam), or None.

    Iriun shows as a camera even when the phone is not connected, but then its picture is black.
    """
    for index in candidates:  # try camera 1, then 2
        cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)  # open this camera
        try:
            if not cap.isOpened():  # no such camera
                continue  # try the next number
            frames = [cap.read() for _ in range(8)]  # read 8 pictures
            if any(ok and frame.mean() > 8 for ok, frame in frames[3:]):  # any of the later ones is not black
                return index  # this camera works: use it
        finally:
            cap.release()  # always close it again
    return None  # no working second camera


def open_camera(index=0, tune=True):  # opens a camera for a service
    """The camera, or None if there is none or another program is using it.

    tune: allow a shorter exposure in a dim room (only for the laptop camera, which tracks the hand).
    """
    if not tune:  # plain camera, no tuning
        cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)  # open the camera
        if not cap.isOpened():  # missing or busy
            return None  # no camera
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)  # the width of the pictures
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)  # the height of the pictures
        return cap  # give back the plain camera
    restore(index)  # undo settings left by a NOVA that was killed
    cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)  # open with DirectShow
    if not cap.isOpened():  # missing or busy
        return None  # no camera
    camera = Camera(cap, index)  # wrap it with the tuning
    print(f"[camera] {camera.mode}")  # say which mode was chosen
    return camera  # give back the tuned camera


if __name__ == "__main__" and "--restore" in sys.argv:  # "python camera.py --restore"
    restore()  # only put the settings back, then end

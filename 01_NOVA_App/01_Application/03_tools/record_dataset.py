"""Records the gesture dataset as videos of your own hand, then trains and tests it (the Lab 5 workflow).

1. Record (close NOVA first, the camera can only be used by one program):
       3_RECORD_GESTURES.bat            (or: python 01_Application/03_tools/record_dataset.py)
   No keys needed: hold an open palm still for a second, wait for the red RECORDING text, and make the
   movement once. Then lower your hand and raise it again for the next clip. After 5 clips it moves on to
   the next gesture. Clips are saved as 01_Application/04_data/gesture_dataset/<gesture>/sample_NN.mp4.
   The keys are optional:
       1 swipe right   2 swipe left   3 swipe up   4 swipe down   5 circle
       6 fist   7 pinch   8 point up   9 point at the camera   (3 clips each, to check the hand shapes)
       SPACE  record a clip now     U  delete the last saved clip     Q / Esc  quit

2. Train and test:
       3_RECORD_GESTURES.bat --evaluate
   The hand path is read out of every video with MediaPipe. As in the lab, some samples are the
   training templates and one is the test sample. Here every sample takes a turn as the test sample,
   with all the others as templates (leave-one-out).

NOVA reads the dataset every time the camera starts, so just start it again after recording.
"""
import argparse  # reads the command-line options
import sys  # used to add the services folder to the import path
import time  # clock
from pathlib import Path  # folder paths

# Use exactly the same hand tracking and stroke code as NOVA (it lives in 02_services).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "02_services"))
from camera import open_camera  # the webcam (must come before cv2)
import cv2  # OpenCV: camera window and video files
from gesture_service import CONNECTIONS  # which hand points are joined by bones
from gestures import PoseTracker, StrokeDetector, build_templates  # gesture logic
from video_dataset import DATASET, clips, create_landmarker, detect, get_points, load_samples  # dataset helpers

KEYS = {ord("1"): "swipe_right", ord("2"): "swipe_left", ord("3"): "swipe_up", ord("4"): "swipe_down",  # key -> gesture to record
        ord("5"): "circle", ord("6"): "hand_fist", ord("7"): "hand_pinch", ord("8"): "hand_point",
        ord("9"): "hand_point_camera"}
DO = {"hand_fist": "Make a FIST and hold it, move it a little", "hand_pinch": "PINCH (thumb + index) and hold, move a little",  # what to do for the hand-shape clips
      "hand_point": "POINT UP with your index, move a little", "hand_point_camera": "POINT AT THE CAMERA, move a little"}
WINDOW = "NOVA dataset recorder"  # window title
PALM_HOLD, COUNTDOWN, CLIP_SECONDS = 0.8, 2.0, 3.5  # seconds: palm hold to start, countdown after SPACE, clip length


def target(gesture):
    """Clips wanted per gesture before moving on to the next one."""
    return 3 if gesture.startswith("hand_") else 5


def has_hand(path):
    """Whether a hand is in view for most of a hand-shape clip."""
    cap, seen, n = cv2.VideoCapture(str(path)), 0, 0  # the video; pictures with a hand; all pictures
    with create_landmarker() as landmarker:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            n += 1
            seen += detect(landmarker, frame, n * 33) is not None  # count pictures with a hand (33 ms apart)
    cap.release()
    return n > 0 and seen / n > 0.6  # a hand in over 60% of the pictures


def save(gesture, frames, seconds):
    """Writes the clip. Returns its path, or None (and no file) if no clear movement can be read from it."""
    folder = DATASET / gesture
    folder.mkdir(parents=True, exist_ok=True)  # create the gesture's folder if needed
    files = clips(gesture)
    n = int(files[-1].stem.split("_")[1]) + 1 if files else 1  # next sample number
    path = folder / f"sample_{n:02d}.mp4"
    h, w = frames[0].shape[:2]
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), len(frames) / seconds, (w, h))  # MP4 at the real picture rate
    if not writer.isOpened():
        raise SystemExit(f"Could not write the video {path}")
    for frame in frames:
        writer.write(frame)
    writer.release()
    good = has_hand(path) if gesture.startswith("hand_") else get_points(path, gesture) is not None  # check the clip
    if not good:  # unusable: delete it
        path.unlink()
        return None
    return path


def draw(frame, lm, gesture, status, color):
    """Skeleton and text for the window only; the saved clip stays clean."""
    frame = frame.copy()  # draw on a copy
    h, w = frame.shape[:2]
    if lm:  # draw the hand
        pts = [(int(x * w), int(y * h)) for x, y in lm]
        for a, b in CONNECTIONS:
            cv2.line(frame, pts[a], pts[b], (255, 144, 161), 2)
        for p in pts:
            cv2.circle(frame, p, 4, (255, 255, 255), -1)
    font = cv2.FONT_HERSHEY_SIMPLEX
    counts = "  ".join(f"{k - 48}:{g.replace('hand_', '')} {len(clips(g))}/{target(g)}" for k, g in KEYS.items())  # clips done per gesture
    cv2.rectangle(frame, (0, 0), (w, 70), (20, 20, 20), -1)  # dark bar at the top
    cv2.putText(frame, f"Gesture: {gesture}", (10, 22), font, 0.6, (56, 178, 255), 2)
    cv2.putText(frame, status, (10, 44), font, 0.55, color, 1)
    cv2.putText(frame, counts, (10, 64), font, 0.32, (200, 200, 200), 1)
    cv2.putText(frame, "Hold open palm = record   1-5 gesture   U undo   Q quit", (10, h - 12), font, 0.5, (255, 255, 255), 1)
    cv2.imshow(WINDOW, frame)


def record(camera):
    """The recording window."""
    white, red, yellow = (255, 255, 255), (80, 80, 255), (0, 220, 255)  # text colors (BGR)
    ready = "Hold your open palm still to record"
    gesture = next((g for g in KEYS.values() if len(clips(g)) < target(g)), "swipe_right")  # first gesture that still needs clips
    message, saved = ready, []  # status text; clips saved in this session (for undo)
    poses, palm_since, gone_since, armed = PoseTracker(), None, None, True  # hand shapes; palm held since; hand gone since; ready to record
    cap = open_camera(camera)
    if cap is None:
        raise SystemExit("No camera found or it is in use. Close NOVA (or the other program) and try again.")
    go_at, frames, last_ts = None, [], 0  # go_at: when the clip starts (None = not recording)
    cv2.namedWindow(WINDOW)
    cv2.setWindowProperty(WINDOW, cv2.WND_PROP_TOPMOST, 1)  # keep the window on top
    with create_landmarker() as landmarker:
        while True:
            ok, frame = cap.read()
            if not ok:
                print("The camera stopped sending frames.")
                break
            frame = cv2.flip(frame, 1)  # mirror so moving right moves right on screen
            now = time.monotonic()
            last_ts = max(int(now * 1000), last_ts + 1)  # MediaPipe needs growing timestamps
            lm = detect(landmarker, frame, last_ts)  # the hand points
            pose, _ = poses.update(lm, now)  # the hand shape
            if go_at is None:  # not recording
                # An open palm held for a moment starts a clip. After each clip the hand has to go away
                # first, so bringing it back never records by accident.
                gone_since = (gone_since or now) if lm is None else None
                armed = armed or (gone_since is not None and now - gone_since > 0.4)
                palm_since = (palm_since or now) if armed and pose == "palm" else None
                if palm_since and now - palm_since >= PALM_HOLD:  # palm held long enough: start
                    go_at, frames, armed, palm_since = now, [], False, None
                    print(f"Recording {gesture}")
            status, color = message, white
            if go_at is not None and now < go_at:  # counting down
                status, color = f"Open your palm... {int(go_at - now) + 1}", yellow
            elif go_at is not None:  # recording
                frames.append(frame)
                status, color = "RECORDING - " + DO.get(gesture, f"make the {gesture} now"), red
                if now - go_at >= CLIP_SECONDS:  # clip finished
                    draw(frame, lm, gesture, "Checking the clip...", yellow)
                    cv2.waitKey(1)
                    path = save(gesture, frames, now - go_at)
                    if path:
                        saved.append(path)
                    message = f"Saved {gesture}/{path.name}. Lower your hand, then again" if path else "No clear movement, not saved. Lower your hand and try again"
                    print(message)
                    if path and len(clips(gesture)) == target(gesture):  # this gesture has all its clips
                        todo = [g for g in KEYS.values() if len(clips(g)) < target(g)]
                        gesture = todo[0] if todo else gesture  # move on to the next one
                        message = f"Done! Lower your hand. Next: {gesture}" if todo else "All done! Press Q to finish"
                        print(message)
                    go_at, frames = None, []
                    status, color = message, white
            draw(frame, lm, gesture, status, color)

            key = cv2.waitKey(1) & 0xFF  # the key pressed, if any
            if key in (ord("q"), 27) or cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:  # Q, Esc or window closed
                break
            if go_at is not None:
                continue  # no other keys in the middle of a clip
            if key == ord(" "):  # SPACE: record after a countdown
                go_at, frames = time.monotonic() + COUNTDOWN, []
            elif key in KEYS:  # 1-9: choose a gesture
                gesture, message = KEYS[key], f"{KEYS[key]} selected. {ready}"
            elif key == ord("u") and saved:  # U: delete the last clip
                removed = saved.pop()
                removed.unlink(missing_ok=True)
                message = f"Deleted {removed.parent.name}/{removed.name}"
    cap.release()
    cv2.destroyAllWindows()
    evaluate()  # test what was recorded


def evaluate():
    """Leave-one-out test: every sample is tested against templates made from all the others."""
    samples = load_samples()
    if not samples:
        print("No samples yet. Double-click 3_RECORD_GESTURES.bat to record them.")
        return
    print("Samples per gesture:", {g: len(runs) for g, runs in samples.items()})
    results, times = {}, []  # answers per gesture; time for each classification
    for gesture, runs in samples.items():
        for i, test in enumerate(runs):
            train = {g: [r for j, r in enumerate(rs) if not (g == gesture and j == i)] for g, rs in samples.items()}  # all samples except the test one
            detector = StrokeDetector(build_templates({g: rs for g, rs in train.items() if rs}))
            start = time.perf_counter()
            got = detector.classify(test)
            times.append(time.perf_counter() - start)
            name = got["name"] if got else "too small"
            results.setdefault(gesture, []).append(name)
            mark = "OK " if name == gesture else "BAD"
            score = f"{got['score']:.2f}" if got and "score" in got else "-"
            print(f"  {mark} test {gesture:12s} sample {i + 1:02d} -> {name:13s} score {score}")
    total = sum(len(r) for r in results.values())
    correct = sum(r.count(g) for g, r in results.items())
    print("\nAccuracy per gesture:")
    for g, r in results.items():
        print(f"  {g:12s} {r.count(g)}/{len(r)}")
    print(f"Overall: {correct}/{total} = {100 * correct / total:.0f}%")
    print(f"Time taken to classify: {1000 * sum(times) / len(times):.1f} ms per sample")


if __name__ == "__main__":  # only when this file is run directly
    parser = argparse.ArgumentParser(description="Record and test the DollarPy gesture dataset")
    parser.add_argument("--camera", type=int, default=0, help="camera index (default 0)")
    parser.add_argument("--evaluate", action="store_true", help="only train and test on the recorded samples")
    args = parser.parse_args()
    evaluate() if args.evaluate else record(args.camera)

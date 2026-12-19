"""Teaches NOVA your own products with short videos, so the product camera recognizes them.

Close NOVA first (only one program can use the camera), then:  4_TEACH_PRODUCTS.bat
Follow the big text. SPACE (or a click) starts each 5-second clip after a countdown, so you have time to
pick the product up. Hold it in the square and turn it slowly. Two clips each: move a little for the second.
    SPACE / click  record        N  skip this product        U  delete the last clip        Q / Esc  quit
4_TEACH_PRODUCTS.bat --evaluate tests what is already recorded.
"""
import argparse  # reads the command-line options
import sys  # used to add the services folder to the import path
import time  # clock
from pathlib import Path  # folder paths

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "02_services"))  # use NOVA's own code from 02_services
from camera import open_camera, product_camera  # the cameras (must come before cv2)
import cv2  # OpenCV: camera window and video files
from product_learner import DATASET, NOTHING, SOURCE, taught_with, PRODUCTS, clips, evaluate, guide, load_net  # product learning

WINDOW = "NOVA - teach your products"  # window title
COUNTDOWN, SECONDS, CLIPS = 3.0, 5.0, 2  # countdown seconds, clip seconds, clips per product
NAMES = {NOTHING: "NOTHING: empty hands, move them around", "phone": "PHONE", "laptop": "LAPTOP", "mouse": "MOUSE",  # text shown for each product
         "watch": "SMART WATCH", "tv": "TV (or a monitor)", "headphones": "HEADPHONES", "charger": "CHARGER HEAD",
         "cable": "CHARGER CABLE"}


def save(name, frames, seconds):
    """Writes one clip to 04_data/product_dataset/<name>/sample_NN.mp4 and returns its path."""
    folder = DATASET / name
    folder.mkdir(parents=True, exist_ok=True)
    files = clips(name)
    path = folder / f"sample_{int(files[-1].stem.split('_')[1]) + 1 if files else 1:02d}.mp4"  # next sample number
    h, w = frames[0].shape[:2]
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), len(frames) / seconds, (w, h))
    if not writer.isOpened():
        raise SystemExit(f"Could not write the video {path}")
    for frame in frames:
        writer.write(frame)
    writer.release()
    return path


def record(camera):
    """The recording window."""
    if camera == "auto":  # teach with the same camera NOVA uses for products
        camera = product_camera()
        camera = 0 if camera is None else camera
    print(f"Recording with camera {camera}" + (" (phone)" if camera else " (laptop)"))
    mirror = camera == 0  # only the laptop camera faces you; a phone's back camera is not mirrored
    source = "laptop" if camera == 0 else "phone"
    if taught_with() not in (None, source) and any(clips(n) for n in [NOTHING, *PRODUCTS]):  # old clips were made with the other camera
        raise SystemExit(f"The clips so far were recorded with the {taught_with()} camera, and this is the {source} camera. "
                         "Mixing them does not work: move 04_data/product_dataset out of the project first, or use the other camera.")
    DATASET.mkdir(parents=True, exist_ok=True)
    SOURCE.write_text(source, encoding="utf-8")  # remember which camera was used
    cap = open_camera(camera, tune=camera == 0)
    if cap is None:
        raise SystemExit("No camera found or it is in use. Close NOVA (or the other program) and try again.")
    todo = [n for n in [NOTHING, *PRODUCTS] for _ in range(CLIPS - min(len(clips(n)), CLIPS))]  # the clips still needed, in order
    saved, go_at, frames, clicked = [], None, [], []  # clips saved (for undo); when recording starts; pictures; mouse clicks
    cv2.namedWindow(WINDOW)
    cv2.setWindowProperty(WINDOW, cv2.WND_PROP_TOPMOST, 1)  # keep the window on top
    cv2.setMouseCallback(WINDOW, lambda e, *_: clicked.append(1) if e == cv2.EVENT_LBUTTONDOWN else None)  # a click works like SPACE
    font = cv2.FONT_HERSHEY_SIMPLEX
    while True:
        ok, frame = cap.read()
        if not ok:
            print("The camera stopped sending frames.")
            break
        if mirror:
            frame = cv2.flip(frame, 1)
        now, color = time.monotonic(), (255, 255, 255)
        name = todo[0] if todo else None  # the product to record now
        if name is None:
            status = "All done! Press Q"
        elif go_at is None:  # waiting for SPACE
            status = "Press SPACE when ready   (N = skip)"
        elif now < go_at:  # counting down
            status, color = f"Get ready... {int(go_at - now) + 1}", (0, 220, 255)
        else:  # recording
            frames.append(frame)
            status, color = f"RECORDING {max(0, SECONDS - (now - go_at)):.0f}   turn it slowly", (80, 80, 255)
            if now - go_at >= SECONDS:  # clip finished: save it
                saved.append((name, save(name, frames, now - go_at)))
                print(f"Saved {name}/{saved[-1][1].name}")
                todo.pop(0)
                go_at, frames = None, []
        view = frame.copy()  # draw on a copy, the clip stays clean
        h, w = view.shape[:2]
        x, y, s = guide(view)
        cv2.rectangle(view, (x, y), (x + s, y + s), color, 2)  # the square to hold the product in
        cv2.rectangle(view, (0, 0), (w, 72), (20, 20, 20), -1)  # dark bar at the top
        if name:
            part = CLIPS - todo.count(name) + 1  # which clip of this product
            cv2.putText(view, f"{NAMES[name]}  ({part}/{CLIPS})", (12, 30), font, 0.8, (56, 178, 255), 2)
        cv2.putText(view, status, (12, 60), font, 0.65, color, 2)
        cv2.imshow(WINDOW, view)
        key = cv2.waitKey(1) & 0xFF  # the key pressed, if any
        start = key == ord(" ") or bool(clicked)  # SPACE or click
        clicked.clear()
        if key in (ord("q"), 27) or cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:  # Q, Esc or window closed
            break
        if go_at is not None or not (name or saved):  # no keys while recording
            continue
        if start and name:  # start a clip after the countdown
            go_at, frames = time.monotonic() + COUNTDOWN, []
        elif key == ord("n") and name:  # N: skip this product
            todo = [n for n in todo if n != name]
        elif key == ord("u") and saved:  # U: delete the last clip and record it again
            last, path = saved.pop()
            path.unlink(missing_ok=True)
            todo.insert(0, last)
    cap.release()
    cv2.destroyAllWindows()
    test()  # test what was recorded


def test():
    """Learns from the clips and tests how well each one is recognized."""
    if not any(clips(n) for n in PRODUCTS) or not clips(NOTHING):
        print("Nothing to learn yet: record NOTHING and at least one product.")
        return
    print("Learning your products, this takes a minute or two...")
    evaluate(load_net())
    print("Done. Start NOVA and try the Camera page.")


if __name__ == "__main__":  # only when this file is run directly
    parser = argparse.ArgumentParser(description="Teach NOVA your own products")
    parser.add_argument("--camera", default="auto", type=lambda v: v if v == "auto" else int(v),
                        help="camera index, or auto: the phone through Iriun if it sends a picture, else the laptop (default)")
    parser.add_argument("--evaluate", action="store_true", help="only test what is already recorded")
    args = parser.parse_args()
    test() if args.evaluate else record(args.camera)

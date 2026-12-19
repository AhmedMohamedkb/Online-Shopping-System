"""Can the laptop camera follow your control object by its color? Learns the color, then measures it.

Close NOVA first (it uses the laptop camera). Press SPACE (or click) to start each step:
  1. object away, empty hand in view      2. object held inside the box, turned slowly
  3. learn more: move and tilt it everywhere
  4-7. practice up, down, right, left: 5 times each, one move at every "NOW!"
  8. test: object away again, move your empty hand
NOVA fits its settings to your moves, and steps 4 to 8 give the score. Pictures are never saved, only the color table
and the path of the object during practice (positions).   --practice: only steps 4 to 7.   Q / Esc quits.
"""
import sys  # command line and import path
import time  # clock
from pathlib import Path  # folder paths

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "02_services"))  # use NOVA's own code from 02_services
from camera import open_camera  # the webcam (must come before cv2)
import cv2  # OpenCV: camera window and drawing
import numpy as np  # math and saving the practice
from color_object import BOX, FILE, ColorObject, Controller, Learner, fit_problem, learn_moves, practice_score  # control object logic

PRACTICE = FILE.with_name("control_practice.npz")  # where the practice paths are saved
WINDOW = "NOVA - control object test"  # window title
COUNTDOWN = 3.0  # seconds before each step starts
STEPS = [("away", 5, "1/8  Put it AWAY. Wave your EMPTY hand"), ("object", 5, "2/8  HOLD IT IN THE BOX, turn it slowly"),  # (name, seconds, text) of each step
         ("more", 10, "3/8  Move and TILT it everywhere, slowly"),
         *[(d, 14, f"{n}/8  {d.upper()} x5: hold still, at NOW! move {d} and back") for n, d in enumerate(("up", "down", "right", "left"), 4)],
         ("empty", 10, "8/8  TEST: put it AWAY, wave empty hand")]
DIRECTIONS = ("up", "down", "right", "left")  # the practice steps
CUES = [1.5 + 2.5 * i for i in range(5)]  # seconds into a practice step when "NOW!" shows


def main(practice_only=False):
    """The test window, step by step."""
    cap = open_camera(0)
    if cap is None:
        raise SystemExit("The laptop camera is in use. Close NOVA and try again.")
    clicked, step, go_at, thing, verdict = [], 0, None, None, ""  # mouse clicks; current step; when it starts; the object; final result text
    last_step = len(STEPS)
    if practice_only:  # the color is known already: only up, down, right and left
        thing, step, last_step = ColorObject.load(), 3, 7
        if thing is None:
            raise SystemExit("No color learned yet: run it without --practice first.")
    control = None  # used in the last step, as NOVA uses it
    learner, seen = Learner(), {"move": [], "empty": []}  # color learner; found / not found per picture
    practice, hidden, gap = {d: ([], []) for d in DIRECTIONS}, 0.0, 0.0  # (cue times, path) per direction; last time seen; longest time not seen
    cv2.namedWindow(WINDOW)
    cv2.setWindowProperty(WINDOW, cv2.WND_PROP_TOPMOST, 1)  # keep the window on top
    cv2.setMouseCallback(WINDOW, lambda e, *_: clicked.append(1) if e == cv2.EVENT_LBUTTONDOWN else None)  # a click works like SPACE
    font = cv2.FONT_HERSHEY_SIMPLEX
    while True:
        ok, frame = cap.read()
        if not ok:
            print("The camera stopped sending pictures.")
            break
        frame = cv2.flip(frame, 1)  # mirror like NOVA
        now = time.monotonic()
        got = thing.find(frame, now) if thing else None  # where the object is, if known
        title, color = verdict or STEPS[min(step, len(STEPS) - 1)][2], (255, 255, 255)
        if step >= last_step:
            status = "Finished. Press Q"
        elif go_at is None:
            status = "Press SPACE when ready"
        elif now < go_at:  # counting down
            status, color = f"Get ready... {int(go_at - now) + 1}", (0, 220, 255)
        else:  # the step is running
            name, seconds, _ = STEPS[step]
            status, color = f"GO  {max(0, seconds - (now - go_at)):.0f}", (80, 80, 255)
            if name == "away":  # learn the room's colors
                learner.room(frame)
            elif name == "object":  # learn the object's colors
                learner.held(frame)
            elif name == "more":  # learn more of the object's colors while it moves
                if got:
                    learner.more(frame, thing)
                    thing.table = learner.table()
            else:
                if name == "empty":  # judged as NOVA does: a still green thing in the room does not count
                    control = control or Controller(ColorObject(thing.table, thing.fit))
                    seen["empty"].append(control.update(frame, now)[0])  # it should NOT be found
                else:
                    seen["move"].append(got is not None)  # it should be found
                if name != "empty":  # a practice step
                    cues, positions = practice[name]
                    if not cues:  # first picture of the step: set the "NOW!" times
                        cues.extend(go_at + c for c in CUES)
                        hidden = now
                    hidden = now if got else hidden
                    gap = max(gap, now - hidden)  # longest time the object was lost
                    if got:
                        positions.append((now, got["x"], got["y"]))  # save its path
                    done = sum(now >= c for c in cues)  # cues passed so far
                    if any(0 <= now - c < 0.7 for c in cues):  # show "NOW!" for 0.7 s
                        status, color = f"NOW!  {name.upper()} and back   ({done}/5)", (80, 255, 80)
                    else:
                        status, color = f"hold still...   ({done}/5)", (0, 220, 255)
            if now - go_at >= seconds:  # the step is over
                print(f"step {step + 1} done: {name}")
                if name == "object":  # the color is learned: start following it
                    thing = ColorObject(learner.table())
                if step == last_step - 1:  # the last step: score everything and save
                    np.savez_compressed(PRACTICE, **{f"{d}_{k}": np.array(v) for d, pair in practice.items() for k, v in zip(("cues", "path"), pair)})
                    hit, false = np.mean(seen["move"]), np.mean(seen["empty"]) if seen["empty"] else 0.0  # found while moving; found by mistake
                    paths = {d: practice[d][1] for d in DIRECTIONS}
                    fit = learn_moves(paths)  # this person's home and directions
                    score, problem = practice_score(paths, fit), fit_problem(fit)
                    right = sum(min(r, 5) for r, _ in score.values())
                    wrong = sum(w for _, w in score.values())
                    good = hit >= 0.9 and false <= 0.03 and right >= 17 and wrong <= 1 and not problem  # pass marks
                    if not problem:
                        thing.fit = fit
                    print(f"RESULT seen while moving {hit:.0%} of {len(seen['move'])}, false with empty hand {false:.0%} "
                          f"of {len(seen['empty'])}, longest gap {gap:.1f} s, moves (right, wrong) {score}: {right}/20 right, {wrong} wrong, problem: {problem} -> {'GOOD' if good else 'NOT GOOD ENOUGH'}")
                    verdict = f"{'GOOD' if good else 'NOT GOOD'}: moves {right}/20, wrong {wrong}, seen {hit:.0%}"
                    thing.save()  # save the color table and moves
                    print(f"saved {FILE.name}")
                step, go_at = step + 1, None  # next step
        view = frame.copy()  # draw on a copy
        h, w = view.shape[:2]
        if step == 1:  # show the box to hold the object in
            cv2.rectangle(view, (int(BOX[0] * w), int(BOX[1] * h)), (int(BOX[2] * w), int(BOX[3] * h)), (80, 255, 80), 3)
        if got:  # mark the object: a circle and a line along its long side
            centre = (int(got["x"] * w), int(got["y"] * h))
            a = np.radians(got["angle"])
            tip = (int(np.cos(a) * 60), int(np.sin(a) * 60))
            cv2.line(view, (centre[0] - tip[0], centre[1] - tip[1]), (centre[0] + tip[0], centre[1] + tip[1]), (0, 255, 0), 4)
            cv2.circle(view, centre, 14, (0, 255, 0), 3)
        cv2.rectangle(view, (0, 0), (w, 72), (20, 20, 20), -1)  # dark bar at the top
        cv2.putText(view, title, (10, 28), font, 0.7, (56, 178, 255), 2)
        cv2.putText(view, status, (10, 60), font, 0.65, color, 2)
        cv2.imshow(WINDOW, view)
        key = cv2.waitKey(1) & 0xFF  # the key pressed, if any
        start = key == ord(" ") or bool(clicked)  # SPACE or click
        clicked.clear()
        if key in (ord("q"), 27) or cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:  # Q, Esc or window closed
            break
        if start and go_at is None and step < last_step:  # start the next step after a countdown
            go_at = now + COUNTDOWN
    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":  # only when this file is run directly
    main("--practice" in sys.argv)

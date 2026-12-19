# NOVA user experiment: protocol (10 participants)

Rubric item: **Record experiments with 10 users** (Phase II). This folder has everything needed to run it:

| File | What it is | Who uses it |
|---|---|---|
| `Experiment_Protocol.md` | This guide: setup, script, tasks, what is recorded | Facilitator |
| `Consent_Form.docx` | Signed by each participant **before** anything else. Has their name, so it is kept apart from the answers | Participant |
| `Questionnaire.docx` | Part A before the test, Part B after each task (facilitator writes), Part C after the test (SUS + NOVA questions). Only the participant code is written on it | Participant + facilitator |
| `Results_Sheet.xlsx` | Paste the recorded task log and type in the questionnaire answers; the Summary sheet calculates the results and charts | Whoever writes the report |

NOVA records each task by itself (experiment mode); nobody needs a stopwatch.

## 1. What we measure

| Measure | How | Where |
|---|---|---|
| Task completion | NOVA sees the task done (success), or the facilitator marks it failed (F) or skipped (K), or 3 minutes pass (timeout) | Task log `result` |
| Time on task | From pressing N to the task being done, in seconds | Task log `seconds` |
| Errors | Gestures NOVA did not recognize + pinches with nothing highlighted | Task log `errors` (and its parts) |
| Effort | Number of gestures, pinches, fists, swipes, circles | Task log |
| Ease per task | Single Ease Question (SEQ), 1 = very difficult … 7 = very easy, asked after each task | Questionnaire Part B → sheet "Task ease" |
| Overall usability | System Usability Scale (SUS), 10 items → score 0–100 (68 is average) | Questionnaire Part C → sheet "SUS" |
| NOVA features | 8 statements about gestures, sign-in, try-on, camera, suggestions, eye tracking, privacy (1–5) | Questionnaire Part C → sheet "NOVA questions" |
| Opinions | 3 open questions | Questionnaire Part C (quote them in the report) |

## 2. Before the study (once)

1. Register the **lab phone**: start NOVA, choose a style, **With my phone**, open the phone's Bluetooth settings and pick it in the list. Every participant signs in with this phone, so nobody's own phone is stored.
2. Have two real products for task 5: a phone and a computer mouse.
3. Print, per participant: 1 consent form and 1 questionnaire. Write the code (P01 … P10) on the questionnaire, never on the consent form.
4. Do a full dry run with a teammate as **P00**, then delete its rows (section 6).

## 3. Setup (before each participant)

- Good, even light on the participant's face and hands; no strong window behind them.
- Laptop on a table, camera at about eye level, participant about 60–80 cm away, standing or sitting.
- Optional: phone on a stand next to the screen as the face camera (`2_START_NOVA_PHONE.bat`, see the main README).
- **Restart NOVA** (close the START_NOVA window, double-click `1_START_NOVA.bat`) so the participant starts signed out
  with an empty cart. Press F11 for full screen.
- Lab phone ready, with its Bluetooth settings page open.

## 4. Session script (about 20 minutes)

1. **Welcome (2 min).** "Thank you for helping us. We are testing the store, not you. Please think aloud. You can
   stop at any time." Give the consent form; it must be signed before continuing.
2. **Part A of the questionnaire (2 min).**
3. **Practice (1 min, not recorded).** Show the gesture guide at the bottom of the screen: *point* to highlight,
   *pinch* to choose, *open palm + swipe* to move, *fist* to go back. Let them point at the style cards without pinching.
4. **Start recording.** Press **X**, type the code (for example `P03`). The dark bar at the top shows the code.
5. **Tasks (about 12 min).** For each task in the table below:
   - Read the task **exactly as written**, then press **N**. The bar shows the task and a timer.
   - Do not help. If they are stuck for more than 60 seconds you may give **one** hint; write "hint" in Part B.
   - The task ends by itself when NOVA sees it done (the bar shows "success"). If they give up, press **F**.
     If the task cannot be done (for example no real product at hand), press **K**. After 3 minutes it ends as a timeout.
   - Ask: "How easy or difficult was that, from 1 very difficult to 7 very easy?" Write it in Part B.
6. **End.** After task 9 press **X**. This saves the session and clears the lab phone's history for the next person.
   The bar must have said **saved** (green), never "not saved" (red).
7. **Part C of the questionnaire (5 min):** SUS, the NOVA statements and the open questions.
8. Thank them.

### Facilitator keys (experiment mode)

| Key | Does |
|---|---|
| **X** | Start a session (asks for the code) / end it |
| **N** | Start the next task |
| **F** | The running task failed (participant gave up) |
| **K** | Skip the running task |

The keys only work on the NOVA page. A participant's hand gestures never press them.

## 5. The tasks

Read the "Say" text aloud. NOVA decides "done" as in the last column.

| # | Say | NOVA counts it done when |
|---|---|---|
| T1 | "Choose a style, then sign in with this phone." (hand them the lab phone) | Someone is signed in |
| T2 | "Find the headphones and open them." | The Headphones page is open |
| T3 | "Turn the 3D headphones around with your hand." | The 3D model is being turned by the hand (pinch on it) |
| T4 | "Add the headphones to your cart." | The cart has headphones |
| T5 | "Open the camera and show it a real product." (give them the phone or mouse) | The camera screen has recognized a product |
| T6 | "Try on the smart watch on your wrist." | The 3D watch has been on their wrist for 2 seconds |
| T7 | "Place your order." | The "Thank you" page is shown |
| T8 | "Remove one product from your history." | A product was removed from My history |
| T9 | "Turn on eye tracking and follow the dots." | Eye tracking was calibrated |

If a task is already done when you press N (for example someone is still signed in), NOVA does not start it and
the bar says so: fix the screen (usually by restarting NOVA) and press N again.

## 6. After the study

1. The results are in `01_Application/04_data/experiments/`:
   - `results.csv`: one row per task (participant, task, result, seconds, errors, gesture counts, sign-in, gaze error).
   - `P01.jsonl` …: everything that was sent for that participant, as a backup.
   If a participant's session had to be restarted, delete the rows of the unfinished session from `results.csv`
   (the `session` column tells them apart). Delete the P00 dry-run rows.
2. Open `results.csv` in Excel, select all, copy, and paste into cell A1 of the **Task log** sheet of `Results_Sheet.xlsx`.
3. Type Part A into **Participants**, Part B into **Task ease**, Part C into **SUS** and **NOVA questions**.
4. The **Summary** sheet now shows, per task: completion rate, mean and SD time, mean errors, mean ease; and overall:
   mean SUS with its grade, the NOVA statement averages, and two charts for the report.

## 7. Privacy and ethics

- Participants are only ever named by code. The list that links names to codes is the signed consent forms,
  kept on paper in a closed folder, separate from the questionnaires.
- The camera picture is processed live and never saved. Face ID is not used in the test (everyone signs in with the
  lab phone); eye tracking stores no picture, only where on the screen people looked.
- `04_data/experiments/` is excluded from git (`.gitignore`). Share only the anonymous Results_Sheet in the report.
- Participants may stop at any time; their rows are then deleted.

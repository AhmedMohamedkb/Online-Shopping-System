# Comparison test: hand, control object, mouse (5 participants)

Phase IV items: **Record Experiments for 5 users** (1) and **Writing results of the Experiments using Anova** (2).

Question: does the way of controlling the store change how fast, how correctly and how happily people use it?
Every participant uses all three techniques (within subjects), in a rotated order, so about 15 minutes per person.

## Before the first participant

1. Set up the lamp and the laptop the way they will stay. Run `5_TEST_CONTROL_OBJECT.bat` there once.
2. Do one full practice run yourself with the number **0** (saved as P00), then delete the folder `01_Application/04_data/experiments`.
3. Print a consent form per person (`Consent_Form.docx`). Names stay on that paper only; NOVA stores codes.

The control object's moves were learned from one person. If they do not work for a participant during practice, let that
participant run `5_TEST_CONTROL_OBJECT.bat --practice` first (1 minute), and do the same for every participant.

## With each participant

| Step | What to do |
|---|---|
| 1 | The consent form is signed. Say: "We are testing the store, not you. You can stop at any time." |
| 2 | Start NOVA. When the camera is on, press **C** and type the number: **1**, **2**, ... in order (saved as P01, P02). The number decides the order of the techniques |
| 3 | The bar at the top shows which technique is next. Show it once, then let them practise for **one minute**. The other techniques are locked |
| 4 | Read the task in quotes aloud, then press **N**. The time starts now. Do not help |
| 5 | The task ends by itself. If they give up, press **F**. After 90 seconds it ends as a timeout |
| 6 | After three tasks they answer three questions with the mouse |
| 7 | Steps 3 to 6 again for the other two techniques, until the bar says **Finished**. Press **C** |

The bar must say **saved** (green) before you close NOVA. If a session was stopped early, do it again with the same number:
only complete sessions count.

## The tasks (the same for every technique)

| Task | Say |
|---|---|
| C1 | "Open the ..." (one product away from the first) |
| C2 | "Go back, then open the ..." (three products away) |
| C3 | "Add it to the cart and place the order." |

## What is measured

| Measure | How |
|---|---|
| Time per task | Seconds from N until the task is done; failed or timed out counts as 90 |
| Wrong actions | Times a page was opened that the task did not need |
| Satisfaction, engagement, ease of use | One question each, 1 to 7, after each technique |

## Results

Double-click **`6_ANOVA_RESULTS.bat`**. It calculates a one-way repeated measures ANOVA for every measure, with means, standard
deviations, effect size, Holm-corrected paired t-tests, charts and a sentence for the report, and saves
`01_Application/04_data/experiments/ANOVA_Results.html` (Word can open it). It warns while there are fewer than 5 participants.

Never type in or change results by hand: the raw data is in `comparison.csv` and `ratings.csv` next to it.

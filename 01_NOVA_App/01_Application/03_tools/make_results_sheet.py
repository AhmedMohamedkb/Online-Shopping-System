"""Builds 03_Documentation/07_Experiments/Results_Sheet.xlsx, the sheet the user-test results go into.

The sheet is already built; run this only to change it.

Usage: python make_results_sheet.py [output.xlsx]
"""
import sys  # command line
from pathlib import Path  # folder paths

import xlsxwriter  # writes Excel files

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[3] / "03_Documentation/07_Experiments/Results_Sheet.xlsx"  # output file (the project's documentation folder by default)
FIELDS = ["participant", "session", "task_no", "task", "result", "seconds", "errors", "gestures", "pinches",  # columns of results.csv
          "pinch_nothing", "fists", "swipes", "circles", "unrecognized", "signin", "gaze_error", "ended_at"]  # = experiment_logger.FIELDS
TASKS = ["T1 Sign in", "T2 Open the headphones", "T3 Turn the 3D model", "T4 Add to cart", "T5 Find with the camera",  # the 9 test tasks
         "T6 Try on the watch", "T7 Place the order", "T8 Edit your history", "T9 Eye tracking"]  # = experiment.js EXP_TASKS
SUS = ["Use it frequently", "Unnecessarily complex", "Easy to use", "Need technical support", "Well integrated",  # the 10 SUS questions (short)
       "Too much inconsistency", "Most people learn quickly", "Cumbersome", "Felt confident", "Needed to learn a lot"]
NOVA = ["Gestures easy to learn", "No choosing by mistake", "Phone sign-in easy", "Try-on helped imagine owning",  # NOVA's own 8 statements
        "Camera finding useful", "Suggestions relevant", "Eye tracking natural", "Comfortable with camera & data"]
PEOPLE = [f"P{i:02d}" for i in range(1, 11)]  # P01 .. P10
LOG_ROWS = 500  # rows the formulas look at in the task log
L = "'Task log'!"  # prefix for cells on the Task log sheet
col = lambda i: xlsxwriter.utility.xl_col_to_name(i)  # column number -> letter (0 -> A)


def build(path):
    """Writes the whole workbook."""
    wb = xlsxwriter.Workbook(str(path))
    head = wb.add_format({"bold": True, "bg_color": "#ECE8FF", "border": 1, "text_wrap": True, "valign": "top"})  # header cells
    title = wb.add_format({"bold": True, "font_size": 16, "font_color": "#3B2BB5"})  # titles
    bold, wrap = wb.add_format({"bold": True}), wb.add_format({"text_wrap": True, "valign": "top"})
    pct, num1 = wb.add_format({"num_format": "0%", "border": 1}), wb.add_format({"num_format": "0.0", "border": 1})  # percent; one decimal
    cell, inp = wb.add_format({"border": 1}), wb.add_format({"border": 1, "bg_color": "#FFFBE6"})  # normal cell; yellow input cell

    s = wb.add_worksheet("How to use")  # sheet 1: instructions
    s.set_column("A:A", 110)
    s.write("A1", "NOVA user test: results sheet", title)
    for i, line in enumerate([
        "Yellow cells are typed in; every other number is calculated. Full guide: Experiment_Protocol.md, section 6.",
        "1. Task log: open 01_Application/04_data/experiments/results.csv in Excel, select all, copy, and paste into cell A1 of 'Task log' (replacing the header).",
        "   Delete the rows of the P00 dry run and of any session that was restarted (the 'session' column tells them apart).",
        "2. Participants: Part A of each questionnaire.",
        "3. Task ease: Part B (the 1-7 answer the facilitator wrote after each task).",
        "4. SUS: Part C1, the box each participant ticked (1-5). The SUS score is calculated (0-100; 68 is average).",
        "5. NOVA questions: Part C2 (1-5).",
        "6. Summary: per-task completion, time, errors and ease; overall SUS and the NOVA averages; two charts for the report.",
        "Only participant codes go in this sheet, never names.",
    ], start=2):
        s.write(i, 0, line, wrap)

    s = wb.add_worksheet("Task log")  # sheet 2: pasted results
    s.write_row(0, 0, FIELDS, head)
    s.set_column(0, len(FIELDS) - 1, 13)
    s.set_column("D:D", 24)
    s.freeze_panes(1, 0)  # keep the header visible

    s = wb.add_worksheet("Participants")  # sheet 3: who took part
    cols = ["Code", "Age", "Gender", "Shops online", "Tech skill (1-5)", "Gesture/VR/AR before", "Glasses", "Hand", "Notes"]
    s.write_row(0, 0, cols, head)
    s.set_column(0, 7, 15); s.set_column(8, 8, 40)
    lists = {1: ["18-24", "25-34", "35-44", "45+"], 2: ["Female", "Male", "Prefer not to say"], 3: ["Never", "Monthly", "Weekly", "Daily"],  # drop-down choices per column
             5: ["Yes", "No"], 6: ["Yes", "No"], 7: ["Right", "Left"]}
    for r, code in enumerate(PEOPLE, start=1):  # one row per participant
        s.write(r, 0, code, cell)
        for c in range(1, 9):
            s.write_blank(r, c, None, inp)
    for c, choices in lists.items():
        s.data_validation(1, c, 10, c, {"validate": "list", "source": choices})  # add the drop-down lists
    s.data_validation(1, 4, 10, 4, {"validate": "integer", "criteria": "between", "minimum": 1, "maximum": 5})

    def grid(name, items, lo, hi, extra=None):
        """A sheet with one row per participant and one input column per item (whole numbers lo..hi)."""
        s = wb.add_worksheet(name)
        s.write(0, 0, "Code", head)
        s.write_row(0, 1, items, head)
        s.set_row(0, 45); s.set_column(1, len(items), 12)
        for r, code in enumerate(PEOPLE, start=1):
            s.write(r, 0, code, cell)
            for c in range(1, len(items) + 1):
                s.write_blank(r, c, None, inp)
        s.data_validation(1, 1, 10, len(items), {"validate": "integer", "criteria": "between", "minimum": lo, "maximum": hi,
                                                  "error_message": f"Type a whole number from {lo} to {hi}."})
        if extra:
            extra(s)
        return s

    grid("Task ease", TASKS, 1, 7)  # sheet 4: ease of each task

    def sus_score(s):
        """Adds the SUS score formula to the SUS sheet."""
        s.write(0, 11, "SUS score (0-100)", head)
        s.set_column(11, 11, 14)
        for r in range(1, 11):
            b = [f"{col(c)}{r + 1}" for c in range(1, 11)]  # the 10 answer cells of this row
            odd = "+".join(f"({x}-1)" for x in b[0::2]); even = "+".join(f"(5-{x})" for x in b[1::2])  # SUS rule: odd items -1, even items 5-
            s.write_formula(r, 11, f'=IF(COUNT({b[0]}:{b[-1]})=10,({odd}+{even})*2.5,"")', num1)  # x 2.5 gives 0..100
    grid("SUS", [f"Q{i} {t}" for i, t in enumerate(SUS, 1)], 1, 5, sus_score)  # sheet 5: SUS
    grid("NOVA questions", [f"N{i} {t}" for i, t in enumerate(NOVA, 1)], 1, 5)  # sheet 6: NOVA statements

    s = wb.add_worksheet("Summary")  # sheet 7: calculated results
    s.write("A1", "Results per task", title)
    hdr = ["Task", "Attempts", "Completed", "Completion rate", "Mean time (s), completed", "SD time (s)", "Mean errors",
           "Mean gestures", "Failed", "Timed out", "Skipped", "Mean ease (1-7)"]
    s.write_row(2, 0, hdr, head)
    s.set_row(2, 32); s.set_column("A:A", 36); s.set_column(1, 11, 12)
    rng = lambda c: f"{L}${c}$2:${c}${LOG_ROWS}"  # a whole column of the task log
    D, E, F, G, H = rng("D"), rng("E"), rng("F"), rng("G"), rng("H")  # task, result, seconds, errors, gestures
    for i, task in enumerate(TASKS):  # one row per task
        r, t = 3 + i, f"$A{4 + i}"
        s.write(r, 0, task, cell)
        s.write_formula(r, 1, f"=COUNTIFS({D},{t})", cell)  # attempts
        s.write_formula(r, 2, f'=COUNTIFS({D},{t},{E},"success")', cell)  # completed
        s.write_formula(r, 3, f'=IF(B{r + 1}=0,"",C{r + 1}/B{r + 1})', pct)  # completion rate
        s.write_formula(r, 4, f'=IFERROR(AVERAGEIFS({F},{D},{t},{E},"success"),"")', num1)  # mean time of completed tasks
        s.write_array_formula(r, 5, r, 5, f'{{=IF(C{r + 1}<2,"",STDEV(IF(({D}={t})*({E}="success"),{F})))}}', num1)  # standard deviation of that time
        s.write_formula(r, 6, f'=IFERROR(AVERAGEIFS({G},{D},{t}),"")', num1)  # mean errors
        s.write_formula(r, 7, f'=IFERROR(AVERAGEIFS({H},{D},{t}),"")', num1)  # mean gestures
        for c, result in ((8, "failed"), (9, "timeout"), (10, "skipped")):  # count each other result
            s.write_formula(r, c, f'=COUNTIFS({D},{t},{E},"{result}")', cell)
        ease = f"'Task ease'!{col(1 + i)}2:{col(1 + i)}11"
        s.write_formula(r, 11, f'=IF(COUNT({ease})=0,"",AVERAGE({ease}))', num1)  # mean ease
    last = 3 + len(TASKS)  # first row after the task table

    s.write(last + 1, 0, "Overall", title)
    rows = [  # (label, formula, format) of the overall results
        ("Participants in the task log", f'=ROUND(SUMPRODUCT(({rng("A")}<>"")/COUNTIF({rng("A")},{rng("A")}&"")),0)', cell),
        ("Tasks completed (all tasks)", f'=IF(COUNTA({D})=0,"",COUNTIFS({E},"success")/COUNTA({D}))', pct),
        ("Mean errors per task", f'=IF(COUNT({G})=0,"",AVERAGE({G}))', num1),
        ("Participants with a SUS score", "=COUNT(SUS!L2:L11)", cell),
        ("Mean SUS score (0-100)", '=IF(COUNT(SUS!L2:L11)=0,"",AVERAGE(SUS!L2:L11))', num1),
        ("SD of SUS", '=IF(COUNT(SUS!L2:L11)<2,"",STDEV(SUS!L2:L11))', num1),
        ("SUS grade", f'=IF(B{last + 7}="","",IF(B{last + 7}>=80.3,"Excellent (A)",IF(B{last + 7}>=68,"Good, above average",IF(B{last + 7}>=51,"OK, below average","Poor"))))', cell),
    ]
    for k, (label, formula, fmt) in enumerate(rows):
        s.write(last + 2 + k, 0, label, bold)
        s.write_formula(last + 2 + k, 1, formula, fmt)

    top = last + 2 + len(rows) + 1  # first row of the NOVA statements table
    s.write(top, 0, "NOVA statements (1-5)", title)
    s.write_row(top + 1, 0, ["Statement", "Mean", "Answers"], head)
    for i, text in enumerate(NOVA):
        c = col(1 + i)
        s.write(top + 2 + i, 0, f"N{i + 1} {text}", cell)
        s.write_formula(top + 2 + i, 1, f"=IF(COUNT('NOVA questions'!{c}2:{c}11)=0,\"\",AVERAGE('NOVA questions'!{c}2:{c}11))", num1)  # mean answer
        s.write_formula(top + 2 + i, 2, f"=COUNT('NOVA questions'!{c}2:{c}11)", cell)  # number of answers

    for k, (name, c, fmt_axis) in enumerate((("Mean time per task (s), completed tasks", "E", "0"), ("Completion rate per task", "D", "0%"))):  # two charts
        chart = wb.add_chart({"type": "column"})
        chart.add_series({"name": name, "categories": f"=Summary!$A$4:$A${last}", "values": f"=Summary!${c}$4:${c}${last}",
                          "fill": {"color": "#6B4CF0"}, "data_labels": {"value": True, "num_format": "0.0" if c == "E" else "0%"}})
        chart.set_title({"name": name}); chart.set_legend({"none": True})
        chart.set_y_axis({"num_format": fmt_axis, "min": 0, **({"max": 1} if c == "D" else {})})
        chart.set_size({"width": 720, "height": 300})
        s.insert_chart(f"N{3 + k * 16}", chart)  # place it to the right of the tables
    wb.close()


if __name__ == "__main__":  # only when this file is run directly
    build(OUT)
    print(f"wrote {OUT}")

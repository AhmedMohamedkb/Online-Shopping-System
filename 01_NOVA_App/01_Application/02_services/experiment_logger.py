"""Experiment logger: saves the results of the user tests.

The page runs the test (experiment mode, keys X / N / F / K, see 03_Documentation/07_Experiments) and sends one
`exp_task` message per task with its result, time and gesture counts. This service appends each one to
04_data/experiments/results.csv (open it in Excel and paste it into the results sheet) and to <participant>.jsonl,
then answers `exp_saved` so the person running the test sees that the row is saved.

The comparison test (key C, compare.js: hand and control object) sends `cmp_task` and `cmp_rating`, saved in
comparison.csv and ratings.csv; 03_tools/anova_results.py calculates the results from them.

Only participant codes (P01, P02, ...) are stored, never names. The folder is kept out of git.

Usage: python experiment_logger.py          run the service
       python experiment_logger.py --test   self-test
"""
import csv  # writes the CSV result tables
import json  # writes the full messages, one per line
import re  # checks the participant code
import sys  # reads the command line
import threading  # a lock so two saves do not mix
import time  # timestamps and waiting

from bus import BusClient  # connection to the hub
from paths import DATA  # the data folder

FOLDER = DATA / "experiments"  # where the result files are saved
FIELDS = ["participant", "session", "task_no", "task", "result", "seconds", "errors", "gestures", "pinches",  # columns of results.csv
          # more columns of the same table
          "pinch_nothing", "fists", "swipes", "circles", "unrecognized", "signin", "gaze_error", "ended_at"]
RESULTS = ("success", "failed", "skipped", "timeout")  # allowed task results
TECHNIQUES = ("hand", "object")  # the two techniques of the comparison test
TABLES = {  # message type -> (file name, columns)
    "exp_task": ("results.csv", FIELDS),  # the main user test
    # the tasks of the comparison test
    "cmp_task": ("comparison.csv", ["participant", "session", "technique", "block", "task_no", "task", "result", "seconds",
                                    "wrong", "actions", "unrecognized", "ended_at"]),  # more columns of the same table
    # the ratings after each technique
    "cmp_rating": ("ratings.csv", ["participant", "session", "technique", "satisfaction", "engagement", "usability", "ended_at"]),
}
CODE = re.compile(r"^P\d{2,3}$")  # only codes like P01 or P123 are accepted, so a name can never end up in the files


def clean(msg):  # checks a message and makes a table row from it
    """The CSV row for a message that has a table, or None if it is not a valid one."""
    kind = msg.get("type", "exp_task")  # message type (exp_task if missing)
    row = {k: msg.get(k, "") for k in TABLES[kind][1]}  # take only the table's columns
    if not CODE.match(str(row["participant"])) or ("result" in row and row["result"] not in RESULTS):  # bad code or bad result
        return None  # refuse it
    if kind != "exp_task" and row["technique"] not in TECHNIQUES:  # unknown technique
        return None  # refuse it
    if kind == "cmp_rating" and not all(row[k] in range(1, 8) for k in ("satisfaction", "engagement", "usability")):  # ratings must be 1 to 7
        return None  # refuse it
    for k, v in row.items():  # look at every value
        if isinstance(v, str) and v[:1] in ("=", "+", "-", "@"):  # text that Excel would run as a formula
            row[k] = "'" + v  # a leading ' makes Excel show it as plain text
    return row  # give back the clean row


class ExperimentLogger:  # the service itself
    """Saves each result message and answers whether it was saved."""

    def __init__(self, folder=FOLDER, bus=None):  # receives the folder and the connection
        self.folder = folder  # where to save
        self.bus = bus or BusClient("experiment", on_message=self.on_message)  # connection to the hub
        self._lock = threading.Lock()  # one save at a time
        self._saved = set()  # ids of messages already saved: a message sent again is only answered, not saved twice

    def on_message(self, msg):  # called for every message from the hub
        """Called for every hub message; saves the experiment ones."""
        kind = msg.get("type")  # what the message is about
        if kind not in ("exp_start", "exp_end", "cmp_start", "cmp_end", *TABLES):  # not an experiment message
            return  # do nothing
        answer = {"type": "exp_saved", "id": msg.get("id")}  # the reply to the page
        if not CODE.match(str(msg.get("participant", ""))):  # refuse anything that is not a participant code
            # tell the page what is wrong
            return self.bus.send({**answer, "ok": False, "error": "participant code must be like P01"})
        row = clean(msg) if kind in TABLES else None  # the table row, if this type has a table
        if kind in TABLES and row is None:  # invalid values
            return self.bus.send({**answer, "ok": False, "error": "not a valid task result"})  # tell the page what is wrong
        if msg.get("id") and msg["id"] in self._saved:  # already saved: just say OK again
            return self.bus.send({**answer, "ok": True})  # answer without saving it twice
        try:
            with self._lock:  # one save at a time
                self.folder.mkdir(parents=True, exist_ok=True)  # create the folder if needed
                with open(self.folder / f"{msg['participant']}.jsonl", "a", encoding="utf-8") as f:  # the participant's full log
                    f.write(json.dumps({**msg, "saved_at": time.strftime("%Y-%m-%d %H:%M:%S")}) + "\n")  # the whole message + save time
                if row:  # also add a row to the CSV table
                    name, fields = TABLES[kind]  # the file and the columns of this type
                    path = self.folder / name  # the full path of the file
                    new = not path.exists()  # a new file needs a header line
                    with open(path, "a", newline="", encoding="utf-8-sig") as f:  # utf-8-sig so Excel reads it correctly
                        writer = csv.DictWriter(f, fields)  # writes rows with these columns
                        if new:  # the file is new
                            writer.writeheader()  # column names
                        writer.writerow(row)  # the result row
        except OSError as exc:  # the file could not be written
            print(f"[experiment] could not save: {exc}")  # show the error in the log
            return self.bus.send({**answer, "ok": False, "error": str(exc)[:200]})  # tell the page that it failed
        if msg.get("id"):  # the message has an id
            self._saved.add(msg["id"])  # remember it was saved
        # show in the log what was saved
        print(f"[experiment] {msg['participant']} {kind} {msg.get('task', '')} {msg.get('result', '')}".rstrip())
        self.bus.send({**answer, "ok": True})  # tell the page it is saved

    def run(self):  # repeats until NOVA stops
        """Connects to the hub and waits; the work happens in on_message."""
        self.bus.start()  # connect to the hub
        while True:  # repeat forever
            time.sleep(3600)  # sleep for an hour


def _self_test():  # tests the saving
    """Checks saving and refusing in a temporary folder."""
    import tempfile  # temporary folder for the test
    from pathlib import Path  # handles folder paths
    sent = []  # replies the fake hub received
    with tempfile.TemporaryDirectory() as tmp:  # this folder is deleted after the test
        log = ExperimentLogger(Path(tmp), bus=type("Bus", (), {"send": lambda self, m: sent.append(m)})())  # logger with a fake hub
        # a test task with every value
        task = {"type": "exp_task", "participant": "P01", "session": "s1", "task_no": 1, "task": "T1 Sign in",
                "result": "success", "seconds": 12.4, "errors": 1, "gestures": 5, "signin": "=HYPERLINK(1)"}  # a sample result
        log.on_message({"type": "exp_start", "participant": "P01", "session": "s1"})  # the test starts
        log.on_message(task)  # the first task
        # the second task has an id
        log.on_message({**task, "task_no": 2, "task": "T2 Open the headphones", "result": "timeout", "id": "P01-s1-2"})
        log.on_message({**task, "task_no": 2, "task": "T2 Open the headphones", "result": "timeout", "id": "P01-s1-2"})  # sent again
        log.on_message({**task, "participant": "Adham"})        # a name: refused
        log.on_message({**task, "result": "great"})             # not a result: refused
        log.on_message({"type": "frame"})                       # not for this service: ignored
        rows = list(csv.DictReader(open(Path(tmp) / "results.csv", encoding="utf-8-sig")))  # read the table back
        # both tasks are in the table
        assert [r["task"] for r in rows] == ["T1 Sign in", "T2 Open the headphones"] and rows[1]["result"] == "timeout"
        assert rows[0]["signin"] == "'=HYPERLINK(1)" and rows[0]["seconds"] == "12.4"  # the formula was made harmless
        assert len((Path(tmp) / "P01.jsonl").read_text(encoding="utf-8").splitlines()) == 3  # the repeat is not saved twice
        assert not (Path(tmp) / "Adham.jsonl").exists()  # no file with a name
        done = len(sent)  # how many answers there were
        # a task of the comparison test
        cmp = {"type": "cmp_task", "participant": "P01", "session": "s1", "technique": "object", "task": "C1", "result": "success", "seconds": 3.2, "wrong": 0}
        log.on_message(cmp)  # save it
        log.on_message({**cmp, "technique": "voice"})  # not one of the three: refused
        log.on_message({"type": "cmp_rating", "participant": "P01", "session": "s1", "technique": "hand", "satisfaction": 5, "engagement": 6, "usability": 9})  # 9 of 7  # 9 of 7: refused
        # all three ratings are there
        log.on_message({"type": "cmp_rating", "participant": "P01", "session": "s1", "technique": "hand", "satisfaction": 5, "engagement": 6, "usability": 7})
        assert [m["ok"] for m in sent[done:]] == [True, False, False, True]  # only the right ones were saved
        # one task is in the table
        assert len(list(csv.DictReader(open(Path(tmp) / "comparison.csv", encoding="utf-8-sig")))) == 1
        del sent[done:]  # keep only the answers of the first part
        # the names were refused and the rest was saved
        assert [m["ok"] for m in sent] == [True, True, True, True, False, False] and sent[3]["id"] == "P01-s1-2"
    print("experiment self-test passed")  # all checks passed


if __name__ == "__main__":  # only when this file is run directly
    if "--test" in sys.argv:  # started with --test
        _self_test()  # only run the test
    else:
        try:
            ExperimentLogger().run()  # run the service
        except KeyboardInterrupt:  # Ctrl+C: stop quietly
            pass  # nothing more to do

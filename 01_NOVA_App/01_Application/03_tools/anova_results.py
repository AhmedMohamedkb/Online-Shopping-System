"""ANOVA for the comparison test: hand and control object (Phase IV: results of the experiments with ANOVA).

Every participant used both techniques, so this is a one-way REPEATED MEASURES ANOVA (within subjects) with partial eta
squared. With two techniques it gives the same p as a paired t-test.

    6_ANOVA_RESULTS.bat      reads 04_data/experiments/comparison.csv and ratings.csv (made by the comparison test, key C)
                           writes 04_data/experiments/ANOVA_Results.html (opens in the browser; Word opens it too)

It only uses participants who finished both techniques, and it never fills in missing numbers.
Self-test: python anova_results.py --test
"""
import base64  # puts the chart pictures inside the HTML file
import csv  # reads the result tables
import html  # makes text safe to put in HTML
import io  # keeps a chart picture in memory
import math  # square roots, logarithms
import sys  # command line and import path
import webbrowser  # opens the report
from itertools import combinations  # every pair of techniques
from pathlib import Path  # folder paths

import numpy as np  # math on arrays

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "02_services"))  # use NOVA's paths from 02_services
from paths import DATA  # noqa: E402  # the data folder

FOLDER = DATA / "experiments"  # where the results are
TECHNIQUES = ("hand", "object")  # the two techniques, in table order
NAMES = {"hand": "Hand gestures", "object": "Control object"}  # names shown in the report
COLORS = {"hand": "#4c2ee0", "object": "#1f9d55"}  # the colors of the bars
TASKS = 3  # tasks per technique
WANTED = 5  # participants the brief asks for
MEASURES = {  # key: (title, unit, which is better, what it is)
    # how long a task took
    "seconds": ("Time per task", "seconds", "lower", "mean of the three tasks; a failed or timed-out task counts as 90 s"),
    # how many mistakes
    "wrong": ("Wrong actions", "per participant", "lower", "times a page was opened that the task did not need"),
    # the first question
    "satisfaction": ("User satisfaction", "1 to 7", "higher", "“I was satisfied with using the store this way.”"),
    "engagement": ("Engagement", "1 to 7", "higher", "“Using the store this way was engaging.”"),  # the second question
    "usability": ("Ease of use", "1 to 7", "higher", "“The store was easy to use this way.”"),  # the third question
}


# ---------- statistics (no extra library needed) ----------
def betainc(a, b, x):
    """Regularized incomplete beta function, by its continued fraction (Lentz). Used to get p values."""
    if x <= 0 or x >= 1:  # the ends
        return float(x >= 1)  # 0 or 1
    if x > (a + 1) / (a + b + 2):  # the fraction converges faster from the other side
        return 1 - betainc(b, a, 1 - x)  # so calculate it from there
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x)) / a  # the factor in front
    tiny, c, d, f = 1e-300, 1.0, 0.0, 1.0  # Lentz's method starting values
    for i in range(400):  # add terms until it stops changing
        m = i // 2  # the number of the pair
        if i == 0:  # the first term
            num = 1.0  # starts with 1
        elif i % 2 == 0:  # even term
            num = m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m))  # its value
        else:  # odd term
            num = -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1))  # its value
        d = 1 / (1 + num * d or tiny)  # the lower part of the fraction
        c = 1 + num / c or tiny  # the upper part of the fraction
        f *= c * d  # put them together
        if abs(1 - c * d) < 1e-14:  # converged
            break  # stop here
    return front * (f - 1)  # give back the result


def p_of_f(f, df1, df2):  # how likely such an F is by chance
    """p value of an F statistic."""
    return 1.0 if f <= 0 else betainc(df2 / 2, df1 / 2, df2 / (df2 + df1 * f))  # use the function above


def p_of_t(t, df):  # how likely such a t is by chance
    """Two-sided p value of a t statistic."""
    return betainc(df / 2, 0.5, df / (df + t * t))  # use the function above


def anova(data):  # compares the techniques
    """data: participants x techniques. One-way repeated measures ANOVA, or None if it cannot be calculated."""
    data = np.asarray(data, float)  # make it a table of numbers
    n, k = data.shape  # participants, techniques
    grand = data.mean()  # mean of everything
    ss_tech = n * ((data.mean(0) - grand) ** 2).sum()  # variation between techniques
    ss_person = k * ((data.mean(1) - grand) ** 2).sum()  # variation between people (removed, because each person did all three)
    ss_error = ((data - grand) ** 2).sum() - ss_tech - ss_person  # what is left: the error
    df1, df2 = k - 1, (k - 1) * (n - 1)  # degrees of freedom
    if n < 2 or ss_error < 1e-9:  # one person is not enough
        return None  # everybody answered alike: there is nothing to divide by
    f = (ss_tech / df1) / (ss_error / df2)  # the F statistic
    cov = np.cov(data, rowvar=False)  # covariance between techniques
    centred = cov - cov.mean(0) - cov.mean(1)[:, None] + cov.mean()  # double-centred
    eps = min(1.0, max(1 / df1, np.trace(centred) ** 2 / (df1 * (centred ** 2).sum())))  # Greenhouse-Geisser epsilon
    # the sums of squares and the degrees of freedom
    return {"ss_tech": ss_tech, "ss_person": ss_person, "ss_error": ss_error, "df1": df1, "df2": df2, "ms_tech": ss_tech / df1,
            "ms_error": ss_error / df2, "F": f, "p": p_of_f(f, df1, df2), "eps": eps, "p_gg": p_of_f(f, df1 * eps, df2 * eps),  # p with the correction
            "eta": ss_tech / (ss_tech + ss_error)}  # partial eta squared (effect size)


def pairs(data):  # compares two techniques at a time
    """Paired t-tests between the techniques, Holm-corrected: [(i, j, mean difference, t, p), ...]. t is None if undefined."""
    data = np.asarray(data, float)  # make it a table of numbers
    n, rows = len(data), []  # the number of people, and the results
    for i, j in combinations(range(data.shape[1]), 2):  # every pair of techniques
        d = data[:, i] - data[:, j]  # each person's difference
        sd = d.std(ddof=1)  # how much the differences vary
        t = None if sd < 1e-12 else d.mean() / (sd / math.sqrt(n))  # paired t
        rows.append([i, j, d.mean(), t, 1.0 if t is None else p_of_t(t, n - 1)])  # save the comparison
    worst = 0.0  # the biggest p so far
    for rank, row in enumerate(sorted(rows, key=lambda r: r[4])):  # Holm: smallest p first
        worst = max(worst, min(1.0, row[4] * (len(rows) - rank)))  # multiply by the number left, never decreasing
        row[4] = worst  # the corrected p
    return rows  # give back the comparisons


# ---------- data ----------
def read(folder):  # reads the results of the test
    """({participant: {measure: [hand, object]}}, [messages about what was left out])"""
    def rows(name):  # opens one table
        """The rows of one CSV file ([] if it does not exist)."""
        path = folder / name  # the full path of the file
        return list(csv.DictReader(open(path, encoding="utf-8-sig"))) if path.exists() else []  # all its rows
    tasks, ratings = {}, {}  # empty tables
    for r in rows("comparison.csv"):  # a row sent twice is the same row; the last one counts
        # save the task under its person
        tasks.setdefault((r["participant"], r["session"]), {})[r["technique"], r["task"]] = r
    for r in rows("ratings.csv"):  # every rating
        ratings.setdefault((r["participant"], r["session"]), {})[r["technique"]] = r  # save it under its person
    people, notes = {}, []  # complete people, and the messages
    for who, session in sorted(tasks):  # one person after the other
        done, answers = tasks[who, session], ratings.get((who, session), {})  # what this person has done
        if len(done) < TASKS * len(TECHNIQUES) or len(answers) < len(TECHNIQUES):  # not finished: leave out
            # write down what is missing
            notes.append(f"{who} ({session}): not complete ({len(done)} of {TASKS * len(TECHNIQUES)} tasks, {len(answers)} of {len(TECHNIQUES)} ratings), left out")
            continue  # go to the next person
        if who in people:  # this person is already in the results
            notes.append(f"{who} did the test more than once: the last complete session counts")  # write it down
        of = lambda key, tech: [float(r[key]) for (t, _), r in done.items() if t == tech]  # one value per task of a technique
        # the average time and all wrong actions
        people[who] = {"seconds": [np.mean(of("seconds", t)) for t in TECHNIQUES], "wrong": [sum(of("wrong", t)) for t in TECHNIQUES],
                       # the three ratings
                       **{q: [float(answers[t][q]) for t in TECHNIQUES] for q in ("satisfaction", "engagement", "usability")}}
    return people, notes  # give back both


# ---------- report ----------
def p_text(p):  # writes p for a sentence
    """A p value written the APA way."""
    return "p < .001" if p < .001 else f"p = {p:.3f}".replace("0.", ".")  # three decimals without the first zero


def small(p):  # writes p for a table
    """A p value for the tables."""
    return "&lt; 0.0001" if p < .0001 else f"{p:.4f}"  # four decimals


def in_words(key, data, result, tests):  # writes the result as a sentence
    """The result of one measure as a sentence."""
    title, unit, better, _ = MEASURES[key]  # the title and the unit
    means = np.asarray(data).mean(0)  # the mean of each technique
    if result is None:  # there is no result
        # say why
        return "The ANOVA cannot be calculated: the differences between the techniques were exactly the same for everybody."
    best = int(means.argmin() if better == "lower" else means.argmax())  # the best technique
    # the numbers in the usual form
    stat = f"F({result['df1']}, {result['df2']}) = {result['F']:.2f}, {p_text(result['p'])}, partial η² = {result['eta']:.2f}"
    if result["p"] >= .05:  # not significant
        # say it carefully
        text = f"There was no significant difference between the techniques in {title.lower()}, {stat}. With this few participants, that does not prove they are equal."
    else:  # significant
        # say which one was better
        text = f"The technique had a significant effect on {title.lower()}, {stat}. {NAMES[TECHNIQUES[best]]} had the best mean ({means[best]:.2f})."
    return text  # give back the sentence


def chart(key, data):  # draws one chart
    """A bar chart (mean, standard error, one dot per participant) as base64 PNG text."""
    import matplotlib  # the drawing library
    matplotlib.use("Agg")  # draw without a window
    import matplotlib.pyplot as plt  # its simple functions
    data = np.asarray(data, float)  # make it a table of numbers
    fig, ax = plt.subplots(figsize=(5.4, 3.4), dpi=150)  # an empty picture
    for i, t in enumerate(TECHNIQUES):  # one bar for each technique
        ax.bar(i, data[:, i].mean(), width=.6, color=COLORS[t], alpha=.85,  # the mean bar
               yerr=data[:, i].std(ddof=1) / math.sqrt(len(data)), capsize=5, ecolor="#333333")  # standard error
        ax.plot(np.full(len(data), i) + np.linspace(-.12, .12, len(data)), data[:, i], "o", ms=4, color="#222222", alpha=.55)  # each participant
    ax.set_xticks(range(len(TECHNIQUES)), [NAMES[t] for t in TECHNIQUES])  # one label under each bar
    ax.set_ylabel(f"{MEASURES[key][0]} ({MEASURES[key][1]})")  # the name of the measure on the left
    ax.set_ylim(0, 7.4 if MEASURES[key][1] == "1 to 7" else None)  # ratings go up to 7
    ax.spines[["top", "right"]].set_visible(False)  # cleaner look
    fig.tight_layout()  # use the space well
    out = io.BytesIO()  # a file in memory
    fig.savefig(out, format="png")  # save the picture in it
    plt.close(fig)  # free the memory
    return base64.b64encode(out.getvalue()).decode()  # the picture as text


def report(people, notes):  # writes the page with all results
    """The whole HTML report."""
    who, n = sorted(people), len(people)  # the people and how many they are
    # the title
    out = [f"<h1>NOVA: results of the comparison test</h1><p>Two interaction techniques: hand gestures and the control object. "
           # how many people took part
           f"<b>{n} participants</b>, each using both (the order changes from person to person). One-way repeated measures ANOVA, significance level .05. "
           "Error bars show the standard error; dots are participants.</p>"]  # how to read the charts
    if n < WANTED:  # warn while there are too few people
        # say how many are missing
        out.append(f"<p class=warn><b>Not enough yet:</b> {n} of {WANTED} participants. These numbers will still change; do not report them.</p>")
    for key, (title, unit, better, what) in MEASURES.items():  # one section per measure
        data = [people[p][key] for p in who]  # the numbers of this measure
        result, tests = anova(data), pairs(data)  # calculate everything
        a = np.asarray(data, float)  # make it a table of numbers
        # the heading and the sentence
        out.append(f"<h2>{title}</h2><p>{unit}, {better} is better: {what}</p><p class=words>{html.escape(in_words(key, data, result, tests))}</p>"
                   f"<img width=540 src='data:image/png;base64,{chart(key, data)}'>")  # the chart
        out.append("<table><tr><th>Participant</th>" + "".join(f"<th>{NAMES[t]}</th>" for t in TECHNIQUES) + "</tr>"  # the data table
                   # one row for each person
                   + "".join(f"<tr><td>{html.escape(p)}</td>" + "".join(f"<td>{v:.2f}</td>" for v in row) + "</tr>" for p, row in zip(who, a))
                   # the mean
                   + "<tr class=sum><td>Mean</td>" + "".join(f"<td>{v:.2f}</td>" for v in a.mean(0)) + "</tr><tr class=sum><td>Standard deviation</td>"
                   + "".join(f"<td>{v:.2f}</td>" for v in a.std(0, ddof=1)) + "</tr></table>")  # the standard deviation
        if result:  # the ANOVA table
            r = result  # a shorter name
            out.append(f"<table><tr><th>Source</th><th>SS</th><th>df</th><th>MS</th><th>F</th><th>p</th><th>partial η²</th></tr>"  # header row
                       # the row of the technique
                       f"<tr><td>Technique</td><td>{r['ss_tech']:.3f}</td><td>{r['df1']}</td><td>{r['ms_tech']:.3f}</td><td>{r['F']:.3f}</td><td>{small(r['p'])}</td><td>{r['eta']:.3f}</td></tr>"
                       # the row of the people
                       f"<tr><td>Participants</td><td>{r['ss_person']:.3f}</td><td>{n - 1}</td><td>{r['ss_person'] / (n - 1):.3f}</td><td></td><td></td><td></td></tr>"
                       # the row of the error
                       f"<tr><td>Error</td><td>{r['ss_error']:.3f}</td><td>{r['df2']}</td><td>{r['ms_error']:.3f}</td><td></td><td></td><td></td></tr></table>")
            out.append("<table><tr><th>Paired t-test</th><th>Mean difference</th><th>t</th><th>p</th></tr>" + "".join(  # the paired t-test table (same p as the ANOVA with two techniques)
                # one row for each comparison
                f"<tr><td>{NAMES[TECHNIQUES[i]]} − {NAMES[TECHNIQUES[j]]}</td><td>{d:.2f}</td><td>{'–' if t is None else f'{t:.2f}'}</td><td>{'–' if t is None else small(p)}</td></tr>"
                for i, j, d, t, p in tests) + "</table>")  # go through the comparisons
    if notes:  # who was left out
        out.append("<h2>Left out</h2><ul>" + "".join(f"<li>{html.escape(x)}</li>" for x in notes) + "</ul>")  # list them
    # what the reader should know
    out.append("<h2>To keep in mind</h2><p>With 5 participants only large differences become significant. Ratings from 1 to 7 are treated as "
               "numbers, as is usual in HCI studies.</p>")  # the rest of that text
    style = ("body{font:15px/1.5 Calibri,Arial,sans-serif;max-width:820px;margin:32px auto;padding:0 16px;color:#1c1a2b}h2{margin-top:38px}"  # page style
             # how the tables look
             "table{border-collapse:collapse;margin:12px 0}td,th{border:1px solid #ccc;padding:5px 10px;text-align:left}th{background:#f0eefb}"
             # how the boxes look
             ".sum td{font-weight:bold}.warn{background:#fff0d6;padding:10px 14px}.words{background:#f4f3f9;padding:10px 14px}img{max-width:100%}")
    # put the page together
    return f"<!doctype html><html lang=en><head><meta charset=utf-8><title>NOVA ANOVA results</title><style>{style}</style></head><body>{''.join(out)}</body></html>"


def main(folder=FOLDER, show=True):  # the program itself
    """Reads the results, writes the report and opens it."""
    sys.stdout.reconfigure(errors="replace")  # the Windows console has no "η²"
    people, notes = read(folder)  # read the two tables
    for note in notes:  # go through the messages
        print("-", note)  # show each one
    if len(people) < 2:  # the ANOVA needs at least 2 people
        # say how many there are
        print(f"Complete participants: {len(people)}. The ANOVA needs at least 2, and your brief asks for {WANTED}.\n"
              "Run the comparison test first: start NOVA, press C.")  # say what to do
        return None  # stop here
    path = folder / "ANOVA_Results.html"  # the file of the report
    path.write_text(report(people, notes), encoding="utf-8")  # write it
    print(f"{len(people)} complete participants. Saved {path}")  # say where it is
    for key in MEASURES:  # also print each result
        data = [people[p][key] for p in sorted(people)]  # the numbers of this measure
        print(f"* {MEASURES[key][0]}: {in_words(key, data, anova(data), pairs(data))}")  # show the sentence
    if show:  # the report should be opened
        webbrowser.open(path.as_uri())  # open in the browser
    return path  # give back the path


def _self_test():  # tests the calculations
    """Checks the statistics against values from statistics tables and a textbook example."""
    close = lambda a, b, tol: abs(a - b) <= tol  # are two numbers almost the same
    # Critical values printed in every F and t table
    for f, d1, d2, p in ((4.459, 2, 8, .05), (8.649, 2, 8, .01), (4.103, 2, 10, .05), (5.318, 1, 8, .05)):
        assert close(p_of_f(f, d1, d2), p, 2e-4), (f, p_of_f(f, d1, d2))  # our p must be the same
    for t, d, p in ((2.776, 4, .05), (4.604, 4, .01), (2.571, 5, .05)):  # values of a t table
        assert close(p_of_t(t, d), p, 2e-4), (t, p_of_t(t, d))  # our p must be the same
    # A textbook repeated measures example: 6 people, 3 times; F(2, 10) = 12.53, p = .002
    r = anova([[45, 50, 55], [42, 42, 45], [36, 41, 43], [39, 35, 40], [51, 55, 59], [44, 49, 56]])
    # the same results as in the book
    assert close(r["ss_tech"], 143.44, .01) and close(r["ss_error"], 57.22, .01) and close(r["F"], 12.53, .01) and close(r["p"], .002, 5e-4), r
    # Two techniques: the ANOVA must agree with the paired t-test (F = t squared, the same p)
    two = [[3, 5], [4, 4.5], [2, 6], [5, 5.5], [3, 7]]
    a, (_, _, _, t, p) = anova(two), pairs(two)[0]  # calculate both
    assert close(a["F"], t * t, 1e-9) and close(a["p"], p, 1e-9) and close(a["eps"], 1, 1e-9)  # both must agree
    assert anova([[1, 2, 3], [2, 3, 4]]) is None  # the same steps for everybody
    print("anova self-test passed")  # all checks passed


if __name__ == "__main__":  # only when this file is run directly
    _self_test() if "--test" in sys.argv else main()  # the test or the program

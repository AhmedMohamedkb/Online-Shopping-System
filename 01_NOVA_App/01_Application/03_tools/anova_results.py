"""ANOVA for the comparison test: hand, control object and mouse (Phase IV: results of the experiments with ANOVA).

Every participant used all three techniques, so this is a one-way REPEATED MEASURES ANOVA (within subjects), with the
Greenhouse-Geisser correction, partial eta squared, and Holm-corrected paired t-tests to see which techniques differ.

    6_ANOVA_RESULTS.bat      reads 04_data/experiments/comparison.csv and ratings.csv (made by the comparison test, key C)
                           writes 04_data/experiments/ANOVA_Results.html (opens in the browser; Word opens it too)

It only uses participants who finished all three techniques, and it never fills in missing numbers.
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
from paths import DATA  # the data folder

FOLDER = DATA / "experiments"  # where the results are
TECHNIQUES = ("hand", "object", "mouse")  # the three techniques, in table order
NAMES = {"hand": "Hand gestures", "object": "Control object", "mouse": "Mouse"}  # names shown in the report
COLORS = {"hand": "#4c2ee0", "object": "#1f9d55", "mouse": "#8a8fa3"}  # bar colors
TASKS = 3  # tasks per technique
WANTED = 5  # participants the brief asks for
MEASURES = {  # key: (title, unit, which is better, what it is)
    "seconds": ("Time per task", "seconds", "lower", "mean of the three tasks; a failed or timed-out task counts as 90 s"),
    "wrong": ("Wrong actions", "per participant", "lower", "times a page was opened that the task did not need"),
    "satisfaction": ("User satisfaction", "1 to 7", "higher", "“I was satisfied with using the store this way.”"),
    "engagement": ("Engagement", "1 to 7", "higher", "“Using the store this way was engaging.”"),
    "usability": ("Ease of use", "1 to 7", "higher", "“The store was easy to use this way.”"),
}


# ---------- statistics (no extra library needed) ----------
def betainc(a, b, x):
    """Regularized incomplete beta function, by its continued fraction (Lentz). Used to get p values."""
    if x <= 0 or x >= 1:  # the ends
        return float(x >= 1)
    if x > (a + 1) / (a + b + 2):  # the fraction converges faster from the other side
        return 1 - betainc(b, a, 1 - x)
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x)) / a  # the factor in front
    tiny, c, d, f = 1e-300, 1.0, 0.0, 1.0  # Lentz's method starting values
    for i in range(400):  # add terms until it stops changing
        m = i // 2
        if i == 0:
            num = 1.0
        elif i % 2 == 0:  # even term
            num = m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m))
        else:  # odd term
            num = -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1))
        d = 1 / (1 + num * d or tiny)
        c = 1 + num / c or tiny
        f *= c * d
        if abs(1 - c * d) < 1e-14:  # converged
            break
    return front * (f - 1)


def p_of_f(f, df1, df2):
    """p value of an F statistic."""
    return 1.0 if f <= 0 else betainc(df2 / 2, df1 / 2, df2 / (df2 + df1 * f))


def p_of_t(t, df):
    """Two-sided p value of a t statistic."""
    return betainc(df / 2, 0.5, df / (df + t * t))


def anova(data):
    """data: participants x techniques. One-way repeated measures ANOVA, or None if it cannot be calculated."""
    data = np.asarray(data, float)
    n, k = data.shape  # participants, techniques
    grand = data.mean()  # mean of everything
    ss_tech = n * ((data.mean(0) - grand) ** 2).sum()  # variation between techniques
    ss_person = k * ((data.mean(1) - grand) ** 2).sum()  # variation between people (removed, because each person did all three)
    ss_error = ((data - grand) ** 2).sum() - ss_tech - ss_person  # what is left: the error
    df1, df2 = k - 1, (k - 1) * (n - 1)  # degrees of freedom
    if n < 2 or ss_error < 1e-9:
        return None  # everybody answered alike: there is nothing to divide by
    f = (ss_tech / df1) / (ss_error / df2)  # the F statistic
    cov = np.cov(data, rowvar=False)  # covariance between techniques
    centred = cov - cov.mean(0) - cov.mean(1)[:, None] + cov.mean()  # double-centred
    eps = min(1.0, max(1 / df1, np.trace(centred) ** 2 / (df1 * (centred ** 2).sum())))  # Greenhouse-Geisser epsilon
    return {"ss_tech": ss_tech, "ss_person": ss_person, "ss_error": ss_error, "df1": df1, "df2": df2, "ms_tech": ss_tech / df1,
            "ms_error": ss_error / df2, "F": f, "p": p_of_f(f, df1, df2), "eps": eps, "p_gg": p_of_f(f, df1 * eps, df2 * eps),  # p with the correction
            "eta": ss_tech / (ss_tech + ss_error)}  # partial eta squared (effect size)


def pairs(data):
    """Paired t-tests between the techniques, Holm-corrected: [(i, j, mean difference, t, p), ...]. t is None if undefined."""
    data = np.asarray(data, float)
    n, rows = len(data), []
    for i, j in combinations(range(data.shape[1]), 2):  # every pair of techniques
        d = data[:, i] - data[:, j]  # each person's difference
        sd = d.std(ddof=1)
        t = None if sd < 1e-12 else d.mean() / (sd / math.sqrt(n))  # paired t
        rows.append([i, j, d.mean(), t, 1.0 if t is None else p_of_t(t, n - 1)])
    worst = 0.0
    for rank, row in enumerate(sorted(rows, key=lambda r: r[4])):  # Holm: smallest p first
        worst = max(worst, min(1.0, row[4] * (len(rows) - rank)))  # multiply by the number left, never decreasing
        row[4] = worst
    return rows


# ---------- data ----------
def read(folder):
    """({participant: {measure: [hand, object, mouse]}}, [messages about what was left out])"""
    def rows(name):
        """The rows of one CSV file ([] if it does not exist)."""
        path = folder / name
        return list(csv.DictReader(open(path, encoding="utf-8-sig"))) if path.exists() else []
    tasks, ratings = {}, {}
    for r in rows("comparison.csv"):  # a row sent twice is the same row; the last one counts
        tasks.setdefault((r["participant"], r["session"]), {})[r["technique"], r["task"]] = r
    for r in rows("ratings.csv"):
        ratings.setdefault((r["participant"], r["session"]), {})[r["technique"]] = r
    people, notes = {}, []
    for who, session in sorted(tasks):
        done, answers = tasks[who, session], ratings.get((who, session), {})
        if len(done) < TASKS * len(TECHNIQUES) or len(answers) < len(TECHNIQUES):  # not finished: leave out
            notes.append(f"{who} ({session}): not complete ({len(done)} of {TASKS * len(TECHNIQUES)} tasks, {len(answers)} of 3 ratings), left out")
            continue
        if who in people:
            notes.append(f"{who} did the test more than once: the last complete session counts")
        of = lambda key, tech: [float(r[key]) for (t, _), r in done.items() if t == tech]  # one value per task of a technique
        people[who] = {"seconds": [np.mean(of("seconds", t)) for t in TECHNIQUES], "wrong": [sum(of("wrong", t)) for t in TECHNIQUES],
                       **{q: [float(answers[t][q]) for t in TECHNIQUES] for q in ("satisfaction", "engagement", "usability")}}
    return people, notes


# ---------- report ----------
def p_text(p):
    """A p value written the APA way."""
    return "p < .001" if p < .001 else f"p = {p:.3f}".replace("0.", ".")


def small(p):
    """A p value for the tables."""
    return "&lt; 0.0001" if p < .0001 else f"{p:.4f}"


def in_words(key, data, result, tests):
    """The result of one measure as a sentence."""
    title, unit, better, _ = MEASURES[key]
    means = np.asarray(data).mean(0)
    if result is None:
        return "The ANOVA cannot be calculated: the differences between the techniques were exactly the same for everybody."
    best = int(means.argmin() if better == "lower" else means.argmax())  # the best technique
    stat = f"F({result['df1']}, {result['df2']}) = {result['F']:.2f}, {p_text(result['p'])}, partial η² = {result['eta']:.2f}"
    if result["p"] >= .05:  # not significant
        text = f"There was no significant difference between the techniques in {title.lower()}, {stat}. With this few participants, that does not prove they are equal."
    else:  # significant
        text = f"The technique had a significant effect on {title.lower()}, {stat}. {NAMES[TECHNIQUES[best]]} had the best mean ({means[best]:.2f})."
        real = [f"{NAMES[TECHNIQUES[i]].lower()} and {NAMES[TECHNIQUES[j]].lower()} ({p_text(p)})" for i, j, _, t, p in tests if t is not None and p < .05]
        text += f" Holm-corrected paired t-tests show a difference between {'; '.join(real)}." if real else " No single pair differs significantly after the Holm correction."
    if result["p"] < .05 <= result["p_gg"]:  # significant only without the correction
        text += f" Note: after the Greenhouse-Geisser correction it is no longer significant ({p_text(result['p_gg'])})."
    return text


def chart(key, data):
    """A bar chart (mean, standard error, one dot per participant) as base64 PNG text."""
    import matplotlib
    matplotlib.use("Agg")  # draw without a window
    import matplotlib.pyplot as plt
    data = np.asarray(data, float)
    fig, ax = plt.subplots(figsize=(5.4, 3.4), dpi=150)
    for i, t in enumerate(TECHNIQUES):
        ax.bar(i, data[:, i].mean(), width=.6, color=COLORS[t], alpha=.85,  # the mean bar
               yerr=data[:, i].std(ddof=1) / math.sqrt(len(data)), capsize=5, ecolor="#333333")  # standard error
        ax.plot(np.full(len(data), i) + np.linspace(-.12, .12, len(data)), data[:, i], "o", ms=4, color="#222222", alpha=.55)  # each participant
    ax.set_xticks(range(3), [NAMES[t] for t in TECHNIQUES])
    ax.set_ylabel(f"{MEASURES[key][0]} ({MEASURES[key][1]})")
    ax.set_ylim(0, 7.4 if MEASURES[key][1] == "1 to 7" else None)  # ratings go up to 7
    ax.spines[["top", "right"]].set_visible(False)  # cleaner look
    fig.tight_layout()
    out = io.BytesIO()
    fig.savefig(out, format="png")
    plt.close(fig)
    return base64.b64encode(out.getvalue()).decode()


def report(people, notes):
    """The whole HTML report."""
    who, n = sorted(people), len(people)
    out = [f"<h1>NOVA: results of the comparison test</h1><p>Three interaction techniques: hand gestures, the control object and the mouse. "
           f"<b>{n} participants</b>, each using all three (order rotated). One-way repeated measures ANOVA, significance level .05. "
           "Error bars show the standard error; dots are participants.</p>"]
    if n < WANTED:  # warn while there are too few people
        out.append(f"<p class=warn><b>Not enough yet:</b> {n} of {WANTED} participants. These numbers will still change; do not report them.</p>")
    for key, (title, unit, better, what) in MEASURES.items():  # one section per measure
        data = [people[p][key] for p in who]
        result, tests = anova(data), pairs(data)
        a = np.asarray(data, float)
        out.append(f"<h2>{title}</h2><p>{unit}, {better} is better: {what}</p><p class=words>{html.escape(in_words(key, data, result, tests))}</p>"
                   f"<img width=540 src='data:image/png;base64,{chart(key, data)}'>")
        out.append("<table><tr><th>Participant</th>" + "".join(f"<th>{NAMES[t]}</th>" for t in TECHNIQUES) + "</tr>"  # the data table
                   + "".join(f"<tr><td>{html.escape(p)}</td>" + "".join(f"<td>{v:.2f}</td>" for v in row) + "</tr>" for p, row in zip(who, a))
                   + "<tr class=sum><td>Mean</td>" + "".join(f"<td>{v:.2f}</td>" for v in a.mean(0)) + "</tr><tr class=sum><td>Standard deviation</td>"
                   + "".join(f"<td>{v:.2f}</td>" for v in a.std(0, ddof=1)) + "</tr></table>")
        if result:  # the ANOVA table
            r = result
            out.append(f"<table><tr><th>Source</th><th>SS</th><th>df</th><th>MS</th><th>F</th><th>p</th><th>p (Greenhouse-Geisser)</th><th>partial η²</th></tr>"
                       f"<tr><td>Technique</td><td>{r['ss_tech']:.3f}</td><td>{r['df1']}</td><td>{r['ms_tech']:.3f}</td><td>{r['F']:.3f}</td><td>{small(r['p'])}</td><td>{small(r['p_gg'])} (ε = {r['eps']:.2f})</td><td>{r['eta']:.3f}</td></tr>"
                       f"<tr><td>Participants</td><td>{r['ss_person']:.3f}</td><td>{n - 1}</td><td>{r['ss_person'] / (n - 1):.3f}</td><td></td><td></td><td></td><td></td></tr>"
                       f"<tr><td>Error</td><td>{r['ss_error']:.3f}</td><td>{r['df2']}</td><td>{r['ms_error']:.3f}</td><td></td><td></td><td></td><td></td></tr></table>")
            out.append("<table><tr><th>Pair</th><th>Mean difference</th><th>t</th><th>p (Holm)</th></tr>" + "".join(  # the pair tests table
                f"<tr><td>{NAMES[TECHNIQUES[i]]} − {NAMES[TECHNIQUES[j]]}</td><td>{d:.2f}</td><td>{'–' if t is None else f'{t:.2f}'}</td><td>{'–' if t is None else small(p)}</td></tr>"
                for i, j, d, t, p in tests) + "</table>")
    if notes:  # who was left out
        out.append("<h2>Left out</h2><ul>" + "".join(f"<li>{html.escape(x)}</li>" for x in notes) + "</ul>")
    out.append("<h2>To keep in mind</h2><p>With 5 participants only large differences become significant. Ratings from 1 to 7 are treated as "
               "numbers, as is usual in HCI studies. Everybody already knows the mouse but used the hand and the object for the first time.</p>")
    style = ("body{font:15px/1.5 Calibri,Arial,sans-serif;max-width:820px;margin:32px auto;padding:0 16px;color:#1c1a2b}h2{margin-top:38px}"  # page style
             "table{border-collapse:collapse;margin:12px 0}td,th{border:1px solid #ccc;padding:5px 10px;text-align:left}th{background:#f0eefb}"
             ".sum td{font-weight:bold}.warn{background:#fff0d6;padding:10px 14px}.words{background:#f4f3f9;padding:10px 14px}img{max-width:100%}")
    return f"<!doctype html><html lang=en><head><meta charset=utf-8><title>NOVA ANOVA results</title><style>{style}</style></head><body>{''.join(out)}</body></html>"


def main(folder=FOLDER, show=True):
    """Reads the results, writes the report and opens it."""
    sys.stdout.reconfigure(errors="replace")  # the Windows console has no "η²"
    people, notes = read(folder)
    for note in notes:
        print("-", note)
    if len(people) < 2:  # the ANOVA needs at least 2 people
        print(f"Complete participants: {len(people)}. The ANOVA needs at least 2, and your brief asks for {WANTED}.\n"
              "Run the comparison test first: start NOVA, press C.")
        return None
    path = folder / "ANOVA_Results.html"
    path.write_text(report(people, notes), encoding="utf-8")
    print(f"{len(people)} complete participants. Saved {path}")
    for key in MEASURES:  # also print each result
        data = [people[p][key] for p in sorted(people)]
        print(f"* {MEASURES[key][0]}: {in_words(key, data, anova(data), pairs(data))}")
    if show:
        webbrowser.open(path.as_uri())  # open in the browser
    return path


def _self_test():
    """Checks the statistics against values from statistics tables and a textbook example."""
    close = lambda a, b, tol: abs(a - b) <= tol
    # Critical values printed in every F and t table
    for f, d1, d2, p in ((4.459, 2, 8, .05), (8.649, 2, 8, .01), (4.103, 2, 10, .05), (5.318, 1, 8, .05)):
        assert close(p_of_f(f, d1, d2), p, 2e-4), (f, p_of_f(f, d1, d2))
    for t, d, p in ((2.776, 4, .05), (4.604, 4, .01), (2.571, 5, .05)):
        assert close(p_of_t(t, d), p, 2e-4), (t, p_of_t(t, d))
    # A textbook repeated measures example: 6 people, 3 times; F(2, 10) = 12.53, p = .002
    r = anova([[45, 50, 55], [42, 42, 45], [36, 41, 43], [39, 35, 40], [51, 55, 59], [44, 49, 56]])
    assert close(r["ss_tech"], 143.44, .01) and close(r["ss_error"], 57.22, .01) and close(r["F"], 12.53, .01) and close(r["p"], .002, 5e-4), r
    # Two techniques: the ANOVA must agree with the paired t-test (F = t squared, the same p)
    two = [[3, 5], [4, 4.5], [2, 6], [5, 5.5], [3, 7]]
    a, (_, _, _, t, p) = anova(two), pairs(two)[0]
    assert close(a["F"], t * t, 1e-9) and close(a["p"], p, 1e-9) and close(a["eps"], 1, 1e-9)
    assert anova([[1, 2, 3], [2, 3, 4]]) is None  # the same steps for everybody
    print("anova self-test passed")


if __name__ == "__main__":  # only when this file is run directly
    _self_test() if "--test" in sys.argv else main()

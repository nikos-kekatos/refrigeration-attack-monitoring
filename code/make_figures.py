"""Figures .

Figure_timeline.pdf: attack A1, seed 3, store s003, display case dc3 (the fastest violation): true air and food
temperature, the observer's food estimate, the 7 C limit, the attack start, the first alarm of each tier in
that store, and the true limit violation. Data: simulator + observer (same seed and scenario as evaluate.py)
and results/eval_runs.json for the alarms.
Figure_margins.pdf: per scenario, margin between first detection and first true temperature-limit violation
in each harmed store, for device-only, conventional T1, observer (rack metering), the full hierarchy with rack
meters and the full hierarchy with dedicated meters (option set 1: series added, hollow orange squares; the
x-axis now extends past the smallest margin so that every margin, including the observer's -140 min in A3n1, is
drawn, and the scenarios A3n1v, A3pv and A3pRv of results/eval_summary_valve.json are added at the bottom)
(results/eval_summary.json, the same stacks and classification as tab_detection: no detection stack counts
evidence-loss alarms). Negative margin = late detection; harmed stores never detected by a stack are drawn as
a cross at the left edge with their count. Evidence-loss notifications (D5, EV-*) are drawn separately as
hollow grey diamonds, because an unavailable store is not a detected attack (option group 6).
Colours: categorical slots 1-3 of the dataviz reference palette (blue, orange, aqua) plus neutral grey.
option set 2 (2026-11-15): both figures drawn at the final print width of the page layout
(\textwidth = 390 pt = 5.42 in), to be included at width=\linewidth with no height constraint, so that no scaling
happens; every text is at least 8 pt.
  Figure_timeline.pdf: the alarm and violation labels are stacked in the empty pre-attack area above the curves,
    right-aligned, each with a thin leader ending in a dot on its line; the legend is above the axes. Fonts 8.5 pt. The curve data are cached in results/figure_timeline_data.json (one simulation).
  Figure_margins.pdf: two panels. (a) main scenarios (eval_summary.json, harmed stores > 0, without the
    falsified-reading scenarios of panel (b)), options device, conventional T1, observer (rack meters) and full
    hierarchy (rack meters), plus evidence-loss notices for the A4 scenarios. (b) falsified-reading scenarios
    A3n1, A3pR, A3n1v, A3pv, A3pRv, A3pS, A3pS1, full hierarchy with rack meters, with idealised per-unit meters
    and with realistic calibrated per-unit meters (eval_summary{,_valve,_a3ps,_a3ps1}.json and
    eval_summary_realmeter.json / eval_summary_a3ps1_real.json). Each option has its own sub-row and marker; the
    number of harmed stores that an option never detected is printed in a column to the right of the panel
    instead of next to the markers. Panel (a) is written to Figure_margins.pdf (5.8 in tall, so the current include
    with height=0.78\\textheight does not scale it) and panel (b) to Figure_margins_b.pdf (same width); both panels
    in one float would be taller than the text height.
option set 3 (2026-11-15): the never-detected counts were one column per option, each count at its
own sub-row, so the counts of one scenario lay on a diagonal and were read as staggered. Now:
  panel (b) (Figure_margins_b.pdf, three options, sub-rows 0.12 in apart): one count column; on the y-centre of
    every option's sub-row it shows that option's marker followed by its count (va='center'), so each count is
    on the line of the markers it counts and carries the option's marker;
  panel (a) (Figure_margins.pdf, four options, 18 scenarios; sub-rows only 0.052 in = 3.7 pt apart, too close for
    8-pt numbers on every sub-row within the text height): one column per option, headed by the option's marker in
    legend order on one baseline, and every count of a scenario on that scenario's y-centre (one baseline per
    scenario row).
  In both, the alternating scenario bands extend across the count column(s). The panel titles "(a) ..." and "(b) ..." are dropped, since the panels are two separate figures.
"""
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import sim_store as S
import observer as O
import attacks as A

ROOT = Path(__file__).resolve().parent.parent
FIG, RES = ROOT / "figures", ROOT / "results"
BLUE, ORANGE, AQUA, GREY, INK = "#2a78d6", "#eb6834", "#1baf7a", "#8a8984", "#0b0b0b"
PURPLE = "#6a4c93"
TEXTWIDTH_IN = 390 / 72.27  # elsarticle preprint,review,12pt: \textwidth = 390 pt
plt.rcParams.update({"font.size": 8.5, "axes.labelsize": 8.5, "xtick.labelsize": 8, "ytick.labelsize": 8,
                     "legend.fontsize": 8, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#52514e", "axes.labelcolor": INK, "xtick.color": "#52514e",
                     "ytick.color": "#52514e", "pdf.fonttype": 42})



def timeline_data(seed=3, store="s003", unit="dc3"):
    cache = RES / "figure_timeline_data.json"
    key = dict(seed=seed, store=store, unit=unit)
    if cache.exists():
        d = json.loads(cache.read_text())
        if d.get("key") == key:
            return d
    ev, tr, meta = S.run(6, 30, seed=seed, script=A.a1(6))
    i = meta["units"].index(f"{store}/{unit}")
    T = np.array(tr["t_air"])[:, i]; F = np.array(tr["t_foods"])[:, i]
    t = (np.arange(len(T)) + 1) * 60
    v = [x for x in O.run_observer(ev, meta) if x["store"] == store and x["unit"] == unit]
    t0 = min(e["ts"] for e in A.a1(6) if e["store"] == store)
    w = (t >= t0 - 3600) & (t <= t0 + 3600)
    d = dict(key=key, t0=int(t0), t=t[w].tolist(), air=T[w].tolist(), food=F[w].tolist(),
             te=[x["ts"] for x in v if t0 - 3600 <= x["ts"] <= t0 + 3600],
             fe=[x["food_est"] for x in v if t0 - 3600 <= x["ts"] <= t0 + 3600],
             _note="make_figures.timeline_data: A1, true air/food of the unit and the observer estimate, +/-60 min")
    cache.write_text(json.dumps(d))
    return d


def timeline(seed=3, store="s003", unit="dc3"):
    d = timeline_data(seed, store, unit)
    t0 = d["t0"]
    x = lambda ts: (np.asarray(ts) - t0) / 60
    fig, ax = plt.subplots(figsize=(TEXTWIDTH_IN, 3.1))
    ax.plot(x(d["t"]), d["air"], color=BLUE, lw=1.8, label="air (true)")
    ax.plot(x(d["t"]), d["food"], color=ORANGE, lw=1.8, label="product (true)")
    ax.plot(x(d["te"]), d["fe"], color=AQUA, lw=1.3, ls="--", label="product (observer estimate)")
    ax.axhline(7.0, color=GREY, lw=1, ls=":")
    ax.set_xlim(-60, 60)
    ax.text(-59, 7.3, "7 \u00b0C limit", color="#52514e", fontsize=8.5)
    runs = json.loads((RES / "eval_runs.json").read_text())
    r = next(z for z in runs if z["scenario"] == "A1" and z["seed"] == seed)
    firsts = {}
    for tl, tc, rule, s in r["alarms"]:
        if s in (store, "fleet") and tc is not None and tc >= t0:
            tier = {"D": "device", "S": "store rules", "O": "observer", "F": "fleet", "E": "evidence loss",
                    "T": "conventional"}[rule[0]]
            if rule == "D5":
                tier = "evidence loss"
            if rule in ("T1S", "TD"):
                continue
            if tier not in firsts or tc < firsts[tier][0]:
                firsts[tier] = (tc, rule)
    ylo, yhi = ax.get_ylim()
    marks = sorted(firsts.items(), key=lambda kv: kv[1][0])
    hv = r["harm"].get(store)
    lab = [(f"{tier} ({rule}), {(tc - t0) / 60:.1f} min", (tc - t0) / 60, INK, "-") for tier, (tc, rule) in marks]
    if hv:
        lab.append((f"product passes 7 \u00b0C, {(hv - t0) / 60:.1f} min", (hv - t0) / 60, ORANGE, "-."))
    lab.sort(key=lambda z: z[1])
    # every label in the empty pre-attack area above the curves, right-aligned, with a thin leader to its line
    step = 1.05
    ytop = max(yhi, max(d["air"]) + step * (len(lab) - 2.5))
    for k, (txt, xm, c, ls) in enumerate(lab):
        ax.axvline(xm, color=c, lw=0.9 if c == INK else 1.0, ls=ls, alpha=0.6 if c == INK else 1.0)
        y = ytop - step * k
        ax.text(-4, y, txt, fontsize=8.5, color=INK, ha="right", va="center")
        ax.plot([-3.4, xm], [y, y], color=INK, lw=0.5, alpha=0.5)
        ax.plot([xm], [y], marker="o", ms=2.2, color=INK)
    ax.set_ylim(ylo, ytop + 0.7)
    ylo, yhi = ax.get_ylim()
    ax.axvline(0, color=INK, lw=1.2)
    ax.text(-1.0, ylo + 0.04 * (yhi - ylo), "attack", fontsize=8.5, color=INK, ha="right", va="bottom")
    ax.set_xlabel("time relative to the attack command (min)")
    ax.set_ylabel("temperature (\u00b0C)")
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), frameon=False, ncol=3, fontsize=8.5)
    fig.tight_layout(pad=0.3)
    fig.savefig(FIG / "Figure_timeline.pdf")
    plt.close(fig)


# panel (b) scenarios (falsified readings): summary files of the idealised and the realistic per-unit meters
PANEL_B = ["A3n1", "A3pR", "A3n1v", "A3pv", "A3pRv", "A3pS", "A3pS1"]
IDEAL_FILES = ["eval_summary.json", "eval_summary_valve.json", "eval_summary_a3ps.json", "eval_summary_a3ps1.json"]
REAL_FILES = ["eval_summary_realmeter.json", "eval_summary_a3ps1_real.json"]
OPT_A = [("device", "device only", BLUE, "o", "ideal"), ("T1", "conventional alarm T1", GREY, "^", "ideal"),
         ("observer", "observer (rack meters)", AQUA, "s", "ideal"),
         ("full", "full hierarchy (rack meters)", ORANGE, "D", "ideal")]
OPT_B = [("full", "full hierarchy, rack meters", ORANGE, "D", "ideal"),
         ("full (dedicated)", "full hierarchy, per-unit meters (ideal)", BLUE, "o", "ideal"),
         ("full (dedicated)", "full hierarchy, per-unit meters (realistic, calibrated)", AQUA, "^", "real")]
EVID = ("evidence", "evidence-loss notice (not a detection)", PURPLE, "D")


def _load(files):
    out = {}
    for f in files:
        if (RES / f).exists():
            out.update({k: v for k, v in json.loads((RES / f).read_text()).items() if not k.startswith("_") and v})
    return out


def _panel(ax, axr, rows, opts, src, title, xlim, sub, per_sub=False):
    """rows: scenario names; opts: (stack, label, colour, marker, source); src: {'ideal': summ, 'real': summ}.
    One sub-row per option (plus an evidence sub-row where the scenario has evidence-loss notices, panel (a) only);
    the never-detected counts go to the right-hand axes axr, one column per option. Returns legend handles and the
    y extent (in sub-row units)."""
    rng = np.random.default_rng(0)
    y, yt, handles, bands = 0.0, [], {}, []
    for n in rows:
        has_ev = opts is OPT_A and bool(src["ideal"].get(n, {}).get("evidence", {}).get("margins"))
        sub_opts = list(opts) + ([EVID + ("ideal",)] if has_ev else [])
        ys = [y + j * sub for j in range(len(sub_opts))]
        yt.append((n, float(np.mean(ys))))
        bands.append((ys[0] - 0.8 * sub, ys[-1] + 0.8 * sub))
        for j, (st, lab, c, mk, so) in enumerate(sub_opts):
            row = src[so].get(n, {}).get(st)
            if row is None:
                continue
            m = np.array(row["margins"], dtype=float)
            jit = rng.uniform(-0.3, 0.3, len(m)) * sub
            hollow = st == "evidence"
            h = ax.scatter(m, ys[j] + jit, s=10, marker=mk, linewidths=0.6, facecolors="none" if hollow else c,
                           edgecolors=c, alpha=1.0 if hollow else 0.7, zorder=3)
            handles.setdefault(lab, h)
            if st != "evidence":
                miss = row["violated_never_detected"]
                if per_sub:   # marker and count on the option's own sub-row
                    axr.scatter([0.30], [ys[j]], marker=mk, s=12, color=c, linewidths=0.6, zorder=3)
                    xy = (0.62, ys[j])
                else:         # option column, on the scenario's y-centre
                    xy = (j, float(np.mean(ys)))
                axr.text(*xy, str(miss) if miss else "\u2013", fontsize=8, color=c if miss else GREY,
                         ha="center", va="center", fontweight="bold" if miss else "normal")
        y = ys[-1] + 1.6 * sub
    top, bot = -1.8 * sub, y - 0.8 * sub
    for a in (ax, axr):
        a.set_ylim(bot, top)
    for k, (lo, hi) in enumerate(bands):
        if k % 2:
            for a in (ax, axr):
                a.axhspan(lo, hi, color="#f2f1ee", zorder=0, lw=0)
    ax.set_yticks([v for _, v in yt], [n for n, _ in yt])
    ax.tick_params(axis="y", length=0)
    ax.axvline(0, color=INK, lw=0.9, zorder=2)
    ax.set_xlim(*xlim)
    axr.set_xlim(*((0, 1) if per_sub else (-0.6, len(opts) - 0.4)))
    axr.set_xticks([])
    axr.set_yticks([])
    for sp in ("left", "bottom", "top", "right"):
        axr.spines[sp].set_visible(False)
    if per_sub:
        axr.set_title("never\ndetected\n(per option)", fontsize=8, pad=4, linespacing=1.0)
    else:
        axr.set_title("never\ndetected", fontsize=8, pad=13, linespacing=1.0)
        for j, (st, lab, c, mk, so) in enumerate(opts):  # header markers in legend order, one baseline
            axr.scatter([j], [1.0], marker=mk, s=16, color=c, clip_on=False, transform=axr.get_xaxis_transform())
    return handles


def margins():
    ideal, real = _load(IDEAL_FILES), _load(REAL_FILES)
    src = {"ideal": ideal, "real": real}
    base = json.loads((RES / "eval_summary.json").read_text())
    rows_a = [k for k, v in base.items() if not k.startswith("_") and k != "N0" and v and v.get("attack")
              and v["full"]["harmed_stores"] > 0 and k not in PANEL_B]
    rows_b = [k for k in PANEL_B if k in ideal]
    W = TEXTWIDTH_IN
    L, R, GAP = 0.48, 0.80, 0.06            # left label margin, never-detected column, gap (in)
    panels = []
    for key, rows, opts, title, xl, ncol, SUB_IN in (
            ("a", rows_a, OPT_A, "(a) Main scenarios", (-100, 250), 2, 0.052),
            ("b", rows_b, OPT_B, "(b) Falsified readings: metering options", (-160, 220), 1, 0.12)):
        nsub = sum(len(opts) + (1 if opts is OPT_A and ideal.get(n, {}).get("evidence", {}).get("margins") else 0)
                   + 0.6 for n in rows)
        plot_h = nsub * SUB_IN
        nleg = len(opts) + (1 if key == "a" else 0)
        leg_h = 0.17 * int(np.ceil(nleg / ncol)) + 0.05
        panels.append(dict(key=key, rows=rows, opts=opts, title=title, xl=xl, ncol=ncol, plot_h=plot_h,
                           top_h=0.48, bot_h=0.42 + leg_h))
    # panel (a) alone is 5.8 in tall (fits the current include, height <= 0.78 \\textheight = 5.92 in, unscaled);
    # both panels together would be about 8.6 in, taller than the 7.59-in text height, so (b) is a separate file
    for name, keys in (("Figure_margins.pdf", "a"), ("Figure_margins_b.pdf", "b")):
        ps = [q for q in panels if q["key"] in keys]
        H = sum(q["top_h"] + q["plot_h"] + q["bot_h"] for q in ps)
        fig = plt.figure(figsize=(W, H))
        yb = H
        for q in ps:
            yb -= q["top_h"] + q["plot_h"]
            ax = fig.add_axes([L / W, yb / H, (W - L - R - GAP) / W, q["plot_h"] / H])
            axr = fig.add_axes([(W - R) / W, yb / H, R / W, q["plot_h"] / H])
            hd = _panel(ax, axr, q["rows"], q["opts"], src, q["title"], q["xl"], 1.0, per_sub=q["key"] == "b")
            ax.set_xlabel("margin: first violation minus first alarm (min); negative = late", labelpad=2)
            labs = [o[1] for o in q["opts"]] + ([EVID[1]] if EVID[1] in hd else [])
            ax.legend([hd[l] for l in labs if l in hd], [l for l in labs if l in hd], loc="upper left",
                      bbox_to_anchor=(-L / (W - L - R - GAP), -0.42 / q["plot_h"]), frameon=False, ncol=q["ncol"],
                      fontsize=8, handletextpad=0.2, columnspacing=1.0, borderaxespad=0, markerscale=1.5)
            yb -= q["bot_h"]
        fig.savefig(FIG / name)
        plt.close(fig)


if __name__ == "__main__":
    import sys
    if "timeline" in sys.argv or len(sys.argv) == 1:
        timeline()
    if "margins" in sys.argv or len(sys.argv) == 1:
        margins()

"""Results tables, generated from the JSON result files (no simulation).

Reads
  results/eval_summary.json   (evaluate.py)       -> tab_detection.tex  (label tab:det)
  results/sens_observer.json  (sens_observer.py)  -> tab_robustness.tex (label tab:sens)
  results/cost_traffic.json   (cost_traffic.py)   -> tab_cost.tex       (label tab:cost)
and writes those tables plus numbers.md, a plain list of every number a results text may cite, into
results/tables/ (or --out).

Rules: every printed number comes from the JSON. Integers are printed exactly, counts as k/n, and floats as
stored in the JSON (shortest exact repr, no %g truncation). The only derived numbers are the median margin
(median of the margins list of evaluate.py, which are already rounded to 0.1 min) and the 95 % upper bounds
on the false-alarm rate (rule of three for zero alarms, exact Poisson bound otherwise). A missing key stops
the script with the key path; the key names follow evaluate.py, sens_observer.py and cost_traffic.py.

  python make_tables.py [--summary F] [--sens F] [--cost F] [--out DIR] [--only detection robustness cost]
"""
import argparse, json, math, sys
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"

# Detection stacks as defined in evaluate.STACKS; rule classes as in evaluate.CLASS. Copied here so that the
# script does not import the simulator; check_stacks() fails if evaluate.py writes a different stack set.
_DEV = lambda r: r[0] == "D" and r != "D5"
_CMD = lambda r: r[0] in "SF"
_VER = lambda r: r in ("O-PUNSAT", "O-UNSAT")
CLASS = lambda r: ("evidence" if r in ("D5", "O-UNKNOWN") or r.startswith("EV") else "policy" if r[0] in "SF"
                   else "physical")
STACKS = {"device": _DEV, "store-cmd": lambda r: r[0] == "S", "fleet": lambda r: r[0] == "F", "command-only": _CMD,
          "observer": lambda r: _VER(r) or r == "O-RACK", "observer (dedicated)": lambda r: _VER(r) or r == "O-ENERGY",
          "residual (rack)": lambda r: r == "O-RACK", "residual (dedicated)": lambda r: r == "O-ENERGY",
          "T1": lambda r: r == "T1", "T1S": lambda r: r == "T1S", "TD": lambda r: r == "TD",
          "full": lambda r: _DEV(r) or _CMD(r) or _VER(r) or r == "O-RACK",
          "full (dedicated)": lambda r: _DEV(r) or _CMD(r) or _VER(r) or r == "O-ENERGY",
          "evidence": lambda r: CLASS(r) == "evidence"}

# Detection columns of tab_detection (stack key, header). 'full' and 'evidence' are always required.
# All stacks are in numbers.md; more columns can be chosen with --stacks (13 columns do not fit a page).
HEAD = {"device": "Device", "store-cmd": "Store commands", "fleet": "Fleet", "command-only": "Command only",
        "observer": "Observer", "observer (dedicated)": "Observer (ded.)", "residual (rack)": "Residual (rack)",
        "residual (dedicated)": "Residual (ded.)", "T1": "T1", "T1S": "T1S", "TD": "TD", "full": "Full",
        "full (dedicated)": "Full (ded.)"}
DET_COLS = [(k, HEAD[k]) for k in ("device", "command-only", "observer", "T1", "full")]
STACK_KEYS = ["store_attacks", "detected", "missed", "det_min_median", "det_min_max", "within_deadline",
              "harmed_stores", "violation_at_or_before_alarm", "violated_never_detected", "margin_min_min", "margins"]
SENS_KEYS = ["fa_verdict_min", "fa_energy_min", "fa_units", "fa_rack_blocks", "fa_rack_episodes", "a3n_detected", "a3n_delay_median",
             "a3n_delay_max", "a3n_rack_stores", "a1_harmed_stores", "a1_min_margin",
             "a1_violation_at_or_before_alarm", "a1_never_alarmed"]
SENS_LABEL = {"nominal": "nominal", "COP x0.8": r"observer COP $\times 0.8$", "COP x1.2": r"observer COP $\times 1.2$",
              "food mass x0.5": r"product mass $\times 0.5$", "food mass x2": r"product mass $\times 2$",
              "bias +0.5 C": r"sensor bias $+0.5\,^\circ$C", "quantisation 0.1 C": r"quantisation $0.1\,^\circ$C",
              "rack COP daily +/-15 %": r"rack COP daily $\pm 15$\,\%",
              "rack aux step +0.3 kW": r"rack auxiliary step $+0.3$\,kW",
              # option set 3: observer U_f / C_a mismatch against the plant
              "U_f x0.8": r"observer $U_f$ $\times 0.8$", "U_f x1.2": r"observer $U_f$ $\times 1.2$",
              "C_a x0.8": r"observer $C_a$ $\times 0.8$", "C_a x1.2": r"observer $C_a$ $\times 1.2$"}
TRAFFIC_KEYS = ["events", "telemetry_events", "device_to_gateway_bytes_per_store_hour",
                "gateway_to_fleet_bytes_per_store_hour", "reduction_factor", "alarms"]
COST_KEYS = ["rtlola_s_per_unit_day", "monpoly_s_per_store_day_all_9_formulas", "observer_us_per_event"]


class MissingKey(SystemExit):
    pass


def req(d, *path, src=""):
    cur = d
    for i, k in enumerate(path):
        if not isinstance(cur, dict) or k not in cur:
            raise MissingKey(f"make_tables: missing key {'.'.join(map(str, path[:i + 1]))!r} in {src}")
        cur = cur[k]
    return cur


def check(cond, msg):
    if not cond:
        raise SystemExit(f"make_tables: inconsistent input: {msg}")


# ---------------------------------------------------------------- formatting
def fint(x):
    check(isinstance(x, int) and not isinstance(x, bool) or (isinstance(x, float) and x.is_integer()),
          f"expected an integer, got {x!r}")
    return f"{int(x):,}"


def fnum(x, tex=False):
    """Float as stored in the JSON (shortest exact repr); negative numbers in math mode for LaTeX."""
    if x is None:
        return "--" if tex else "none"
    s = repr(float(x)) if not isinstance(x, Decimal) else (str(x) if "." in str(x) else str(x) + ".0")
    return f"${s}$" if tex and s.startswith("-") else s


def fval(x):
    return fint(x) if isinstance(x, int) and not isinstance(x, bool) else fnum(x)


def kn(k, n):
    return f"{fint(k)}/{fint(n)}"


def median_dec(xs):
    """Exact median of the JSON values (Decimal, so 58.8 and 58.7 give 58.75, not a binary float)."""
    v = sorted(Decimal(repr(float(x))) for x in xs)
    m = len(v) // 2
    out = v[m] if len(v) % 2 else (v[m - 1] + v[m]) / 2
    return out.normalize() if out != out.to_integral() else out.quantize(Decimal("0.1"))


def r1(x):
    """One decimal, half up (59.75 -> 59.8), for printed medians of margins (round-1 fix: one-decimal tables)."""
    return Decimal(repr(float(x))).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def rel(p):
    p = Path(p).resolve()
    try:
        return str(p.relative_to(ROOT))
    except ValueError:
        return str(p)


def seeds_text(seeds):
    s = sorted(seeds)
    if s == list(range(s[0], s[-1] + 1)):
        return f"seeds {s[0]}--{s[-1]}"
    return "seeds " + ", ".join(map(str, s))


def poisson_upper95(k):
    """One-sided 95 % upper bound on a Poisson mean after k events: 3 for k = 0 (rule of three uses
    -ln 0.05 = 2.996, rounded up to 3), otherwise the exact bound P(X <= k; mu) = 0.05 by bisection."""
    if k == 0:
        return 3.0
    cdf = lambda mu: sum(math.exp(-mu + i * math.log(mu) - math.lgamma(i + 1)) for i in range(k + 1))
    lo, hi = float(k), float(k) + 10 * math.sqrt(k) + 10
    for _ in range(200):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if cdf(mid) > 0.05 else (lo, mid)
    return hi


# ---------------------------------------------------------------- eval_summary
def load_summary(path):
    d = json.loads(Path(path).read_text())
    src = rel(path)
    meta = req(d, "_meta", src=src)
    for k in ("stores", "hours", "seeds", "warmup_h"):
        req(meta, k, src=src + ":_meta")
    n0 = req(d, "N0", src=src)
    for k in ("runs", "store_hours", "alarms", "by_rule"):
        req(n0, k, src=src + ":N0")
    attacks, others = [], []
    for name, row in d.items():
        if name.startswith("_") or name == "N0":
            continue
        (attacks if req(row, "attack", src=f"{src}:{name}") else others).append(name)
    check(attacks, f"no attack scenario in {src}")
    for name in attacks:
        row = d[name]
        for k in ("runs", "first_rule_counts", "deadline_min", "full_local_det_min_median",
                  "alarm_classes_after_start", "rules_after_start"):
            req(row, k, src=f"{src}:{name}")
        missing = [s for s in STACKS if s not in row]
        if missing:
            raise MissingKey(f"make_tables: scenario {name} in {src} lacks stacks {missing}")
        extra = [k for k, v in row.items() if isinstance(v, dict) and "store_attacks" in v and k not in STACKS]
        check(not extra, f"{name}: stacks {extra} are not in the copy of evaluate.STACKS; update make_tables.py")
        for s in STACKS:
            for k in STACK_KEYS:
                req(row, s, k, src=f"{src}:{name}")
            check_stack(name, s, row[s])
        fr = row["first_rule_counts"]
        check(sum(fr.values()) == row["full"]["store_attacks"],
              f"{name}: first_rule_counts sum {sum(fr.values())} != full.store_attacks {row['full']['store_attacks']}")
        check(fr.get("none", 0) == row["full"]["missed"], f"{name}: first_rule_counts['none'] != full.missed")
    for name in others:
        for k in ("runs", "alarm_classes_after_start", "rules_after_start", "first_after_start_min"):
            req(d[name], k, src=f"{src}:{name}")
    return d, attacks, others


def check_stack(name, s, x):
    t = f"{name}.{s}"
    check(x["detected"] + x["missed"] == x["store_attacks"], f"{t}: detected + missed != store_attacks")
    check(len(x["margins"]) + x["violated_never_detected"] == x["harmed_stores"],
          f"{t}: len(margins) + violated_never_detected != harmed_stores")
    late = sum(1 for m in x["margins"] if m <= 0) + x["violated_never_detected"]
    check(late == x["violation_at_or_before_alarm"],
          f"{t}: margins <= 0 plus never detected = {late}, violation_at_or_before_alarm = "
          f"{x['violation_at_or_before_alarm']} (strict-margin definition broken)")
    if x["margins"]:
        check(round(min(x["margins"]), 1) == x["margin_min_min"], f"{t}: margin_min_min != min(margins)")
    else:
        check(x["margin_min_min"] is None, f"{t}: margin_min_min set without margins")
    check(x["within_deadline"] <= x["detected"], f"{t}: within_deadline > detected")


def det_cell(x):
    if not x["detected"]:
        return kn(0, x["store_attacks"])
    return f"{kn(x['detected'], x['store_attacks'])}, {fnum(x['det_min_median'], True)} ({fint(x['within_deadline'])})"


def first_rules(fr, tex=False):
    items = sorted(fr.items(), key=lambda kv: (kv[0] == "none", -kv[1], kv[0]))
    if tex:
        return ", ".join(f"{'none' if r == 'none' else r} {fint(c)}" for r, c in items)
    return ", ".join(f"{r}: {c}" for r, c in items)


def deadline_text(d, attacks):
    sets = {n: tuple(fnum(v) for v in d[n]["deadline_min"]) for n in attacks}
    common = Counter(sets.values()).most_common(1)[0][0]
    if len(common) != 1:
        common = None
    base = (f"The deadline is {common[0]}\\,min for every store attack" if common else
            "The deadline of each scenario is")
    exc = [n for n in attacks if sets[n] != common]
    if common and not exc:
        return base + "."
    if common:
        parts = [f"in {n}, where it is {' or '.join(sets[n])}\\,min" for n in exc]
        return base + ", except " + "; ".join(parts) + " depending on the units touched in each seed."
    return base + " " + "; ".join(f"{' or '.join(sets[n])}\\,min in {n}" for n in exc) + "."


def tab_detection(d, attacks, src, cols):
    """Two tables: tab:det (rotated, detection per monitoring option) and tab:outcome (full hierarchy)."""
    meta = d["_meta"]
    runs = sorted({d[n]["runs"] for n in attacks})
    check(len(runs) == 1, f"attack scenarios have different run counts {runs}")
    hdr = " & ".join([r"\textbf{Id}"] + [rf"\textbf{{{h}}}" for _, h in cols])
    cap = (rf"\caption{{Detection per attacked store and monitoring option over {runs[0]} runs per scenario "
           r"(scenarios in Table~\ref{tab:scen}, rules in Tables~\ref{tab:rules} and~\ref{tab:rules2}) "
           rf"({seeds_text(meta['seeds'])}). A cell gives detected / attacked stores, the median delay (min) and, in "
           r"brackets, the stores detected within the deadline. Section~\ref{sec:eval} defines the delay and the "
           r"deadline and lists the rules of each option. " + deadline_text(d, attacks) + " "
           r"Evidence-loss notices are not detections; Table~\ref{tab:outcome} lists them.}")
    L = [r"\begin{sidewaystable}", r"\centering", cap, r"\label{tab:det}",
         rf"% src: {src} (generated by code/make_tables.py; do not edit by hand)",
         r"\linespread{1}\footnotesize", r"\setlength{\tabcolsep}{4pt}",
         r"\resizebox{\ifdim\width>\linewidth\linewidth\else\width\fi}{!}{%",
         r"\begin{tabular}{@{}" + "l" * (len(cols) + 1) + "@{}}", r"\toprule", hdr + r" \\", r"\midrule"]
    O = [r"\begin{table}[tbp]", r"\centering",
         r"\caption{Outcome of the full hierarchy per attack scenario (Table~\ref{tab:scen}; rules in Tables~\ref{tab:rules} and~\ref{tab:rules2}). Viol.\ gives the harmed stores whose first "
         r"violation is at or before the first alarm, including stores without an alarm. Margin gives the smallest and "
         r"the median time (min) from the first alarm to the first violation over harmed stores with an alarm. "
         r"Evidence gives the stores with an evidence-loss notice and its median delay (min); a delay of 0.0 means "
         r"that the notice came in the same telemetry step as the first harmful action or before it (the outage or "
         r"silencing of A4c, A4g and A4w starts before the attack, and delays are clipped at zero). Medians are "
         r"rounded to 0.1\,min. First rule gives the rule "
         r"of the first alarm and the number of attacked stores where it came first.}",
         r"\label{tab:outcome}", rf"% src: {src} (generated by code/make_tables.py; do not edit by hand)",
         r"\linespread{1}\footnotesize", r"\setlength{\tabcolsep}{4pt}",
         r"\begin{tabular}{@{}l r r l l@{}}", r"\toprule",
         r"\textbf{Id} & \textbf{Viol.} & \textbf{Margin min / med.} & \textbf{Evidence} & \textbf{First rule} \\",
         r"\midrule"]
    for n in attacks:
        row = d[n]
        f, ev = row["full"], row["evidence"]
        marg = (f"{fnum(f['margin_min_min'], True)} / {fnum(r1(median_dec(f['margins'])), True)}"
                if f["margins"] else "--")
        evc = (f"{kn(ev['detected'], ev['store_attacks'])}, {fnum(ev['det_min_median'], True)}"
               if ev["detected"] else kn(0, ev["store_attacks"]))
        keys = ",".join(k for k, _ in cols)
        L.append(f"% src: {src}:{n}.{{{keys}}}.{{detected,store_attacks,det_min_median,within_deadline}}")
        cells = [n] + [det_cell(row[k]) for k, _ in cols]
        check(len(cells) == len(cols) + 1, f"{n}: wrong cell count")
        L.append(" & ".join(cells) + r" \\")
        O.append(f"% src: {src}:{n}.full.{{violation_at_or_before_alarm,harmed_stores,margin_min_min,margins}}; "
                 f"{n}.evidence.{{detected,store_attacks,det_min_median}}; {n}.first_rule_counts")
        O.append(" & ".join([n, kn(f["violation_at_or_before_alarm"], f["harmed_stores"]), marg, evc,
                             first_rules(row["first_rule_counts"], tex=True)]) + r" \\")
    L += [r"\bottomrule", r"\end{tabular}}", r"\end{sidewaystable}", ""]
    O += [r"\bottomrule", r"\end{tabular}", r"\end{table}", ""]
    return "\n".join(L) + "\n" + "\n".join(O)

ALL_STACKS = [("device", "Device"), ("store-cmd", "Store cmd."), ("fleet", "Fleet"), ("command-only", "Cmd. only"),
              ("observer", "Obs."), ("observer (dedicated)", "Obs. (ded.)"), ("residual (rack)", "O2R"),
              ("residual (dedicated)", "O2"), ("T1", "T1"), ("T1S", "T1S"), ("TD", "TD"), ("full", "Full"),
              ("full (dedicated)", "Full (ded.)")]


ALL_STACKS_PARTS = (ALL_STACKS[:7], ALL_STACKS[7:])  # round-1 fix: two sideways tables of 7 and 6 options


def tab_allstacks(d, attacks, src):
    """Wide tables (split in two, tiers and observer / residuals, baselines and full):
    every detection stack, cell = detected/attacked stores (violations at or before alarm)."""
    out = []
    for part, (cols, label) in enumerate(zip(ALL_STACKS_PARTS, ("tab:allstacks", "tab:allstacks2"))):
        hdr = " & ".join([r"\textbf{Id}"] + [rf"\textbf{{{h}}}" for _, h in cols])
        cap = (r"\caption{All monitoring options per attack scenario (Table~\ref{tab:scen}), part 1: device, store and fleet tiers and the "
               r"observer. A cell gives detected / attacked stores and, in brackets, the harmed stores whose first "
               r"violation is at or before the option's first alarm, including stores the option never detected. "
               r"Store cmd.\ is S1--S5, Fleet is F1--F3, Cmd.\ only is both, Obs.\ is the observer verdicts with "
               r"O2R (ded.: with O2), and O2R is the rack residual alone. Table~\ref{tab:allstacks2} gives the other "
               r"options.}") if part == 0 else (
              r"\caption{All monitoring options per attack scenario, part 2: the per-unit residual O2 alone, the "
               r"conventional alarms and the full hierarchy with rack meters (Full) and with a meter per condensing "
               r"unit (Full (ded.)). Cells as in Table~\ref{tab:allstacks}.}")
        L = [r"\begin{sidewaystable}", r"\centering", cap,
             rf"\label{{{label}}}", rf"% src: {src} (generated by code/make_tables.py; do not edit by hand)",
             r"\linespread{1}\footnotesize", r"\setlength{\tabcolsep}{6pt}",
             r"\resizebox{\ifdim\width>\linewidth\linewidth\else\width\fi}{!}{%",
             r"\begin{tabular}{@{}l" + "r" * len(cols) + "@{}}", r"\toprule", hdr + r" \\", r"\midrule"]
        for n in attacks:
            row = d[n]
            cells = [n]
            for k, _ in cols:
                x = row[k]
                cells.append(f"{kn(x['detected'], x['store_attacks'])} ({fint(x['violation_at_or_before_alarm'])})")
            L.append(f"% src: {src}:{n}.<stack>.{{detected,store_attacks,violation_at_or_before_alarm}}")
            L.append(" & ".join(cells) + r" \\")
        L += [r"\bottomrule", r"\end{tabular}}", r"\end{sidewaystable}", ""]
        out.append("\n".join(L))
    return "\n".join(out)


# ---------------------------------------------------------------- sens_observer
def parse_kn(s, where):
    check(isinstance(s, str) and s.count("/") == 1, f"{where}: expected 'k/n', got {s!r}")
    k, n = s.split("/")
    return int(k), int(n)


def load_sens(path):
    d = json.loads(Path(path).read_text())
    src = rel(path)
    check(d, f"{src} is empty")
    for c, row in d.items():
        for k in SENS_KEYS:
            req(row, k, src=f"{src}:{c}")
        late, never = row["a1_violation_at_or_before_alarm"], row["a1_never_alarmed"]
        check(never <= late <= row["a1_harmed_stores"], f"{c}: never <= late <= harmed violated")
        # option group 6: a late alarmed store must show in the smallest margin
        if late - never > 0:
            check(row["a1_min_margin"] is not None and row["a1_min_margin"] <= 0,
                  f"{c}: {late - never} stores alarmed at or after the violation but a1_min_margin = "
                  f"{row['a1_min_margin']} (margin not over all harmed stores)")
        parse_kn(row["a3n_detected"], f"{c}.a3n_detected")
        parse_kn(row["a3n_rack_stores"], f"{c}.a3n_rack_stores")
    return d


def tab_robustness(d, src):
    # sens_observer.py: a3n_detected = k/(14 per seed), a3n_rack_stores = k/(2 per seed)
    seeds = {parse_kn(r["a3n_detected"], c)[1] / 14 for c, r in d.items()} | \
            {parse_kn(r["a3n_rack_stores"], c)[1] / 2 for c, r in d.items()}
    check(len(seeds) == 1 and next(iter(seeds)).is_integer(), f"denominators imply different seed counts {seeds}")
    ns = int(next(iter(seeds)))
    words = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five"}.get(ns, str(ns))
    head = [r"\linespread{1}\footnotesize", r"\setlength{\tabcolsep}{4pt}"]
    F = [r"\begin{table}[tbp]", r"\centering",
         rf"\caption{{False alarms of the observer in normal operation after the warm-up under model and sensor "
         rf"errors, {words} seeds per condition: O3 verdict minutes, O2 alarm minutes, units with either alarm, and "
         r"O2R alarm blocks and episodes (maximal runs of consecutive blocks per rack).}",
         r"\label{tab:sens}", rf"% src: {src} (generated by code/make_tables.py; do not edit by hand)"] + head + [
         r"\begin{tabular}{@{}l r r r r r@{}}", r"\toprule",
         r"\textbf{Condition} & \textbf{O3 min} & \textbf{O2 min} & \textbf{Units} & \textbf{O2R blocks} & "
         r"\textbf{O2R episodes} \\", r"\midrule"]
    D = [r"\begin{table}[tbp]", r"\centering",
         rf"\caption{{Observer detection under model and sensor errors, {words} seeds per condition. A3n: display "
         r"cases detected by O2 over attacked cases, median and largest O2 delay (min), and stores detected by O2R. "
         r"A1: smallest margin (min) over harmed stores with an observer alarm, harmed stores whose first violation is "
         r"at or before the first observer alarm, and harmed stores never alarmed. A1 counts are stores.}",
         r"\label{tab:sensdet}", rf"% src: {src} (generated by code/make_tables.py; do not edit by hand)",
         # round-1 fix: two-row headers, narrower columns and a width guard (was 106 pt overfull)
         r"\linespread{1}\footnotesize", r"\setlength{\tabcolsep}{3pt}",
         r"\resizebox{\ifdim\width>\linewidth\linewidth\else\width\fi}{!}{%",
         r"\begin{tabular}{@{}l r r r r r r@{}}", r"\toprule",
         r" & \multicolumn{3}{c}{\textbf{A3n}} & \multicolumn{3}{c}{\textbf{A1}} \\",
         r"\cmidrule(lr){2-4}\cmidrule(lr){5-7}",
         r" & \textbf{Units} & \textbf{Delay} & \textbf{Stores} & \textbf{Min} & & \\",
         r"\textbf{Condition} & \textbf{(O2)} & \textbf{med./max} & \textbf{(O2R)} & "
         r"\textbf{margin} & \textbf{Viol.} & \textbf{Never} \\", r"\midrule"]
    for c, r in d.items():
        label = SENS_LABEL.get(c)
        check(label is not None, f"condition {c!r} has no LaTeX label in SENS_LABEL; add one")
        a3d = parse_kn(r["a3n_detected"], c)
        a3r = parse_kn(r["a3n_rack_stores"], c)
        dl = (f"{fnum(r['a3n_delay_median'], True)} / {fnum(r['a3n_delay_max'], True)}"
              if r["a3n_delay_median"] is not None else "--")
        F.append(f"% src: {src}:{c}.{{fa_verdict_min,fa_energy_min,fa_units,fa_rack_blocks,fa_rack_episodes}}")
        F.append(" & ".join([label, fint(r["fa_verdict_min"]), fint(r["fa_energy_min"]), fint(r["fa_units"]),
                             fint(r["fa_rack_blocks"]), fint(r["fa_rack_episodes"])]) + r" \\")
        D.append(f"% src: {src}:{c}.{{a3n_*,a1_*}}")
        D.append(" & ".join([label, kn(*a3d), dl, kn(*a3r), fnum(r["a1_min_margin"], True),
                             kn(r["a1_violation_at_or_before_alarm"], r["a1_harmed_stores"]),
                             kn(r["a1_never_alarmed"], r["a1_harmed_stores"])]) + r" \\")
    F += [r"\bottomrule", r"\end{tabular}", r"\end{table}", ""]
    D += [r"\bottomrule", r"\end{tabular}}", r"\end{table}", ""]
    return "\n".join(F) + "\n" + "\n".join(D)


# ---------------------------------------------------------------- cost_traffic
def load_cost(path):
    d = json.loads(Path(path).read_text())
    old = "monpoly_s_per_store_day_all_8_specs"  # key before round 1 (same quantity: the nine formula files)
    if old in d.get("cost", {}) and COST_KEYS[1] not in d["cost"]:
        d["cost"][COST_KEYS[1]] = d["cost"].pop(old)
    src = rel(path)
    for run in ("normal", "A1"):
        for k in TRAFFIC_KEYS:
            req(d, run, k, src=src)
    for k in COST_KEYS:
        req(d, "cost", k, src=src)
    req(d, "meter_bytes_per_store_hour", src=src)
    return d


def tab_cost(d, src):
    c = d["cost"]
    L = [r"\begin{table}[tbp]", r"\centering",
         r"\caption{Traffic per tier and monitor cost. Traffic counts JSON payloads per store-hour, without MQTT "
         r"and TCP framing, on one normal run and one A1 run of the same seed. Cost is the wall-clock time of each "
         r"monitor on the normal run on one laptop core; the RTLola time includes the CSV export and the process "
         r"start per unit, and the MonPoly time includes the log export.}",
         r"\label{tab:cost}", rf"% src: {src} (generated by code/make_tables.py; do not edit by hand)",
         r"\linespread{1}\footnotesize", r"\begin{tabular}{@{}l r r@{}}", r"\toprule",
         r"\textbf{Traffic} & \textbf{Normal} & \textbf{A1} \\", r"\midrule"]
    rows = [("events", "Events"), ("telemetry_events", "Telemetry events"),
            ("device_to_gateway_bytes_per_store_hour", "Device to gateway (B per store-hour)"),
            ("gateway_to_fleet_bytes_per_store_hour", "Gateway to fleet (B per store-hour)"),
            ("reduction_factor", "Reduction factor"), ("alarms", "Alarms forwarded")]
    for k, lab in rows:
        f = fnum if k == "reduction_factor" else fint
        L.append(f"% src: {src}:{{normal,A1}}.{k}")
        L.append(f"{lab} & {f(d['normal'][k])} & {f(d['A1'][k])} \\\\")
    L.append(f"% src: {src}:meter_bytes_per_store_hour")
    L.append(rf"Meter readings (B per store-hour) & \multicolumn{{2}}{{r}}{{{fint(d['meter_bytes_per_store_hour'])}}} \\")
    L += [r"\midrule", r"\textbf{Cost} & \multicolumn{2}{r}{\textbf{Normal run}} \\", r"\midrule"]
    for k, lab in (("rtlola_s_per_unit_day", "RTLola device rules (s per unit-day)"),
                   ("monpoly_s_per_store_day_all_9_formulas", "MonPoly, nine formulas (s per store-day)"),
                   ("observer_us_per_event", r"Observer ($\mu$s per telemetry or meter event)")):
        L.append(f"% src: {src}:cost.{k}")
        L.append(rf"{lab} & \multicolumn{{2}}{{r}}{{{fnum(c[k])}}} \\")
    L += [r"\bottomrule", r"\end{tabular}", r"\end{table}", ""]
    return "\n".join(L)


# ---------------------------------------------------------------- numbers.md
def numbers_md(d, attacks, others, src, sens, ssrc, cost, csrc):
    out = ["# Numbers for the results text (generated by code/make_tables.py; do not edit)", ""]
    if d is not None:
        meta, n0 = d["_meta"], d["N0"]
        out += [f"## Evaluation ({src})", "",
                f"- runs per scenario: {', '.join(sorted({str(d[n]['runs']) for n in attacks + others}))}; "
                f"{seeds_text(meta['seeds'])}; {fint(meta['stores'])} stores x {fval(meta['hours'])} h; "
                f"warm-up {fnum(meta['warmup_h'])} h  [_meta]", ""]
        sh = n0["store_hours"]
        out += ["### False alarms on normal runs (N0)", "",
                f"- normal runs: {fint(n0['runs'])}; store-hours after warm-up: {fint(sh)}  [N0.runs, N0.store_hours]",
                f"- alarm records after warm-up, all rules and classes: {fint(n0['alarms'])}  [N0.alarms]",
                f"- by rule: {json.dumps(n0['by_rule']) if n0['by_rule'] else 'none'}  [N0.by_rule]"]
        check(sum(n0["by_rule"].values()) == n0["alarms"], "N0.by_rule does not sum to N0.alarms")
        groups = [("any rule", lambda r: True)] + [(f"class {c}", lambda r, c=c: CLASS(r) == c)
                                                   for c in ("policy", "physical", "evidence")] + \
                 [(f"stack {s}", p) for s, p in STACKS.items()]
        for g, p in groups:
            k = sum(v for r, v in n0["by_rule"].items() if p(r))
            ub = poisson_upper95(k)
            how = "rule of three, 3" if k == 0 else f"exact Poisson, {ub:.4f}"
            out.append(f"- {g}: {fint(k)} in {fint(sh)} store-hours; 95 % upper bound ({how} / {fint(sh)}) = "
                       f"{ub / sh:.6f} per store-hour (one per {sh / ub:,.1f} store-hours)")
        out += ["- note: counts are alarm records, not episodes; the evidence status adds one record per store-minute.",
                ""]
        for n in attacks:
            row = d[n]
            out += [f"### {n} (attack, {fint(row['runs'])} runs)", "",
                    f"- deadline (min): {', '.join(fnum(v) for v in row['deadline_min'])}  [{n}.deadline_min]",
                    f"- first rule of the full hierarchy per attacked store: {first_rules(row['first_rule_counts'])}"
                    f"  [{n}.first_rule_counts]",
                    f"- full, median local (gateway) delay (min): {fnum(row['full_local_det_min_median'])}"
                    f"  [{n}.full_local_det_min_median]",
                    f"- alarm classes after start: {json.dumps(row['alarm_classes_after_start'])}; rules after start: "
                    f"{', '.join(row['rules_after_start']) or 'none'}", ""]
            for s in STACKS:
                x = row[s]
                med = fnum(median_dec(x["margins"])) if x["margins"] else "none"
                out.append(
                    f"- {s}: detected {kn(x['detected'], x['store_attacks'])} stores; median delay "
                    f"{fnum(x['det_min_median'])}, max {fnum(x['det_min_max'])} min; within deadline "
                    f"{kn(x['within_deadline'], x['store_attacks'])}; violation at or before alarm "
                    f"{kn(x['violation_at_or_before_alarm'], x['harmed_stores'])} (never detected "
                    f"{fint(x['violated_never_detected'])}); margin min {fnum(x['margin_min_min'])}, median {med} "
                    f"over {fint(len(x['margins']))} harmed stores with an alarm  [{n}.{s}]")
            out.append("")
        out += ["### Scenarios without a harmful action", ""]
        for n in others:
            row = d[n]
            out.append(f"- {n} ({fint(row['runs'])} runs): alarm classes after start "
                       f"{json.dumps(row['alarm_classes_after_start'])}; rules {', '.join(row['rules_after_start']) or 'none'}; "
                       f"first alarm {fnum(row['first_after_start_min'])} min after the start  [{n}]")
        out.append("")
    if sens is not None:
        out += [f"## Observer robustness ({ssrc})", ""]
        for c, r in sens.items():
            out.append(f"- {c}: " + "; ".join(f"{k} {r[k] if isinstance(r[k], str) else fnum(r[k]) if isinstance(r[k], float) else fint(r[k]) if r[k] is not None else 'none'}"
                                             for k in SENS_KEYS) + f"  [{c}]")
        out.append("")
    if cost is not None:
        out += [f"## Traffic and cost ({csrc})", ""]
        for run in ("normal", "A1"):
            out.append(f"- {run}: " + "; ".join(f"{k} {fnum(cost[run][k]) if k == 'reduction_factor' else fint(cost[run][k])}"
                                               for k in TRAFFIC_KEYS) + f"  [{run}]")
        out.append(f"- meter_bytes_per_store_hour {fint(cost['meter_bytes_per_store_hour'])}")
        out.append("- cost: " + "; ".join(f"{k} {fnum(cost['cost'][k])}" for k in COST_KEYS) + "  [cost]")
        out.append("")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--summary", default=str(RES / "eval_summary.json"))
    ap.add_argument("--sens", default=str(RES / "sens_observer.json"))
    ap.add_argument("--cost", default=str(RES / "cost_traffic.json"))
    ap.add_argument("--out", default=str(RES / "tables"))
    ap.add_argument("--stacks", nargs="+", metavar="STACK",
                    help="detection columns of tab_detection (keys of evaluate.STACKS); default: "
                         + ", ".join(k for k, _ in DET_COLS))
    ap.add_argument("--only", nargs="+", choices=["detection", "robustness", "cost"],
                    default=["detection", "robustness", "cost"])
    a = ap.parse_args()
    out = Path(a.out)
    d = attacks = others = sens = cost = None
    files = {}
    if "detection" in a.only:
        d, attacks, others = load_summary(a.summary)
        cols = DET_COLS
        if a.stacks:
            bad = [k for k in a.stacks if k not in HEAD]
            check(not bad, f"--stacks: unknown or non-detection stacks {bad}")
            cols = [(k, HEAD[k]) for k in a.stacks]
        _det = tab_detection(d, attacks, rel(a.summary), cols)
        _i = _det.index("\\begin{table}[tbp]")
        files["tab_detection.tex"] = _det[:_i]
        files["tab_outcome.tex"] = _det[_i:]
        files["tab_allstacks.tex"] = tab_allstacks(d, attacks, rel(a.summary))
    if "robustness" in a.only:
        sens = load_sens(a.sens)
        files["tab_robustness.tex"] = tab_robustness(sens, rel(a.sens))
    if "cost" in a.only:
        cost = load_cost(a.cost)
        files["tab_cost.tex"] = tab_cost(cost, rel(a.cost))
    files["numbers.md"] = numbers_md(d, attacks, others, rel(a.summary), sens, rel(a.sens), cost, rel(a.cost))
    out.mkdir(parents=True, exist_ok=True)   # only after every input has passed its checks
    for name, txt in files.items():
        (out / name).write_text(txt)
        print("wrote", out / name)


if __name__ == "__main__":
    main()

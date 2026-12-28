"""Within-case spread of the mean air temperature over the sensor positions of Monge Brenes et al. (Mendeley Data vdt2n9sygc,
CC BY 4.0, one summary row per position; the file has no time series). -> ../results/monge_positions.json
  python monge_positions.py <retail data FC.xlsx>"""
import html, json, re, statistics as st, sys, zipfile
from collections import defaultdict
from pathlib import Path
z = zipfile.ZipFile(sys.argv[1]); X = z.read("xl/worksheets/sheet1.xml").decode()
SS = [html.unescape("".join(re.findall(r"<t[^>]*>([^<]*)", x))) for x in re.findall(r"<si>(.*?)</si>", z.read("xl/sharedStrings.xml").decode(), re.S)]
rows = []
for r in re.findall(r"<row [^>]*>(.*?)</row>", X, re.S):
    d = {}
    for a, b in re.findall(r"<c ([^>]*?)(?:/>|>(.*?)</c>)", r, re.S):
        v = re.search(r"<v>([^<]*)</v>", b or "")
        if v: d[re.search(r'r="([A-Z]+)', a)[1]] = SS[int(v[1])] if 't="s"' in a else float(v[1])
    rows.append(d)
H = rows[0]; R = [{H[k]: v for k, v in d.items()} for d in rows[1:]]
G, key, blk = {}, None, -1; dup = 0  # one block per monitored case and period: a new block starts when the case changes or a position repeats
for r in R:
    k = (r["RETAILER"], str(r["CASE"]), r["DOORS"].strip().upper()); p = r["POSITION"].strip()
    if k != key or p in G[(*k, blk)]: blk += 1; key = k; G[(*k, blk)] = {}
    if "MEANTEMP" in r: G[(*k, blk)][p] = (r["MEANTEMP"], r.get("MEDIANTEMP"))
q = lambda L: dict(n=len(L), min=round(min(L), 2), median=round(st.median(L), 2), max=round(max(L), 2))
out = dict(rows=len(R), cases=len(G))
for name, sel in (("no doors", "NO"), ("doors", "YES"), ("all", None), ("doors, without Retailer 4", "YES4")):
    K = [k for k in G if sel is None or k[2] == sel or (sel == "YES4" and k[2] == "YES" and k[0] != "Retailer 4")]
    if not K: continue
    s = [max(v[0] for v in G[k].values()) - min(v[0] for v in G[k].values()) for k in K if len(G[k]) >= 5]
    m = [max(v[1] for v in G[k].values()) - min(v[1] for v in G[k].values()) for k in K if len(G[k]) >= 5]
    n = [abs(G[k][a][0] - G[k][b][0]) for k in K for a, b in (("TF", "TB"), ("MF", "MB"), ("BF", "BB")) if a in G[k] and b in G[k]]
    c = [st.mean(v[0] for v in G[k].values()) for k in K]
    out[name] = dict(spread_mean=q(s), spread_median=q(m), above_1=sum(x > 1 for x in s), above_3=sum(x > 3 for x in s), front_back=q(n), case_mean=q(c), positions=sorted({len(G[k]) for k in K}))
Path(__file__).resolve().parent.parent.joinpath("results/monge_positions.json").write_text(json.dumps(out, indent=1)); print(json.dumps(out))
print(sorted({r["DOORS"] for r in R}), sorted({(k[0]) for k in G}))

"""Thresholds of D2, O2 and O2R from normal operation of one site.
COLDCHAIN_INSTALL=I2 python calib_site.py <condition> [--disturb moderate] -> ../results/calib_<condition>.json"""
import json, sys
from concurrent.futures import ProcessPoolExecutor
import evaluate as E, observer as O, rt6_d2 as G, sim_store as S

DS = (0, 0.1, 0.2, 0.3, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 4.0)
KR = (0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.25, 1.5, 2.0, 3.0)
KRR = (0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.5)
SEEDS = (21, 22, 23, 24, 25)


def peak(seq, k):
    """largest CUSUM after the warm-up; seq = [(ts, r)] with r > 0 for missing cooling, gated blocks left out"""
    g = m = 0.0
    for ts, r in seq:
        g = max(0.0, g + r - k)
        if ts >= E.WARMUP: m = max(m, g)
    return m


def one(a):
    seed, dist = a
    ev, _tr, meta = S.run(E.N_STORES, 30, seed=seed, plant_kw=dict(disturb=dist) if dist else None)
    grid = G.grid_all(ev, 30 * 3600, meta, [G.key(10, d) for d in DS])
    rack, U, R = [], {}, {}
    for v in O.run_observer(ev, meta, rack=rack):
        if v["ts"] % O.BLOCK == 0 and v["residual"] != 0.0: U.setdefault((v["store"], v["unit"]), []).append((v["ts"], -v["residual"]))
    for x in rack: R.setdefault((x["store"], x["rack"]), []).append((x["ts"], x["residual"]))
    return dict(d2={d: sum(t >= E.WARMUP for g in grid.values() for t in g.get(G.key(10, d), [])) for d in DS},
                kr={k: max(peak(s, k) for s in U.values()) for k in KR}, krr={k: max(peak(s, k) for s in R.values()) for k in KRR},
                n=(len(U), len(R)))


def main():
    name = sys.argv[1]; dist = sys.argv[3] if len(sys.argv) > 3 else None
    with ProcessPoolExecutor(3) as ex: rows = list(ex.map(one, [(s, dist) for s in SEEDS]))
    d2 = {d: sum(r["d2"][d] for r in rows) for d in DS}
    kr = {k: round(max(r["kr"][k] for r in rows), 3) for k in KR}; krr = {k: round(max(r["krr"][k] for r in rows), 3) for k in KRR}
    pick = lambda t, ok: next((k for k in t if ok(t[k])), None)
    c = dict(d=pick(d2, lambda x: x == 0), k_r=pick(kr, lambda x: x < 0.1), k_rr=pick(krr, lambda x: x < 0.1))
    out = dict(condition=name, seeds=SEEDS, disturb=dist, chosen=c, none_qualified=[k for k, v in c.items() if v is None],
               d2_alarms=d2, k_r_max_cusum=kr, k_rr_max_cusum=krr, sequences=rows[0]["n"])
    for k, g in (("d", DS), ("k_r", KR), ("k_rr", KRR)):
        if c[k] is None: c[k] = g[-1]
    (E.RES / f"calib_{name}.json").write_text(json.dumps(out, indent=1)); print(json.dumps(out))


if __name__ == "__main__": main()

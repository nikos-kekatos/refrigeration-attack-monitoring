"""Evidence-completeness status per store (layer 3): from the device monitors'
D5 (silent unit) episodes, each store is, at each minute,
  sound (no unit silent), degraded (at most 25 % of units silent), incomplete (more than 25 %),
  unavailable (all units silent).
A denial-of-view attack (A4) therefore shows as a status change, not as an all-clear."""


def status(l1, units_per_store, t):
    silent = {}
    for name, eps in l1.items():
        s = name.split("/")[0]
        if any(a <= t <= b + 60 for a, b in eps.get("D5", [])):
            silent[s] = silent.get(s, 0) + 1
    out = {}
    for s, n in units_per_store.items():
        k = silent.get(s, 0)
        out[s] = "sound" if k == 0 else "unavailable" if k == n else "degraded" if k <= 0.25 * n else "incomplete"
    return out

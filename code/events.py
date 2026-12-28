"""Event schema for the cold-chain case study (work package 2).

One JSON object per line. Two raw event kinds, produced by the plant simulator, by the Sun et al. data
loader and by the attack injector, and read by every monitor layer:

  telemetry  {"ts": int s, "store": str, "unit": str, "kind": "tel",
              "t_air": C, "t_ret": C | null, "setpoint": C | null, "cool_on": 0 | 1 | null,
              "power_kw": float | null, "mode": "run" | "defrost" | null}
  command    {"ts": int s, "store": str, "unit": str, "kind": "cmd",
              "cmd": "setpoint" | "mode", "value": float | str, "session": str | null, "src": str}
  session    {"ts": int s, "store": str, "kind": "session", "session": str, "user": str, "event": "open" | "close"}

null means the source does not provide the field (for example, the Sun et al. data has no setpoint
column and no valve signal). Missing telemetry rows are a monitoring condition (silent unit), not an error.

Output formats for the monitors:
  * RTLola (device layer): one CSV per unit, columns time,t_air,setpoint,cool_on,defrost,power_kw.
  * MonPoly (store and fleet layers): log lines with dfr/setcmd/modecmd/sopen/sclose atoms,
    signature in specs/coldchain.sig.
"""
import json

SIGNATURE_FILE = "specs/coldchain.sig"  # dfr, setcmd, modecmd, sopen, sclose


def tel(ts, store, unit, t_air, t_ret=None, setpoint=None, cool_on=None, power_kw=None, mode=None):
    return {"ts": int(ts), "store": store, "unit": unit, "kind": "tel", "t_air": t_air, "t_ret": t_ret,
            "setpoint": setpoint, "cool_on": cool_on, "power_kw": power_kw, "mode": mode}


def cmd(ts, store, unit, name, value, session=None, src="unknown"):
    return {"ts": int(ts), "store": store, "unit": unit, "kind": "cmd", "cmd": name, "value": value,
            "session": session, "src": src}


def session(ts, store, sid, user, event):
    return {"ts": int(ts), "store": store, "kind": "session", "session": sid, "user": user, "event": event}


def _q(s):
    return '"%s"' % s


def monpoly_atoms(e):
    """MonPoly atoms for one event (signature specs/coldchain.sig)."""
    if e["kind"] == "tel":
        return ["dfr(%s, %s)" % (_q(e["store"]), _q(e["unit"]))] if e.get("mode") == "defrost" else []
    if e["kind"] == "cmd":
        sess, src = _q(e["session"] or "none"), _q(e["src"])
        if e["cmd"] == "setpoint":
            kind = e["unit"][:2] if e["unit"][:2] in ("dc", "fr") else "all"
            return ["setcmd(%s, %s, %s, %.3f, %s, %s)" % (_q(e["store"]), _q(e["unit"]), _q(kind), float(e["value"]), sess, src)]
        if e["cmd"] == "param":
            par, v = e["value"]
            return ["parcmd(%s, %s, %s, %.3f, %s, %s)" % (_q(e["store"]), _q(e["unit"]), _q(par), float(v), sess, src)]
        return ["modecmd(%s, %s, %s, %s, %s)" % (_q(e["store"]), _q(e["unit"]), _q(e["value"]), sess, src)]
    if e["kind"] == "session":
        if e["event"] == "open":
            return ["sopen(%s, %s, %s)" % (_q(e["store"]), _q(e["session"]), _q(e["user"]))]
        return ["sclose(%s, %s)" % (_q(e["store"]), _q(e["session"]))]
    return []


def to_monpoly(events):
    """Group events by timestamp into MonPoly log lines; time points without atoms are kept every 60 s
    so that bounded past operators advance."""
    out, cur, buf = [], None, []
    for e in events:
        if e["ts"] != cur:
            if cur is not None and (buf or cur % 60 == 0):
                out.append("@%d %s" % (cur, " ".join(buf)))
            cur, buf = e["ts"], []
        buf += monpoly_atoms(e)
    if cur is not None:
        out.append("@%d %s" % (cur, " ".join(buf)))
    return out


def to_rtlola_csv(events, store, unit, sched=None):
    """sched: (offset, period, duration) of the unit's configured defrost schedule (s); the column is 1 inside a
    scheduled window widened by 60 s, as observer.UnitObserver.scheduled."""
    rows = ["time,t_air,setpoint,cool_on,defrost,sched"]
    def sch(ts):
        if sched is None:
            return 0
        off, per, dur = sched
        ph = (ts - off) % per
        return int(ph < dur + 60 or ph > per - 60)
    f = lambda v: "#" if v is None else ("%.4f" % v if isinstance(v, float) else str(v))
    for e in events:
        if e["kind"] == "tel" and e["store"] == store and e["unit"] == unit:
            d = None if e.get("mode") is None else (1 if e["mode"] == "defrost" else 0)
            rows.append(",".join([str(e["ts"]), f(e["t_air"]), f(e["setpoint"]), f(e["cool_on"]), f(d), str(sch(e["ts"]))]))
    return rows


def write_jsonl(path, events):
    with open(path, "w") as fh:
        for e in events:
            fh.write(json.dumps(e) + "\n")


def read_jsonl(path):
    with open(path) as fh:
        return [json.loads(l) for l in fh]

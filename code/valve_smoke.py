"""option group 7: seed-1 smoke test. Device rules D1-D5 on the falsified units of the base and valve-fabricated scenarios (lists rule@minutes after the attack); replay_raw = replay without the 9-min cut; nominal-check compares the default event stream with sim_store_before_rev7. Output saved in results/valve_smoke_seed1.txt."""
import sys, json, hashlib; sys.path.insert(0,'.')
from concurrent.futures import ProcessPoolExecutor
import sim_store as S, attacks as A, evaluate as E
def h(ev): return hashlib.md5(json.dumps(ev,sort_keys=True).encode()).hexdigest()
def one(name):
    if name=="nominal-check":
        import sim_store_before_rev7 as S0
        a=S.run(6,30,seed=1)[0]; b=S0.run(6,30,seed=1)[0]
        return name, {"identical": h(a)==h(b), "n": len(a)}
    if name.endswith("_raw"):
        base=name[:-4]; sc=[dict(e, value="replay_raw") if e.get("cmd")=="valve_report" else e for e in A.SCENARIOS[base](6)]
    else:
        sc=A.SCENARIOS[name](6)
    tgt={(e["store"],e["unit"]) for e in sc if e.get("cmd")=="falsify"}
    ev,tr,meta=S.run(6,30,seed=1,script=sc)
    _,res=E.l1_alarms(ev,30*3600,meta)
    out={}
    for (s,u) in sorted(tgt):
        for rule,L in res.get(f"{s}/{u}",{}).items():
            for a,b in L:
                if b>=A.T_ATT-1200:
                    out.setdefault(rule,[]).append(f"{s}/{u}@{(a-A.T_ATT)/60:.1f}")
    # also D-rules on the attacked stores, any unit, after start
    return name, out
if __name__=="__main__":
    names=["nominal-check","A3n1","A3p","A3pR","A3n1v","A3pv","A3pRv","A3n1vt","A3pvt","A3pRvt","A3n1v_raw","A3pv_raw","A3pRv_raw"]
    with ProcessPoolExecutor(4) as ex:
        for n,o in ex.map(one,names): print(n, json.dumps(o))

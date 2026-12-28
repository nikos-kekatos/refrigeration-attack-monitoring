"""Relative variation of the expected load and of the metered power of the freezing-room rack in the calibration window.  COLDCHAIN_INSTALL=I4 python rack_load_check.py I4"""
import sys
import json,numpy as np,observer as O,evaluate as E,sim_store as S
store=[]
f0=O.rack_residual
def f(obs,meters,meta,ambient=None):
    for s in meta["stores"]:
        us=[o for (ss,u),o in obs.items() if ss==s and o.kind=="fr"]
        bs=[b for b in us[0].blocks if O.CAL[0]<=b<O.CAL[1] and all(b in o.blocks for o in us)]
        D=np.array([sum(o.blocks[b][0] for o in us) for b in bs]); P=np.array([np.mean(meters[(s,"lt")][b]) for b in bs])
        store.append((s,round(float(D.std()/D.mean()),3),round(float(P.std()/P.mean()),3)))
    return f0(obs,meters,meta,ambient)
O.rack_residual=f
for sd in (3,21):
    ev,_t,meta=S.run(E.N_STORES,13,seed=sd); O.run_observer(ev,meta,rack=[])
import pathlib; n=sys.argv[1]; pathlib.Path(f"../results/rack_load_{n}.json").write_text(json.dumps(store)); print(store)

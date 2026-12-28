"""option group 7: reported valve and temperature of the first case to fire D2 in A3n, seed 1, store s001,
from 20 min before the attack to 2 min after the first D2 trigger. Writes results/d2_window_A3n.csv.
  cd code; .venv/bin/python d2_window.py
"""
import sys, json, csv; sys.path.insert(0,'.')
import numpy as np, sim_store as S, attacks as A, evaluate as E, run_l1
T=A.T_ATT
ev,tr,meta=S.run(6,30,seed=1,script=A.a3n(6))
sch={tuple(n.split("/")):(meta["df_offset"][i],meta["df_period"][i],meta["df_dur"][i]) for i,n in enumerate(meta["units"])}
first={}
for u in A.CASES:
    eps=run_l1.run_unit(ev,"s001",u,end=30*3600,sched=sch[("s001",u)])
    d=[a for a,b in eps.get("D2",[]) if a>=T-600]
    allr={r:[round((a-T)/60,1) for a,b in L if b>=T-600] for r,L in eps.items()}
    print(u, allr)
    if d: first[u]=d[0]
u=min(first,key=first.get); print("first D2 unit",u,(first[u]-T)/60)
i=meta["units"].index(f"s001/{u}")
off,per,dur=sch[("s001",u)]
rows=[e for e in ev if e["kind"]=="tel" and e["store"]=="s001" and e["unit"]==u and T-1200<=e["ts"]<=first[u]+120]
ta=np.array(tr["t_air"])[:,i]
w=csv.writer(open("../results/d2_window_A3n.csv","w"))
w.writerow(["seed","store","unit","t_rel_min","reported_t_air","reported_cool_on","reported_mode","sched_window","true_t_air_minute","plant_valve","D2_trigger"])
for e in rows:
    ph=(e["ts"]-off)%per; sc=int(ph<dur+60 or ph>per-60)
    true=ta[e["ts"]//60-1] if e["ts"]%60==0 else ""
    plant = e["cool_on"] if e["ts"]<=T else 0
    w.writerow([1,"s001",u,round((e["ts"]-T)/60,3),e["t_air"],e["cool_on"],e["mode"],sc,true,plant,int(e["ts"]==int(first[u]))])
print(len(rows))

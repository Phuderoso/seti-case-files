#!/usr/bin/env python3
"""Controle 2 (Adendo 1 item 6): enumeracao exaustiva das C(6,3)=20 rotulagens ON/OFF. Seed mestre 20261209 define a ordem de execucao."""
import sys, os, itertools, random, subprocess, re, json
sig=sys.argv[1]; d=f'runs/{sig}_snr10'
dats=[l.strip() for l in open(f'{d}/dats.lst')]; h5s=[l.strip() for l in open(f'{d}/h5s.lst')]
combos=list(itertools.combinations(range(6),3)); random.Random(20261209).shuffle(combos)
res=[]
for c in combos:
    on=list(c); off=[i for i in range(6) if i not in c]
    order=[x for pair in zip(on,off) for x in pair]
    os.makedirs(f'{d}/perm',exist_ok=True)
    open(f'{d}/perm/dats.lst','w').write('\n'.join(dats[i] for i in order)+'\n')
    open(f'{d}/perm/h5s.lst','w').write('\n'.join(h5s[i] for i in order)+'\n')
    code=("from turbo_seti.find_event.find_event_pipeline import find_event_pipeline;"
          "find_event_pipeline('perm/dats.lst','perm/h5s.lst',check_zero_drift=False,filter_threshold=3,number_in_cadence=6,on_source_complex_cadence=False,saving=False,user_validation=False,sortby_tstart=False)")
    out=subprocess.run(['../../.venv/bin/python','-c',code],cwd=d,capture_output=True,text=True)
    txt=out.stdout+out.stderr
    m=re.search(r'Found a total of (\d+) events',txt)
    n=int(m.group(1)) if m else 0
    true = sorted(on)==[0,2,4]
    res.append(dict(on=on,true_labeling=true,events=n)); print(on,'TRUE' if true else '',n,flush=True)
json.dump(res,open(f'{d}/perm_results.json','w'),indent=1)
print('labelings com >=1 evento:',sum(r['events']>0 for r in res),'de',len(res))

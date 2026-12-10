#!/usr/bin/env python3
"""Adendo 7 item 6b: regra de continuidade com deriva local. Uso: continuity_rule.py out.json FTAB TOL_A main_snr5_dir [neighbor_snr5_dirs...]
Sementes: hits SNR>=10 nos ON do cadence principal a +-TOL_A kHz de FTAB. Elos: hits SNR>=5. Dispara se a cadeia alcanca hit SNR>=10 em vizinho ou OFF proprio."""
import sys, json, h5py, os
out=sys.argv[1]; FTAB=float(sys.argv[2]); TOLA=float(sys.argv[3]); main=sys.argv[4]; nbs=sys.argv[5:]
scans=[]
def load(d,kind):
    h5s=[l.strip() for l in open(f'{d}/h5s.lst')]; dats=[l.strip() for l in open(f'{d}/dats.lst')]
    on_src=h5py.File(h5s[0],'r')['data'].attrs['source_name']
    for h,dt in zip(h5s,dats):
        a=h5py.File(h,'r')['data'].attrs; role='ON' if a['source_name']==on_src else 'OFF'
        hits=[dict(drift=float(r[1]),snr=float(r[2]),f=float(r[3])) for r in (l.split() for l in open(dt) if l.strip() and not l.startswith('#'))]
        scans.append(dict(file=os.path.basename(h),kind=kind,role=role,t=float(a['tstart'])*86400,hits=hits,src=str(a['source_name'])))
load(main,'main')
for d in nbs: load(d,'neighbor')
scans.sort(key=lambda s:s['t'])
acc={}
for i,s in enumerate(scans):
    if s['kind']=='main' and s['role']=='ON':
        c=[h for h in s['hits'] if h['snr']>=10 and abs(h['f']-FTAB)*1e3<=TOLA]
        if c: acc[i]=max(c,key=lambda h:h['snr'])
seeds=dict(acc); changed=True
while changed:
    changed=False
    for i,s in enumerate(scans):
        if i in acc: continue
        near=[(abs(scans[j]['t']-s['t']),j) for j in acc]
        if not near: continue
        dtabs,j=min(near)
        if dtabs>1500: continue
        hv=acc[j]; dt=s['t']-scans[j]['t']; best=None
        for h in s['hits']:
            fp=hv['f']+0.5*(hv['drift']+h['drift'])*dt*1e-6
            if abs(h['f']-fp)*1e6<=2000 and abs(h['drift']-hv['drift'])<=0.05:
                r=abs(h['f']-fp)*1e6
                if best is None or r<best[0]: best=(r,h)
        if best: acc[i]=dict(best[1],resid_Hz=best[0],linked_from=scans[j]['file']); changed=True
chain=[dict(file=scans[i]['file'],kind=scans[i]['kind'],role=scans[i]['role'],src=scans[i]['src'],t_rel=scans[i]['t']-scans[min(seeds)]['t'] if seeds else None,**acc[i]) for i in sorted(acc)]
trig=[c for c in chain if c['snr']>=10 and (c['kind']=='neighbor' or c['role']=='OFF')]
json.dump(dict(n_seeds=len(seeds),chain=chain,trigger=trig,fires=bool(trig)),open(out,'w'),indent=1)
for c in chain: print(f"{c['file'][:32]:32s} {c['kind']:8s} {c['role']:3s} t={c['t_rel']:7.0f} f={c['f']:.6f} d={c['drift']:+.3f} SNR={c['snr']:.1f} resid={c.get('resid_Hz','seed')}")
print('seeds',len(seeds),'FIRES' if trig else 'nao dispara', [(t['file'][:28],round(t['snr'],1)) for t in trig])

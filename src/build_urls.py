#!/usr/bin/env python3
"""Monta URLs candidatas (6 scans por cadence) e faz HEAD (sem baixar dados). Saida: ../data/head_results.tsv"""
import csv, re, subprocess, concurrent.futures as cf
ON = {}  # session -> (dir, scan0)
for l in open('../data/api_files.tsv'):
    if l.startswith('#'): continue
    f=l.rstrip('\n').split('\t'); url=f[7]
    m=re.search(r'pipeline/(.+?)/holding/spliced_(.+?)_guppi_(\d+)_(\d+)_(.+?)_(\d{4})\.gpuspec',url)
    d,pre,mjd,sec,tgt,scan=m.groups()
    ON.setdefault(f[3],(d,pre,tgt,int(scan)))
cad = {}
rows=list(csv.reader(open('fine_cadences_formatted_updated_big.csv')))
for j,h in enumerate(rows[0]):
    col=[r[j].strip() for r in rows[1:]]
    if len(col)==6 and col[0]:
        m=re.search(r'GBT_(\d+_\d+)_',col[0]); 
        if m: cad[m.group(1)]=col
out=[]
def head(u):
    r=subprocess.run(['curl','-sI','-m','30',u],capture_output=True,text=True).stdout
    code=r.split('\n')[0].strip(); L=re.search(r'Content-Length: (\d+)',r); E=re.search(r'ETag: (\S+)',r); A='bytes' in r
    return code,(L.group(1) if L else ''),(E.group(1) if E else ''),A
jobs=[]
for sess,(d,pre,tgt,scan0) in ON.items():
    names=cad[sess]
    for i,p in enumerate(names):
        m=re.search(r'GBT_(\d+)_(\d+)_(.+?)_fine',p); mjd,sec,t=m.groups()
        u=f'https://bldata.berkeley.edu/pipeline/{d}/holding/spliced_{pre}_guppi_{mjd}_{sec}_{t}_{scan0+i:04d}.gpuspec.0000.h5'
        jobs.append((sess,i,'ON' if i%2==0 else 'OFF',t,u))
with cf.ThreadPoolExecutor(6) as ex:
    res=list(ex.map(lambda j:head(j[4]),jobs))
with open('../data/head_results.tsv','w') as f:
    f.write('session\tpos\trole\ttarget\thttp\tsize_bytes\tetag\taccept_ranges\turl\n')
    for j,r in zip(jobs,res):
        f.write('\t'.join([j[0],str(j[1]),j[2],j[3],r[0],r[1],r[2],str(r[3]),j[4]])+'\n')
print(open('../data/head_results.tsv').read())

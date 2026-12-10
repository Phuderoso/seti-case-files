#!/usr/bin/env python3
"""Crawler LEVE (so listagens HTML de diretorio) do bldata.berkeley.edu/pipeline. Profundidade <=3. Salva todos os links em ma_code/bldata_listing.tsv"""
import re,subprocess,concurrent.futures as cf
BASE='https://bldata.berkeley.edu/pipeline/'
def ls(u):
    s=subprocess.run(['curl','-s','-m','60',u],capture_output=True,text=True).stdout
    return [h for h in re.findall(r'href="([^"]+)"',s) if h not in('../','./')]
proj=ls(BASE); proj=[p.rstrip('/')+'/' for p in proj]
rows=[]; 
def walk(u,depth):
    out=[]
    for h in ls(u):
        if h.endswith('/'):
            if depth<2: out+=walk(u+h,depth+1)
        else: out.append(u+h)
    return out
with cf.ThreadPoolExecutor(8) as ex:
    res=list(ex.map(lambda p:walk(BASE+p,0),proj))
allf=[x for l in res for x in l]
open('ma_code/bldata_listing.tsv','w').write('\n'.join(allf)+'\n')
print(len(proj),'projetos',len(allf),'arquivos')

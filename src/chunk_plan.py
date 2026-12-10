#!/usr/bin/env python3
"""Para cada um dos 8 sinais (Tab.1 de Ma+2023) e cada um dos 6 arquivos do cadence, calcula quais chunks HDF5
(16 tempos x 1M canais) cobrem o snippet (+-2048 canais) e o tamanho COMPRIMIDO deles. So le metadados via HTTP range."""
import csv, json, h5py, hdf5plugin, fsspec, math
SIG = [  # id, alvo, freq MHz, MJD(paper), drift Hz/s, SNR  (Tabela 1, Ma et al. 2023)
 ('MLc1','HIP13402',1188.539231,57541.68902,'+1.11(25)',6.53),
 ('MLc2','HIP118212',1347.862244,57752.78580,'-0.44(7)',16.38),
 ('MLc3','HIP62207',1351.625410,57543.08647,'-0.05(10)',57.52),
 ('MLc4','HIP54677',1372.987594,57517.08789,'-0.11(3)',30.20),
 ('MLc5','HIP54677',1376.988694,57517.09628,'-0.11(2)',44.58),
 ('MLc6','HIP56802',1435.940307,57522.13197,'-0.18(4)',39.61),
 ('MLc7','HIP13402',1487.482046,57544.51645,'+0.10(2)',129.16),
 ('MLc8','HIP62207',1724.972561,57543.10165,'-0.126(10)',34.09)]
SESS={'MLc1':'57541_59531','MLc2':'57752_78580','MLc3':'57543_08647','MLc4':'57517_08789','MLc5':'57517_08789','MLc6':'57522_13197','MLc7':'57544_51645','MLc8':'57543_08647'}
import sys, concurrent.futures as cf
rows=list(csv.DictReader(open('data/head_results.tsv'),delimiter='\t'))
CH=1048576
def work(r):
    fs=fsspec.filesystem('http', block_size=2**20, skip_instance_cache=True)
    res=[]
    sigs=[s for s in SIG if SESS[s[0]]==r['session']]
    with fs.open(r['url'],'rb',cache_type='readahead') as f:
        h=h5py.File(f,'r'); d=h['data']
        fch1=d.attrs['fch1']; foff=d.attrs['foff']
        for sid,tgt,fmhz,mjd,dr,snr in sigs:
            idx=int(round((fmhz-fch1)/foff))
            chunks=sorted({(idx-2048)//CH,(idx+2048)//CH})
            tot=sum(d.id.get_chunk_info_by_coord((t,0,c*CH)).size for t in range(d.shape[0]) for c in chunks)
            res.append(dict(signal=sid,session=r['session'],pos=r['pos'],role=r['role'],target=r['target'],fch1=fch1,foff_hz=foff*1e6,nchans=d.shape[2],chan=idx,chunks=chunks,compressed_bytes=tot,url=r['url']))
            print(sid,r['session'],r['pos'],r['role'],r['target'],idx,chunks,tot,flush=True)
    return res
with cf.ThreadPoolExecutor(6) as ex:
    out=[x for l in ex.map(work,rows) for x in l]
json.dump(out,open('data/chunk_plan.json','w'),indent=1)
print('DONE')

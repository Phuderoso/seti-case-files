#!/usr/bin/env python3
"""Leitura parcial (HTTP Range) de HIP62207 sessao 57543_08647: chunks de MLc3 e MLc8, 6 arquivos.
1) read_direct_chunk (bytes comprimidos crus) -> sha256 por buffer -> grava em h5 local temporario (mesmo filtro)
2) decodifica via h5py, recorta janela de 65536 canais, grava snippet .h5 (blimpy-compativel)
3) apaga h5 temporario."""
import csv, json, hashlib, os, sys, h5py, hdf5plugin, fsspec, numpy as np, concurrent.futures as cf
CH=1048576; W=65536
rows=[r for r in csv.DictReader(open('data/head_results.tsv'),delimiter='\t') if r['session']=='57543_08647']
plan=[x for x in json.load(open('data/chunk_plan.json')) if x['session']=='57543_08647']
os.makedirs('data/raw_tmp',exist_ok=True); os.makedirs('snippets',exist_ok=True)
def work(r):
    pos=int(r['pos']); lines=[]; info=[]
    fs=fsspec.filesystem('http', block_size=2**20, skip_instance_cache=True)
    with fs.open(r['url'],'rb',cache_type='readahead') as f:
        h=h5py.File(f,'r'); d=h['data']
        attrs=dict(d.attrs); plist=d.id.get_create_plist()
        filt=[plist.get_filter(i) for i in range(plist.get_nfilters())]
        for x in [p for p in plan if int(p['pos'])==pos]:
            sid=x['signal']; c=x['chunks'][0]; idx=x['chan']
            tmp=f"data/raw_tmp/pos{pos}_{sid}_chunk{c}.h5"
            with h5py.File(tmp,'w') as o:
                fid,flags,opts,name=filt[0][0],filt[0][1],filt[0][2],filt[0][3]
                od=o.create_dataset('raw',shape=(16,1,CH),dtype='f4',chunks=(1,1,CH),**hdf5plugin.Bitshuffle(nelems=0,lz4=True))
                for t in range(16):
                    mask,buf=d.id.read_direct_chunk((t,0,c*CH))
                    sha=hashlib.sha256(buf).hexdigest()
                    lines.append(f"{sha}  rawchunk {r['url'].split('/')[-1]} t={t} chunk={c} bytes={len(buf)} mask={mask}")
                    od.id.write_direct_chunk((t,0,0),buf,filter_mask=mask)
            with h5py.File(tmp,'r') as i:
                a0=idx-c*CH-W//2
                data=i['raw'][:,:,a0:a0+W].astype('f4')
            fch1=float(attrs['fch1']); foff=float(attrs['foff'])
            out=f"snippets/{r['url'].split('guppi_')[1].split('.gpuspec')[0]}_{sid}.h5"
            with h5py.File(out,'w') as o:
                od=o.create_dataset('data',data=data)
                for k,v in attrs.items(): od.attrs[k]=v
                od.attrs['fch1']=fch1+(c*CH+a0)*foff
                od.attrs['nchans']=W
                od.attrs['source_name']=attrs['source_name']
                od.attrs['snippet_of']=r['url']; od.attrs['signal']=sid
            os.remove(tmp)
            info.append((out,float(data.min()),float(data.max())))
            print('ok',pos,sid,out,flush=True)
    return lines,info
with cf.ThreadPoolExecutor(3) as ex:
    res=list(ex.map(work,rows))
with open('data/raw_buffers.sha256','w') as f:
    for l,_ in res: f.write('\n'.join(l)+'\n')
print('DONE', sum(len(l) for l,_ in res),'buffers')

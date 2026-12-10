#!/usr/bin/env python3
"""Leitura parcial generica por HTTP Range. Uso: read_partial_generic.py jobs.json outdir shafile
jobs: [{url, f_mhz, label}] -> recorta janela de 65536 canais centrada em f_mhz; sha256 de cada buffer bruto (chunk comprimido);
buffers temporarios apagados apos extracao."""
import sys, json, hashlib, os, h5py, hdf5plugin, fsspec, concurrent.futures as cf
W=int(os.environ.get("W",65536))
jobs=json.load(open(sys.argv[1])); outdir=sys.argv[2]; shaf=sys.argv[3]
os.makedirs(outdir,exist_ok=True); os.makedirs('data/raw_tmp',exist_ok=True)
def work(j):
    fs=fsspec.filesystem('http', block_size=2**20, skip_instance_cache=True)
    lines=[]; tot=0
    with fs.open(j['url'],'rb',cache_type='readahead') as f:
        h=h5py.File(f,'r'); d=h['data']; attrs=dict(d.attrs); root=dict(h.attrs)
        CH=d.chunks[2]; nt=d.shape[0]
        fch1=float(attrs['fch1']); foff=float(attrs['foff'])
        idx=int(round((j['f_mhz']-fch1)/foff)); a=idx-W//2; b=a+W
        chunks=list(range(a//CH,(b-1)//CH+1))
        tmp=f"data/raw_tmp/{os.path.basename(j['url'])}.{j['label']}.h5"
        with h5py.File(tmp,'w') as o:
            od=o.create_dataset('raw',shape=(nt,1,len(chunks)*CH),dtype='f4',chunks=(1,1,CH),**hdf5plugin.Bitshuffle(nelems=0,cname='lz4'))
            for t in range(nt):
                for k,c in enumerate(chunks):
                    mask,buf=d.id.read_direct_chunk((t,0,c*CH)); tot+=len(buf)
                    lines.append(f"{hashlib.sha256(buf).hexdigest()}  rawchunk {os.path.basename(j['url'])} t={t} chunk={c} bytes={len(buf)} mask={mask}")
                    od.id.write_direct_chunk((t,0,k*CH),buf,filter_mask=mask)
        with h5py.File(tmp,'r') as i:
            off=a-chunks[0]*CH; data=i['raw'][:,:,off:off+W]
        os.remove(tmp)
        out=os.path.join(outdir,os.path.basename(j['url']).split('guppi_')[1].split('.')[0]+f"_{j['label']}.h5")
        with h5py.File(out,'w') as o:
            for k,v in root.items(): o.attrs[k]=v
            od=o.create_dataset('data',data=data)
            for k,v in attrs.items(): od.attrs[k]=v
            od.attrs['fch1']=fch1+a*foff; od.attrs['nchans']=W; od.attrs['snippet_of']=j['url']; od.attrs['signal']=j['label']
    print('ok',out,tot,flush=True)
    return lines,tot
with cf.ThreadPoolExecutor(3) as ex: res=list(ex.map(work,jobs))
with open(shaf,'a') as f:
    for l,_ in res: f.write('\n'.join(l)+'\n')
print('DONE bytes',sum(t for _,t in res))

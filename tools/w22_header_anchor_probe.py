#!/usr/bin/env python3
"""w22_header_anchor_probe.py — sonda separada para a W-22 (Voynich, baixo, classe U-5); plano interino da Kryptos.

Depois da rodada no Mac (fase 1 e canario com o codigo de bbe2df7d), compara, para os DOIS canarios do plano:
  - o cabecalho gravado pela fase 1: hdr_sha256 e hdr_len em runs/blc1/phase1_binding.json (por arquivo);
  - o cabecalho (primeiros hdr_len bytes) do arquivo-canario remontado <rawdir>/canary/<stem>.fil, cujo md5 do arquivo INTEIRO
    tem de bater com o md5 reconciliado (9e) e com o md5 do canary.json (md5_ok).
O md5 reconciliado vem de runs/blc1/md5_reconcile.tsv (status aceito*, md5_mac = md5_box), como no load_md5 do blc1_fetch; se essa
tabela nao estiver em runs/, usa a copia registrada no repositorio
data/blc1/phase1_actions_48485660934/runs/blc1/md5_reconcile.tsv, e so se o sha256 dela for o registrado no NOTES (6141347c...).
Assim a sessao dos canarios (blc03 2019-04-29) fica ancorada numa copia conferida por md5, mesmo contra um MITM ativo que troque
so a resposta "so cabecalho" da fase 1.

So LE arquivos locais: nao abre rede, nao importa src/blc1_fetch.py, nao escreve nada. Recusa symlink nos arquivos que le.
Saida: rc 0 se os dois canarios batem; rc 3 se algum difere, falta, ou o md5 nao confere (ou nao ha md5 reconciliado).
Limite: so ancora a sessao dos canarios; e uma conferencia a posteriori, nao um portao.
"""
import argparse, csv, hashlib, json, os, stat, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT_DEFAULT = os.path.dirname(HERE)
CANARY_ROLES = ('canario_GET_inteiro', 'canario_Range')


class Falha(Exception):
    pass


def check_not_symlink(path):
    try: st = os.lstat(path)
    except FileNotFoundError: raise Falha('ausente: %s' % path)
    if stat.S_ISLNK(st.st_mode): raise Falha('symlink recusado: %s' % path)
    if not stat.S_ISREG(st.st_mode): raise Falha('nao e arquivo comum: %s' % path)


def read_bytes(path):
    check_not_symlink(path)
    with open(path, 'rb') as f: return f.read()


def read_json(path):
    return json.loads(read_bytes(path).decode('utf-8'))


def read_plan(root):
    txt = read_bytes(os.path.join(root, 'data', 'blc1', 'blc1_fetch_plan.tsv')).decode('utf-8')
    return list(csv.DictReader((l for l in txt.splitlines() if not l.startswith('#')), delimiter='\t'))


RECONCILE_REGISTERED = 'data/blc1/phase1_actions_48485660934/runs/blc1/md5_reconcile.tsv'
RECONCILE_SHA256 = '6141347c5a6f4c6f6c4ac317f82941c88dbdf583a20d188ebc0d54bb3425e28a'   # NOTES, fase md5 local (box), 2026-12-09


def reconciled_md5(root):
    """{stem: md5} dos aceitos na reconciliacao 9e. Devolve (dict, fonte)."""
    p = os.path.join(root, 'runs', 'blc1', 'md5_reconcile.tsv'); src = p
    if not os.path.lexists(p):
        p = os.path.join(root, RECONCILE_REGISTERED); src = p + ' (copia registrada)'
        if hashlib.sha256(read_bytes(p)).hexdigest() != RECONCILE_SHA256: raise Falha('copia registrada da reconciliacao com sha256 diferente do NOTES')
    txt = read_bytes(p).decode('utf-8')
    out = {}
    for r in csv.DictReader(txt.splitlines(), delimiter='\t'):
        if (r.get('status') or '').startswith('aceito') and r.get('md5_mac') and r['md5_mac'] == r.get('md5_box'):
            out[r['stem']] = r['md5_mac'].lower()
    return out, src


def stem_of(row):
    return os.path.basename(row['url'])[:-4]


def sigproc_header_len(buf):
    """comprimento do cabecalho sigproc (ate depois de HEADER_END), lido so da estrutura; ValueError se ilegivel."""
    import struct
    def rd_str(p):
        if p + 4 > len(buf): raise ValueError('cabecalho truncado')
        (n,) = struct.unpack_from('<i', buf, p)
        if n < 1 or n > 80 or p + 4 + n > len(buf): raise ValueError('comprimento de palavra-chave invalido')
        return buf[p + 4:p + 4 + n].decode('ascii', 'replace'), p + 4 + n
    k, p = rd_str(0)
    if k != 'HEADER_START': raise ValueError('sem HEADER_START')
    ints = {'telescope_id', 'machine_id', 'data_type', 'barycentric', 'pulsarcentric', 'nbits', 'nsamples', 'nchans', 'nifs', 'nbeams', 'ibeam', 'npuls', 'signed'}   # = _INT do blc1_fetch
    dbls = {'az_start', 'za_start', 'src_raj', 'src_dej', 'tstart', 'tsamp', 'fch1', 'foff', 'fchannel', 'refdm', 'period'}   # = _DBL do blc1_fetch
    strs = {'rawdatafile', 'source_name'}
    while True:
        k, p = rd_str(p)
        if k == 'HEADER_END': return p
        if k in ints: p += 4
        elif k in dbls: p += 8
        elif k in strs: _, p = rd_str(p)
        else: raise ValueError('palavra-chave desconhecida: %r' % k)


def hashes_of(path):
    check_not_symlink(path)
    m5 = hashlib.md5(); sh_all = hashlib.sha256()
    with open(path, 'rb') as f:
        head = f.read(65536)
        m5.update(head); sh_all.update(head)
        while True:
            b = f.read(1 << 20)
            if not b: break
            m5.update(b); sh_all.update(b)
    return head, m5.hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser(description='sonda W-22: cabecalho da fase 1 vs cabecalho do canario remontado e conferido por md5 (so leitura local)')
    ap.add_argument('--root', default=ROOT_DEFAULT, help='raiz do repositorio (plano, runs/blc1)')
    ap.add_argument('--rawdir', default=None, help='pasta dos brutos (padrao: <root>/blc1_raw); os canarios ficam em <rawdir>/canary/')
    a = ap.parse_args(argv)
    rawdir = a.rawdir or os.path.join(a.root, 'blc1_raw')
    problems = []; lines = []
    try:
        plan = [r for r in read_plan(a.root) if r.get('role') in CANARY_ROLES]
        if len(plan) != 2: raise Falha('plano sem os 2 canarios (%d encontrados)' % len(plan))
        binding = read_json(os.path.join(a.root, 'runs', 'blc1', 'phase1_binding.json'))
        bfiles = binding.get('files') if isinstance(binding, dict) else None
        if not isinstance(bfiles, dict): raise Falha('phase1_binding.json sem os campos por arquivo (fase 1 anterior ao commit 15?)')
        canary = read_json(os.path.join(a.root, 'runs', 'blc1', 'canary.json'))
        cres = {e.get('stem'): e for e in (canary.get('results') or []) if isinstance(e, dict)} if isinstance(canary, dict) else {}
        md5s, msrc = reconciled_md5(a.root)
    except (Falha, ValueError, OSError) as ex:
        print('PARAR: %s' % ex); return 3
    print('md5 reconciliado (9e): %s' % msrc)
    for r in plan:
        stem = stem_of(r)
        try:
            bf = bfiles.get(stem)
            if not isinstance(bf, dict) or not bf.get('hdr_sha256') or not str(bf.get('hdr_len', '')).isdigit():
                raise Falha('%s: binding sem hdr_sha256/hdr_len' % stem)
            hlen = int(bf['hdr_len'])
            path = os.path.join(rawdir, 'canary', stem + '.fil')
            head, md5_file = hashes_of(path)
            md5_plan = md5s.get(stem, '')
            if len(md5_plan) != 32:
                raise Falha('%s: sem md5 reconciliado (9e) aceito' % stem)
            if md5_file != md5_plan: raise Falha('%s: md5 do arquivo remontado %s != md5 reconciliado %s' % (stem, md5_file, md5_plan))
            c = cres.get(stem)
            if c is not None and not (c.get('md5_ok') is True and str(c.get('md5', '')).lower() == md5_file):
                raise Falha('%s: canary.json nao confirma o md5 deste arquivo' % stem)
            try: hlen_file = sigproc_header_len(head)
            except ValueError as ex: raise Falha('%s: cabecalho do canario ilegivel (%s)' % (stem, ex))
            if hlen_file != hlen: raise Falha('%s: hdr_len do canario %d != fase 1 %d' % (stem, hlen_file, hlen))
            h_file = hashlib.sha256(head[:hlen]).hexdigest()
            if h_file != bf['hdr_sha256']:
                raise Falha('%s: cabecalho da fase 1 (%s...) != cabecalho do canario conferido por md5 (%s...): W-22, nada mais deve ser lido' % (stem, bf['hdr_sha256'][:12], h_file[:12]))
            lines.append('OK %s: cabecalho da fase 1 = cabecalho do canario remontado (hdr_len %d, sha256 %s...); md5 do arquivo confere com o 9e%s'
                         % (stem, hlen, h_file[:12], '' if c is not None else ' (canary.json sem entrada para este canario)'))
        except Falha as ex:
            problems.append(str(ex))
    for l in lines: print(l)
    for p in problems: print('PARAR: ' + p)
    if problems or len(lines) != 2:
        print('W-22: NAO ancorado (%d de 2 canarios ok)' % len(lines)); return 3
    print('W-22: os 2 canarios ancoram a sessao blc03 2019-04-29 (conferencia a posteriori; nao e portao)'); return 0


if __name__ == '__main__':
    sys.exit(main())

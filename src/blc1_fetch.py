#!/usr/bin/env python3
"""blc1_fetch.py - ferramenta de leitura de BLC1 (Adendos 9, 9b, 9c, 9d). Biblioteca padrao apenas (Python >= 3.8); roda no Mac da Firefly.

NENHUM dado e lido ao importar ou com --dry-run. A leitura de bytes ESPECTRAIS (fases canary e phase2) exige:
  (1) --audited; (2) NOTES.md com registros AUDITADO de Elyra Kryptos E de Elyra Voynich que citem o sha256 do PREREG.md COMPLETO atual (9d.7);
  (3) os shas de header_reference.tsv, blc1_fetch_plan.tsv e deste script registrados no NOTES.md ANTES (9d.3).
A fase phase1 le so HEAD e os bytes do cabecalho .fil (nenhum byte espectral) e exige so (3).

Fases (--phase):
  md5      lista de md5 do Archive por https, TLS valido, sem redirecionar (9c.1/9d.2); salva resposta bruta + sha256; compara com md5_api; PARAR se nao houver fonte https.
  canary   fase 0 (9c.2/9d.4): PROXCEN_S 12:58:19 por GET simples inteiro; J1644-4559_S 14:31:11 remontado so por Range (513 req de 262144 B contiguas, todas 206);
           os dois conferidos com o md5 https. Registra rota + horario; vale 48 h e so na mesma --route-label.
  phase1   HEAD de cada URL (status, Content-Length, Accept-Ranges), Range do cabecalho (precisa 206), parse SIGPROC, comparacao com header_reference.tsv, offsets das janelas.
  phase2   so com --audited: cada fatia por Range DUAS vezes (conexoes novas), sha256 iguais; guarda a fatia + sha256; aborta em qualquer divergencia.
  verify   (na caixa) recalcula o sha256 de tudo que esta nos logs e compara (9d.4).
  purge    apaga os buffers brutos (nunca os logs de integridade) com --reduction-done.
Qualquer falha das checagens => PARAR (exit 3), sem tentar contornar. Nunca usa -k / verificacao de TLS desligada. Nao imprime segredos.
"""
import argparse, csv, datetime, hashlib, http.client, json, os, re, shutil, socket, ssl, struct, sys, time, urllib.parse

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
CHUNK = 262144                    # 9d.4: tamanho de requisicao das fatias e do canario por Range (65536 canais x 4 B)
WIN_MAIN = 65536
F_BLC1 = 982.0026                 # MHz
MIN_FREE_GB = 15                  # Adendo 9 item 8a
CANARY_MAX_AGE_H = 48             # 9c.2
USER_AGENT = 'blc1_fetch/1.0 (seti-case-files; leitura por Range)'
MD5_URLS = {                      # 9d.2 (fixado no PREREG): https, sem seguir redirecionamento
    'blc03': 'https://seti.berkeley.edu/opendata/api/query-files?target=&telescopes=Parkes&time-start=58602&time-end=58608&freq-start=1020&freq-end=1030&limit=500',
    'blc01': 'https://seti.berkeley.edu/opendata/api/query-files?target=&telescopes=Parkes&time-start=58602&time-end=58608&freq-start=708&freq-end=716&limit=500',
    'blc02': 'https://seti.berkeley.edu/opendata/api/query-files?target=&telescopes=Parkes&time-start=58602&time-end=58608&freq-start=852&freq-end=860&limit=500',
}
CANARY_ROLES = {'canario_GET_inteiro': 'get', 'canario_Range': 'range'}
SKIP_ROLES = {'LACUNA'}
TOL = dict(abs_foff_Hz=(3.8147, 0.0001), tsamp_s=(16.777, 0.01), tstart_s=2.0, center_MHz=0.01)   # 9d.3

class Parar(Exception):
    """Regra de parada do pre-registro: nada mais e lido."""

def now_utc():
    return datetime.datetime.now(datetime.timezone.utc)

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()

# ---------------------------------------------------------------- plano / referencia
def read_tsv(path):
    with open(path, encoding='utf-8') as f:
        return list(csv.DictReader((l for l in f if not l.startswith('#')), delimiter='\t'))

def load_plan(root=None):
    root = root or ROOT
    return read_tsv(os.path.join(root, 'data', 'blc1', 'blc1_fetch_plan.tsv'))

def load_ref(root=None):
    root = root or ROOT
    return {(r['band'], r['utc_start']): r for r in read_tsv(os.path.join(root, 'data', 'blc1', 'header_reference.tsv'))}

def stem_of(row):
    return os.path.basename(row['url'])[:-4]

def parse_windows(s):
    out = []
    for part in s.split(';'):
        m = re.match(r'(\w+)=([0-9.]+)MHz/(\d+)ch$', part.strip())
        if m:
            out.append((m.group(1), float(m.group(2)), int(m.group(3))))
    return out

def readable_rows(plan, only=None):
    """linhas de arquivo lidas por fatias (nao canario, nao lacuna, existencia confirmada)."""
    rows = []
    for r in plan:
        if r['role'] in SKIP_ROLES or r['role'] in CANARY_ROLES or not r['url']:
            continue
        if r['url_status'].startswith('NAO_CONFIRMADA'):
            continue
        if only and r['role'] not in only:
            continue
        rows.append(r)
    return rows

# ---------------------------------------------------------------- SIGPROC
_INT = {'telescope_id', 'machine_id', 'data_type', 'barycentric', 'pulsarcentric', 'nbits', 'nsamples', 'nchans', 'nifs', 'nbeams', 'ibeam', 'npuls', 'signed'}
_DBL = {'az_start', 'za_start', 'src_raj', 'src_dej', 'tstart', 'tsamp', 'fch1', 'foff', 'fchannel', 'refdm', 'period'}
_STR = {'rawdatafile', 'source_name'}

def parse_sigproc(buf):
    """devolve (dict, comprimento_do_cabecalho). Levanta ValueError se HEADER_END nao estiver em buf."""
    def rd_str(p):
        if p + 4 > len(buf): raise ValueError('cabecalho truncado')
        (n,) = struct.unpack_from('<i', buf, p)
        if n < 1 or n > 80 or p + 4 + n > len(buf): raise ValueError('comprimento de palavra-chave invalido')
        return buf[p + 4:p + 4 + n].decode('ascii', 'replace'), p + 4 + n
    k, p = rd_str(0)
    if k != 'HEADER_START': raise ValueError('sem HEADER_START')
    h = {}
    while True:
        k, p = rd_str(p)
        if k == 'HEADER_END':
            return h, p
        if k in _INT:
            if p + 4 > len(buf): raise ValueError('truncado')
            (h[k],) = struct.unpack_from('<i', buf, p); p += 4
        elif k in _DBL:
            if p + 8 > len(buf): raise ValueError('truncado')
            (h[k],) = struct.unpack_from('<d', buf, p); p += 8
        elif k in _STR:
            h[k], p = rd_str(p)
        else:
            raise ValueError('palavra-chave desconhecida no cabecalho: %r' % k)

def build_sigproc(h):
    """so para testes sinteticos."""
    def s(x): b = x.encode('ascii'); return struct.pack('<i', len(b)) + b
    out = s('HEADER_START')
    for k, v in h.items():
        out += s(k)
        out += struct.pack('<i', v) if k in _INT else struct.pack('<d', v) if k in _DBL else s(v)
    return out + s('HEADER_END')

def compare_header(h, hlen, ref, expected_hlen):
    """9d.3: devolve lista de divergencias (vazia = ok)."""
    e = []
    if hlen != int(expected_hlen): e.append('hdr_len %d != %s' % (hlen, expected_hlen))
    for k, key in (('nchans', 'nchans_ref'), ('nbits', 'nbits_ref'), ('nifs', 'nifs_ref')):
        if h.get(k) != int(ref[key]): e.append('%s %r != %s' % (k, h.get(k), ref[key]))
    if 'foff' in h:
        a = abs(h['foff']) * 1e6
        if abs(a - TOL['abs_foff_Hz'][0]) > TOL['abs_foff_Hz'][1]: e.append('|foff| %.6f Hz fora de %.4f+-%.4f' % ((a,) + TOL['abs_foff_Hz']))
    else: e.append('sem foff')
    if 'tsamp' in h:
        if abs(h['tsamp'] - TOL['tsamp_s'][0]) > TOL['tsamp_s'][1]: e.append('tsamp %.6f fora de %.3f+-%.2f' % ((h['tsamp'],) + TOL['tsamp_s']))
    else: e.append('sem tsamp')
    if 'tstart' in h:
        d = abs(h['tstart'] - float(ref['tstart_mjd_ref'])) * 86400
        if d > TOL['tstart_s']: e.append('tstart difere %.1f s' % d)
    else: e.append('sem tstart')
    if all(k in h for k in ('fch1', 'foff', 'nchans')):
        c = h['fch1'] + h['foff'] * h['nchans'] / 2.0
        if abs(c - float(ref['center_freq_MHz_ref'])) > TOL['center_MHz']: e.append('centro %.6f MHz difere de %s' % (c, ref['center_freq_MHz_ref']))
    else: e.append('sem fch1/foff/nchans')
    return e

def window_offsets(h, hlen, fcen, nwin):
    """formula do plano: off(i)=HLEN+i*NCH*4+(CH_C-HALF)*4. Devolve dict com status."""
    nch = h['nchans']; bpc = h['nbits'] // 8 * h['nifs']
    ch_c = int(round((fcen - h['fch1']) / h['foff']))
    lo = ch_c - nwin // 2
    if lo < 0 or lo + nwin > nch:
        return dict(status='indeterminado_borda', ch_c=ch_c, lo=lo, nwin=nwin)
    return dict(status='ok', ch_c=ch_c, lo=lo, nwin=nwin, first=hlen + lo * bpc, stride=nch * bpc, length=nwin * bpc)

# ---------------------------------------------------------------- HTTP (um unico cliente para tudo)
class Net(object):
    def __init__(self, timeout=60, pause=0.0):
        self.timeout = timeout; self.pause = pause; self.requests = 0

    def _conn(self, u):
        p = urllib.parse.urlsplit(u)
        if p.scheme == 'https':
            c = http.client.HTTPSConnection(p.hostname, p.port or 443, timeout=self.timeout, context=ssl.create_default_context())  # verificacao ligada, sempre
        elif p.scheme == 'http':
            c = http.client.HTTPConnection(p.hostname, p.port or 80, timeout=self.timeout)
        else:
            raise Parar('esquema nao suportado: ' + p.scheme)
        path = p.path + ('?' + p.query if p.query else '')
        return c, path

    def request(self, method, url, rng=None):
        """conexao nova a cada chamada; nunca segue redirecionamento. Devolve (status, headers_dict_minusculo, corpo_bytes)."""
        if self.pause: time.sleep(self.pause)
        c, path = self._conn(url)
        hd = {'User-Agent': USER_AGENT, 'Accept-Encoding': 'identity', 'Connection': 'close'}
        if rng: hd['Range'] = 'bytes=%d-%d' % rng
        try:
            c.request(method, path, headers=hd)
            r = c.getresponse()
            body = r.read() if method != 'HEAD' else b''
            hdrs = {k.lower(): v for k, v in r.getheaders()}
            self.requests += 1
            return r.status, hdrs, body
        except ssl.SSLError as ex:
            raise Parar('erro TLS (sem fallback, sem -k): %s' % ex.__class__.__name__)
        except (OSError, http.client.HTTPException) as ex:
            raise Parar('falha de rede: %s' % ex.__class__.__name__)
        finally:
            c.close()

    def stream_get(self, url, sink):
        """GET simples inteiro (sem Range); sink(bytes) por bloco. Devolve (status, headers)."""
        c, path = self._conn(url)
        try:
            c.request('GET', path, headers={'User-Agent': USER_AGENT, 'Accept-Encoding': 'identity', 'Connection': 'close'})
            r = c.getresponse(); hdrs = {k.lower(): v for k, v in r.getheaders()}
            if r.status == 200:
                for b in iter(lambda: r.read(1 << 20), b''):
                    sink(b)
            self.requests += 1
            return r.status, hdrs
        except ssl.SSLError as ex:
            raise Parar('erro TLS: %s' % ex.__class__.__name__)
        except (OSError, http.client.HTTPException) as ex:
            raise Parar('falha de rede: %s' % ex.__class__.__name__)
        finally:
            c.close()

    def range_get(self, url, a, b):
        """exige 206, Content-Range 'bytes a-b/total' e corpo de b-a+1 bytes. Devolve (corpo, total)."""
        st, h, body = self.request('GET', url, rng=(a, b))
        if st != 206: raise Parar('Range %d-%d: status %d (esperado 206) em %s' % (a, b, st, url.rsplit('/', 1)[-1]))
        m = re.match(r'bytes (\d+)-(\d+)/(\d+|\*)$', h.get('content-range', ''))
        if not m or int(m.group(1)) != a or int(m.group(2)) != b: raise Parar('Content-Range inesperado: %r' % h.get('content-range'))
        if len(body) != b - a + 1: raise Parar('corpo com %d B, pedidos %d' % (len(body), b - a + 1))
        return body, (int(m.group(3)) if m.group(3).isdigit() else None)

# ---------------------------------------------------------------- portoes
def read_notes(root):
    p = os.path.join(root, 'NOTES.md')
    return open(p, encoding='utf-8').read() if os.path.exists(p) else ''

def check_registered(root, what=('data/blc1/header_reference.tsv', 'data/blc1/blc1_fetch_plan.tsv', 'src/blc1_fetch.py')):
    """9d.3 e Adendo 9: shas registrados no NOTES.md antes de qualquer leitura. Devolve lista de faltas."""
    notes = read_notes(root); falta = []
    for w in what:
        p = os.path.join(root, w)
        if not os.path.exists(p): falta.append(w + ' (inexistente)'); continue
        if sha256_file(p) not in notes: falta.append(w + ' (sha256 nao registrado em NOTES.md)')
    return falta

def audit_gate(root):
    """9d.7: AUDITADO de Kryptos E de Voynich citando o sha256 do PREREG.md completo atual. Devolve (ok, motivo)."""
    pre = sha256_file(os.path.join(root, 'PREREG.md'))
    found = {}
    for line in read_notes(root).splitlines():
        m = re.search(r'AUDITADO:\s*(?:Elyra\s+)?(Kryptos|Voynich)\b', line)
        if m and pre in line:
            found[m.group(1)] = True
    miss = [n for n in ('Kryptos', 'Voynich') if n not in found]
    if miss: return False, 'faltam registros AUDITADO (com o sha256 do PREREG.md completo %s...) de: %s' % (pre[:8], ', '.join(miss))
    return True, 'ok'

def need_spectral_gate(args, root):
    if not args.audited: raise Parar('leitura de bytes espectrais exige --audited')
    ok, why = audit_gate(root)
    if not ok: raise Parar('portao de auditoria fechado: ' + why)
    f = check_registered(root)
    if f: raise Parar('registro previo ausente: ' + '; '.join(f))

def free_gb(path):
    os.makedirs(path, exist_ok=True)
    return shutil.disk_usage(path).free / 1e9

def check_disk(path):
    g = free_gb(path)
    if g < MIN_FREE_GB: raise Parar('disco livre %.1f GB < %d GB (Adendo 9 item 8a); buffers brutos nao sao apagados automaticamente: use --phase purge' % (g, MIN_FREE_GB))

def log_append(path, line):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'a', encoding='utf-8') as f:     # logs de integridade: so append, nunca apagados
        f.write(line + '\n')

# ---------------------------------------------------------------- fase md5
def phase_md5(args, root, net):
    d = os.path.join(root, 'data', 'blc1', 'md5_https'); os.makedirs(d, exist_ok=True)
    plan = {r['url']: r for r in load_plan(root) if r['url']}
    files = {(r['date_utc'], r['time_utc'], r['target']): r for r in read_tsv(os.path.join(root, 'data', 'blc1', 'FILES_BLC1.tsv'))}
    got = {}
    for band, url in MD5_URLS.items():
        host = urllib.parse.urlsplit(url).hostname
        if not url.startswith('https://') and host not in ('127.0.0.1', 'localhost'):   # so loopback (testes) pode ser http
            raise Parar('9d.2: a fonte do md5 tem de ser https')
        st, h, body = net.request('GET', url)
        if st != 200:
            raise Parar('PARAR 9d.2: %s respondeu %d%s; nao existe fonte https utilizavel para o md5 (proibido usar http/WebFetch/transcricao)' %
                        (url.split('?')[0], st, (' -> ' + h.get('location', '')) if st in (301, 302, 303, 307, 308) else ''))
        raw = os.path.join(d, 'query_%s.json' % band)
        open(raw, 'wb').write(body)
        open(raw + '.sha256', 'w').write('%s  %s\n' % (hashlib.sha256(body).hexdigest(), os.path.basename(raw)))
        try: js = json.loads(body.decode('utf-8'), strict=False)
        except ValueError: raise Parar('resposta https de %s nao e JSON' % band)
        for e in js.get('data', []):
            got[e['url']] = e
    miss = [r['role'] for u, r in plan.items() if r['role'] in CANARY_ROLES and u not in got]
    if miss: raise Parar('PARAR 9d.2: resposta https sem os arquivos canario: ' + ','.join(miss))
    div = []
    with open(os.path.join(d, 'md5_https_map.tsv'), 'w', encoding='utf-8') as f:
        f.write('url\tmd5_https\tsize\tmd5_api_FILES_BLC1\tcompara\n')
        for u, e in sorted(got.items()):
            r = plan.get(u); ref = ''
            if r and r['band'] == 'blc03':
                k = (r['utc_start'][:10], r['utc_start'][11:19], r['target']); ref = files.get(k, {}).get('md5_api', '')
                ref = '' if ref in ('-', None) else ref
            st = 'sem_referencia' if not ref else ('ok' if ref == e['md5sum'] else 'DIVERGE')
            if st == 'DIVERGE': div.append(u)
            f.write('%s\t%s\t%s\t%s\t%s\n' % (u, e['md5sum'], e['size'], ref, st))
    if div: raise Parar('PARAR 9d.2: md5 https diverge do md5_api em %d arquivos (ex.: %s)' % (len(div), div[0].rsplit('/', 1)[-1]))
    print('md5: lista https obtida (%d entradas); respostas brutas + sha256 salvas em data/blc1/md5_https/. REGISTRE a URL e os sha256 no NOTES.md antes de qualquer leitura.' % len(got))

def load_md5(root):
    d = os.path.join(root, 'data', 'blc1', 'md5_https'); m = {}
    for band in MD5_URLS:
        raw = os.path.join(d, 'query_%s.json' % band)
        if not os.path.exists(raw): continue
        chk = open(raw + '.sha256').read().split()[0]
        if sha256_file(raw) != chk: raise Parar('resposta md5 bruta alterada: ' + raw)
        if chk not in read_notes(root): raise Parar('sha256 da resposta md5 de %s nao registrado em NOTES.md (9c.1/9d.2)' % band)
        for e in json.loads(open(raw, encoding='utf-8').read(), strict=False).get('data', []): m[e['url']] = e['md5sum']
    return m

# ---------------------------------------------------------------- fase canary (fase 0)
def phase_canary(args, root, net):
    need_spectral_gate(args, root)
    md5s = load_md5(root)
    plan = [r for r in load_plan(root) if r['role'] in CANARY_ROLES]
    out_dir = os.path.join(args.rawdir, 'canary'); check_disk(args.rawdir)
    res = dict(utc=now_utc().isoformat(), route_label=args.route_label, chunk=CHUNK, results=[], ok=False)
    for r in plan:
        url, size = r['url'], int(r['expected_size']); stem = stem_of(r)
        if url not in md5s: raise Parar('sem md5 https para ' + stem)
        path = os.path.join(out_dir, stem + '.fil'); os.makedirs(out_dir, exist_ok=True)
        logp = os.path.join(args.logdir, 'raw_buffers_blc1_canary_%s.sha256' % stem)
        md5 = hashlib.md5(); sh = hashlib.sha256(); nreq = 0; mode = CANARY_ROLES[r['role']]
        with open(path, 'wb') as f:
            if mode == 'get':
                def sink(b): f.write(b); md5.update(b); sh.update(b)
                st, hd = net.stream_get(url, sink); nreq = 1
                if st != 200: raise Parar('canario GET: status %d (esperado 200)' % st)
            else:
                a = 0
                while a < size:
                    b = min(a + CHUNK, size) - 1
                    body, total = net.range_get(url, a, b); nreq += 1
                    if total is not None and total != size: raise Parar('Content-Range total %s != %d' % (total, size))
                    f.write(body); md5.update(body); sh.update(body)
                    log_append(logp, '%s  chunk_%06d_%d-%d' % (hashlib.sha256(body).hexdigest(), nreq - 1, a, b))
                    a = b + 1
                exp_req = -(-size // CHUNK)
                if nreq != exp_req: raise Parar('canario Range: %d requisicoes != %d esperadas' % (nreq, exp_req))
        got = os.path.getsize(path)
        ok_md5 = md5.hexdigest() == md5s[url]
        log_append(logp, '%s  %s/%s.fil  bytes=%d requests=%d mode=%s' % (sh.hexdigest(), 'canary', stem, got, nreq, mode))
        res['results'].append(dict(stem=stem, mode=mode, bytes=got, requests=nreq, md5=md5.hexdigest(), md5_https=md5s[url], md5_ok=ok_md5, sha256=sh.hexdigest(), all_206=(mode == 'range')))
        if got != size or not ok_md5:
            os.makedirs(os.path.join(root, 'runs', 'blc1'), exist_ok=True)
            json.dump(res, open(os.path.join(root, 'runs', 'blc1', 'canary.json'), 'w'), indent=1)
            raise Parar('PARAR 9c.2: canario %s nao confere (tamanho %d/%d, md5 %s). Nada mais e lido.' % (stem, got, size, 'ok' if ok_md5 else 'DIFERENTE'))
    res['ok'] = True
    os.makedirs(os.path.join(root, 'runs', 'blc1'), exist_ok=True)
    json.dump(res, open(os.path.join(root, 'runs', 'blc1', 'canary.json'), 'w'), indent=1)
    print('canario OK (GET inteiro + Range remontado) em %s; valido por %d h na rota %r. Copie os dois arquivos canario e os logs para a caixa e rode --phase verify la.' % (res['utc'], CANARY_MAX_AGE_H, args.route_label))

def canary_valid(root, route_label):
    p = os.path.join(root, 'runs', 'blc1', 'canary.json')
    if not os.path.exists(p): raise Parar('canario (fase 0) nao executado')
    c = json.load(open(p))
    if not c.get('ok'): raise Parar('canario falhou')
    age = (now_utc() - datetime.datetime.fromisoformat(c['utc'])).total_seconds() / 3600
    if age > CANARY_MAX_AGE_H: raise Parar('canario com %.1f h (> %d h): repetir (9c.2)' % (age, CANARY_MAX_AGE_H))
    if c['route_label'] != route_label: raise Parar('rota diferente do canario (%r != %r): repetir (9c.2)' % (c['route_label'], route_label))
    return c

# ---------------------------------------------------------------- fase 1
P1_COLS = ['role', 'stem', 'status', 'head_status', 'content_length', 'cl_ok', 'accept_ranges', 'range206', 'hdr_len', 'nchans', 'nbits', 'nifs', 'tsamp', 'fch1', 'foff', 'tstart',
           'center_MHz', 'hdr_errors', 'windows(ch_c,lo,first_offset,stride,length)', 'n_int']

def phase1(args, root, net):
    falta = check_registered(root)
    if falta: raise Parar('registro previo ausente: ' + '; '.join(falta))
    plan = load_plan(root); ref = load_ref(root)
    rows = readable_rows(plan, args.only) + [r for r in plan if r['role'] in CANARY_ROLES and (not args.only or r['role'] in args.only)]
    out = []; sess = {}; stop = None
    try:
        for r in rows:
            stem = stem_of(r); rf = ref[(r['band'], r['utc_start'])]; size = int(r['expected_size'])
            row = dict.fromkeys(P1_COLS, ''); row.update(role=r['role'], stem=stem, n_int=r['n_int'])
            st, h, _ = net.request('HEAD', r['url']); row['head_status'] = st
            if st != 200: row['status'] = 'PARAR'; out.append(row); raise Parar('HEAD %d em %s' % (st, stem))
            cl = int(h.get('content-length', -1)); row.update(content_length=cl, cl_ok=int(cl == size), accept_ranges=h.get('accept-ranges', ''))
            if cl != size or cl != int(rf['size_bytes']): row['status'] = 'PARAR'; out.append(row); raise Parar('Content-Length %d != esperado %d em %s (9b.3a)' % (cl, size, stem))
            hl = int(r['hdr_len_expected'])
            try:
                body, total = net.range_get(r['url'], 0, hl - 1)       # so os bytes do cabecalho: nenhum byte espectral
            except Parar as ex:
                row['status'] = 'PARAR'; row['range206'] = 0; out.append(row); raise
            row['range206'] = 1
            try:
                hd, hlen = parse_sigproc(body)
            except ValueError as ex:
                row['status'] = 'PARAR'; row['hdr_errors'] = 'parse: %s' % ex; out.append(row); raise Parar('cabecalho ilegivel em %s: %s' % (stem, ex))
            err = compare_header(hd, hlen, rf, hl)
            for k in ('hdr_len', 'nchans', 'nbits', 'nifs', 'tsamp', 'fch1', 'foff', 'tstart'):
                row[k] = hlen if k == 'hdr_len' else hd.get(k, '')
            if all(k in hd for k in ('fch1', 'foff', 'nchans')): row['center_MHz'] = '%.9f' % (hd['fch1'] + hd['foff'] * hd['nchans'] / 2.0)
            wins = []
            if not err:
                for tag, fc, nw in parse_windows(r['windows']):
                    w = window_offsets(hd, hlen, fc, nw)
                    wins.append('%s:%s' % (tag, ('%d,%d,%d,%d,%d' % (w['ch_c'], w['lo'], w['first'], w['stride'], w['length'])) if w['status'] == 'ok' else 'indeterminado_borda'))
                k = (r['band'], r['utc_start'][:10])
                if k in sess and (abs(sess[k][0] - hd['fch1']) > 1e-9 or sess[k][1] != hd['foff']): err.append('fch1/foff difere de outro arquivo da mesma sessao %s (9d.3)' % (k,))
                sess.setdefault(k, (hd['fch1'], hd['foff']))
            row['hdr_errors'] = '|'.join(err); row['windows(ch_c,lo,first_offset,stride,length)'] = ' '.join(wins)
            row['status'] = 'PARAR' if err else 'ok'
            out.append(row)
            if err: raise Parar('cabecalho diverge da referencia em %s: %s' % (stem, '; '.join(err)))
    except Parar as ex:
        stop = str(ex)
    finally:
        os.makedirs(os.path.join(root, 'runs', 'blc1'), exist_ok=True)
        p = os.path.join(root, 'runs', 'blc1', 'phase1_report.tsv')
        with open(p, 'w', encoding='utf-8', newline='') as f:
            f.write('# fase 1 (HEAD + 206 + cabecalho) gerada em %s; nenhum byte espectral lido; parada: %s\n' % (now_utc().isoformat(), stop or 'nao'))
            w = csv.DictWriter(f, fieldnames=P1_COLS, delimiter='\t', lineterminator='\n'); w.writeheader(); [w.writerow(x) for x in out]
    if stop: raise Parar(stop)
    print('fase 1 OK: %d arquivos; relatorio em runs/blc1/phase1_report.tsv' % len(out))

def load_phase1(root):
    p = os.path.join(root, 'runs', 'blc1', 'phase1_report.tsv')
    if not os.path.exists(p): raise Parar('fase 1 nao executada')
    txt = open(p, encoding='utf-8').read()
    if 'parada: nao' not in txt.splitlines()[0]: raise Parar('fase 1 terminou com PARAR')
    return {r['stem']: r for r in read_tsv(p)}

# ---------------------------------------------------------------- fase 2
def phase2(args, root, net):
    need_spectral_gate(args, root)
    canary_valid(root, args.route_label)
    p1 = load_phase1(root); plan = load_plan(root)
    rows = readable_rows(plan, args.only)
    if args.limit_files: rows = rows[:args.limit_files]
    n_slices = 0
    for r in rows:
        stem = stem_of(r)
        if stem not in p1: raise Parar('arquivo fora da fase 1: ' + stem)
        check_disk(args.rawdir)
        logp = os.path.join(args.logdir, 'raw_buffers_blc1_%s.sha256' % stem)
        done = set()
        if os.path.exists(logp):
            for l in open(logp, encoding='utf-8'): done.add(l.split()[1]) if len(l.split()) >= 2 else None
        for fld in p1[stem]['windows(ch_c,lo,first_offset,stride,length)'].split():
            tag, vals = fld.split(':', 1)
            if vals == 'indeterminado_borda': continue
            ch_c, lo, first, stride, length = [int(x) for x in vals.split(',')]
            for i in range(int(r['n_int'])):
                rel = '%s/%s/int_%04d.bin' % (stem, tag, i)
                path = os.path.join(args.rawdir, rel)
                if rel in done and os.path.exists(path): continue
                off = first + i * stride
                a, _ = net.range_get(r['url'], off, off + length - 1)
                b, _ = net.range_get(r['url'], off, off + length - 1)           # segunda leitura, conexao nova (9b.3 c)
                sa, sb = hashlib.sha256(a).hexdigest(), hashlib.sha256(b).hexdigest()
                if sa != sb: raise Parar('PARAR 9b.3(c): duas leituras de %s diferem (offset %d)' % (rel, off))
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, 'wb') as f: f.write(a)
                log_append(logp, '%s  %s  offset=%d length=%d' % (sa, rel, off, length)); n_slices += 1
                if n_slices % 200 == 0: check_disk(args.rawdir)
    print('fase 2: %d fatias novas (cada uma lida 2x, sha256 iguais); logs em %s. Rode --phase verify na caixa apos a transferencia.' % (n_slices, args.logdir))

# ---------------------------------------------------------------- verify / purge
def iter_log_entries(logdir):
    if not os.path.isdir(logdir): return
    for fn in sorted(os.listdir(logdir)):
        if fn.startswith('raw_buffers_blc1_') and fn.endswith('.sha256'):
            for l in open(os.path.join(logdir, fn), encoding='utf-8'):
                t = l.split()
                if len(t) >= 2 and not t[1].startswith('chunk_'): yield fn, t[0], t[1]

def phase_verify(args, root, net=None):
    bad = 0; n = 0
    for fn, sha, rel in iter_log_entries(args.logdir):
        p = os.path.join(args.rawdir, rel)
        if not os.path.exists(p): continue
        n += 1
        if sha256_file(p) != sha: bad += 1; print('DIVERGE:', rel)
    if bad: raise Parar('PARAR 9d.4: %d arquivos divergem do sha256 calculado no download' % bad)
    print('verify OK: %d arquivos presentes conferem com o sha256 do ponto de download' % n)

def phase_purge(args, root, net=None):
    if not args.reduction_done: raise Parar('--phase purge exige --reduction-done (buffers brutos so depois da reducao)')
    raw = os.path.realpath(args.rawdir); n = 0
    for fn, sha, rel in iter_log_entries(args.logdir):
        p = os.path.realpath(os.path.join(args.rawdir, rel))
        if not p.startswith(raw + os.sep) or not os.path.exists(p): continue
        os.remove(p); n += 1
    print('purge: %d buffers brutos apagados; logs de integridade preservados' % n)

# ---------------------------------------------------------------- dry-run
def dry_run(args, root):
    plan = load_plan(root); rows = readable_rows(plan, args.only)
    print('PLANO (--dry-run: nenhuma conexao, nenhum arquivo escrito)')
    print('  linhas no plano: %d (lacuna: %d; canarios: %d; nao confirmados: %d)' % (len(plan), sum(r['role'] in SKIP_ROLES for r in plan), sum(r['role'] in CANARY_ROLES for r in plan),
          sum(r['url_status'].startswith('NAO_CONFIRMADA') for r in plan)))
    print('  md5 (https, sem redirecionar):'); [print('    ' + u.split('?')[0] + '?...' + k) for k, u in MD5_URLS.items()]
    for r in plan:
        if r['role'] in CANARY_ROLES:
            sz = int(r['expected_size']); print('  canario %-20s %s  %d B  %s' % (r['role'], stem_of(r), sz, 'GET inteiro' if CANARY_ROLES[r['role']] == 'get' else '%d requisicoes Range de %d B' % (-(-sz // CHUNK), CHUNK)))
    tot = 0; reqs = 0
    by = {}
    for r in rows:
        b = int(r['slice_bytes_per_pass']); tot += b; reqs += 2 * sum(1 for _ in parse_windows(r['windows'])) * int(r['n_int'])
        by.setdefault(r['role'], [0, 0]); by[r['role']][0] += 1; by[r['role']][1] += b
    for k, (n, b) in sorted(by.items()): print('  fase 2 %-22s %3d arquivos  %.3f GB/passada' % (k, n, b / 1e9))
    print('  fase 2 total: %d arquivos, %.3f GB por passada, %.3f GB com a leitura dupla, %d requisicoes Range' % (len(rows), tot / 1e9, 2 * tot / 1e9, reqs))
    print('  portoes: AUDITADO (Kryptos e Voynich, sha256 do PREREG.md completo): %s' % audit_gate(root)[1])
    print('  registros previos faltando em NOTES.md: %s' % (check_registered(root) or 'nenhum'))
    print('  disco: minimo livre %d GB em %s (hoje %.1f GB)' % (MIN_FREE_GB, args.rawdir, free_gb(os.path.dirname(os.path.abspath(args.rawdir)) if os.path.isdir(os.path.dirname(os.path.abspath(args.rawdir))) else '.')))

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--phase', choices=['md5', 'canary', 'phase1', 'phase2', 'verify', 'purge'])
    ap.add_argument('--dry-run', action='store_true', help='so imprime o plano; nenhuma rede, nenhuma escrita')
    ap.add_argument('--audited', action='store_true', help='confirma o portao de auditoria (alem de checar NOTES.md)')
    ap.add_argument('--route-label', default='', help='rotulo da rota/rede (ex.: mac-firefly-casa); o canario vale so para o mesmo rotulo, 48 h')
    ap.add_argument('--rawdir', default=os.path.join(ROOT, 'blc1_raw'))
    ap.add_argument('--logdir', default=os.path.join(ROOT, 'data'))
    ap.add_argument('--only', type=lambda s: set(s.split(',')), default=None)
    ap.add_argument('--limit-files', type=int, default=0)
    ap.add_argument('--reduction-done', action='store_true')
    ap.add_argument('--root', default=ROOT, help='raiz do repositorio (testes)')
    ap.add_argument('--pause', type=float, default=0.0)
    args = ap.parse_args(argv)
    root = args.root
    try:
        if args.dry_run: return dry_run(args, root) or 0
        if not args.phase: ap.error('--phase ou --dry-run')
        if args.phase in ('canary', 'phase2') and not args.route_label: ap.error('--route-label e obrigatorio')
        net = Net(pause=args.pause)
        {'md5': phase_md5, 'canary': phase_canary, 'phase1': phase1, 'phase2': phase2, 'verify': phase_verify, 'purge': phase_purge}[args.phase](args, root, net)
        return 0
    except Parar as ex:
        print('PARAR: %s' % ex, file=sys.stderr)
        return 3

if __name__ == '__main__':
    sys.exit(main())

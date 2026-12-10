#!/usr/bin/env python3
"""blc1_fetch.py - ferramenta de leitura de BLC1 (Adendos 9, 9b, 9c, 9d, 9e). Biblioteca padrao apenas (Python >= 3.8); roda no Mac da Firefly.

NENHUM dado e lido ao importar ou com --dry-run. TODAS as fases de leitura que tocam o servidor de dados (phase1, canary e phase2) exigem:
  (1) --audited; (2) NOTES.md com registros AUDITADO de Elyra Kryptos E de Elyra Voynich que citem o sha256 do PREREG.md COMPLETO atual (9d.7, 9e.7);
  (3) os shas de header_reference.tsv, blc1_fetch_plan.tsv e deste script registrados no NOTES.md ANTES (9d.3).
A fase phase1 (HEAD e bytes do cabecalho .fil, nenhum byte espectral) tambem fica atras desse portao (9e.5). A fase md5 e offline e nao toca o servidor de dados.

Fases (--phase):
  md5      reconciliacao OFFLINE do md5 (Adendo 9e): respostas brutas salvas do Mac (http) e da caixa (caminho independente), mais a coluna md5_api do commit 2 (so blc03).
           blc03: 3 fontes; blc01/blc02: 2 fontes + cabecalho + Content-Length ("integridade em 2 fontes"). Divergencia => PARAR. Nao faz nenhuma conexao.
  canary   fase 0 (9c.2/9d.4): PROXCEN_S 12:58:19 por GET simples inteiro; J1644-4559_S 14:31:11 remontado so por Range (513 req de 262144 B contiguas, todas 206);
           os dois conferidos com o md5 reconciliado (9e). Registra rota + horario; vale 48 h e so na mesma --route-label.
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
MD5_QUERIES = {                   # 9e.3: filtro de frequencia da API = CENTRO da banda (centros 1024 / 768 / 896 MHz)
    'blc03': (1020, 1030),
    'blc01': (760, 776),
    'blc02': (888, 904),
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
        except Parar:
            raise
        except ssl.SSLError as ex:
            raise Parar('erro TLS (sem fallback, sem -k): %s' % ex.__class__.__name__)
        except (OSError, http.client.HTTPException) as ex:
            raise Parar('falha de rede: %s' % ex.__class__.__name__)
        finally:
            c.close()

    def stream_get(self, url, sink, cap):
        """GET simples inteiro (sem Range), SO para o canario GET (9e, excecao B): exige 200 e Content-Length = tamanho listado (cap) antes de ler;
        le no maximo cap+1 bytes; corpo maior que cap => PARAR. sink(bytes) por bloco. Devolve (status, headers)."""
        c, path = self._conn(url)
        try:
            c.request('GET', path, headers={'User-Agent': USER_AGENT, 'Accept-Encoding': 'identity', 'Connection': 'close'})
            r = c.getresponse(); hdrs = {k.lower(): v for k, v in r.getheaders()}
            if r.status != 200: raise Parar('canario GET: status %d (esperado 200); corpo NAO lido' % r.status)
            cl = hdrs.get('content-length')
            if cl is None or not cl.isdigit() or int(cl) != cap: raise Parar('canario GET: Content-Length %r != tamanho listado %d; corpo NAO lido' % (cl, cap))
            n = 0
            while n < cap + 1:
                b = r.read(min(1 << 20, cap + 1 - n))
                if not b: break
                n += len(b)
                if n > cap: raise Parar('canario GET: corpo maior que o tamanho listado (%d)' % cap)
                sink(b)
            if n != cap: raise Parar('canario GET: corpo com %d B, esperado %d' % (n, cap))
            self.requests += 1
            return r.status, hdrs
        except Parar:
            raise
        except ssl.SSLError as ex:
            raise Parar('erro TLS: %s' % ex.__class__.__name__)
        except (OSError, http.client.HTTPException) as ex:
            raise Parar('falha de rede: %s' % ex.__class__.__name__)
        finally:
            c.close()

    def range_get(self, url, a, b):
        """Leitura Range (9e, Q4 da Kryptos): confere o status e o Content-Range ANTES de ler o corpo; nunca le mais que (tamanho pedido + 1) bytes;
        resposta 200 (arquivo inteiro) ou corpo maior que o pedido => PARAR sem baixar o resto. Devolve (corpo, total)."""
        want = b - a + 1
        if self.pause: time.sleep(self.pause)
        c, path = self._conn(url)
        try:
            c.request('GET', path, headers={'User-Agent': USER_AGENT, 'Accept-Encoding': 'identity', 'Connection': 'close', 'Range': 'bytes=%d-%d' % (a, b)})
            r = c.getresponse(); h = {k.lower(): v for k, v in r.getheaders()}
            self.requests += 1
            if r.status != 206:
                raise Parar('Range %d-%d: status %d (esperado 206) em %s; corpo NAO lido' % (a, b, r.status, url.rsplit('/', 1)[-1]))
            m = re.match(r'bytes (\d+)-(\d+)/(\d+|\*)$', h.get('content-range', ''))
            if not m or int(m.group(1)) != a or int(m.group(2)) != b: raise Parar('Content-Range inesperado: %r; corpo NAO lido' % h.get('content-range'))
            cl = h.get('content-length')
            if cl is not None and cl.isdigit() and int(cl) != want: raise Parar('Content-Length %s != %d pedidos; corpo NAO lido' % (cl, want))
            buf = bytearray()
            while len(buf) < want + 1:
                part = r.read(min(1 << 16, want + 1 - len(buf)))
                if not part: break
                buf += part
            if len(buf) != want: raise Parar('corpo com %s%d B, pedidos %d' % ('mais de ' if len(buf) > want else '', len(buf), want))
            return bytes(buf), (int(m.group(3)) if m.group(3).isdigit() else None)
        except Parar:
            raise
        except ssl.SSLError as ex:
            raise Parar('erro TLS (sem fallback, sem -k): %s' % ex.__class__.__name__)
        except (OSError, http.client.HTTPException) as ex:
            raise Parar('falha de rede: %s' % ex.__class__.__name__)
        finally:
            c.close()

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

def need_audit_gate(args, root):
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

# ---------------------------------------------------------------- fase md5 (Adendo 9e): reconciliacao OFFLINE de fontes
# Entradas (respostas brutas salvas, uma por banda e por caminho), sem nenhuma conexao:
#   <mac-dir>/query_blc03.json  (a) API lida por http atraves do Mac da Firefly
#   <box-dir>/query_blc03.json  (b) API lida por caminho de rede independente a partir da caixa da SETI
#   idem para blc01 e blc02;   (c) coluna md5_api de data/blc1/FILES_BLC1.tsv (commit 2; so blc03).
# A resposta bruta salva NAO e uma fonte separada (e a mesma leitura). Se um <dir> nao for dado, valem
# data/blc1/md5_9e/mac e data/blc1/md5_9e/box.
BANDS = ('blc03', 'blc01', 'blc02')
INT_BYTES = 134217728
MD5_RE = re.compile(r'^[0-9a-f]{32}$')

def query_url(band, scheme='http'):
    lo, hi = MD5_QUERIES[band]
    return '%s://seti.berkeley.edu/opendata/api/query-files?target=&telescopes=Parkes&time-start=58602&time-end=58608&freq-start=%d&freq-end=%d&limit=500' % (scheme, lo, hi)

def parse_api_raw(path):
    """devolve (entradas_por_url, sha256, erro)."""
    raw = open(path, 'rb').read(); sha = hashlib.sha256(raw).hexdigest()
    try:
        js = json.loads(raw.decode('utf-8'), strict=False)
        data = js['data'] if isinstance(js, dict) else js
        if not isinstance(data, list): raise ValueError('sem lista data')
    except (ValueError, KeyError, UnicodeDecodeError) as ex:
        return None, sha, 'nao e JSON da API (%s)' % ex.__class__.__name__
    out = {}
    for e in data:
        u = e.get('url')
        if u: out[u] = e
    return out, sha, None

def md5_of(e):
    m = (e or {}).get('md5sum')
    m = m.strip().lower() if isinstance(m, str) else ''
    return m if MD5_RE.match(m) else ''

def load_commit2_md5(root):
    out = {}
    for r in read_tsv(os.path.join(root, 'data', 'blc1', 'FILES_BLC1.tsv')):
        m = (r.get('md5_api') or '').strip().lower()
        out[(r['date_utc'], r['time_utc'], r['target'])] = m if MD5_RE.match(m) else ''
    return out

def key_of(row):
    return (row['utc_start'][:10], row['utc_start'][11:19], row['target'])

def phase_md5(args, root, net=None):
    mac_dir = args.mac_dir or os.path.join(root, 'data', 'blc1', 'md5_9e', 'mac')
    box_dir = args.box_dir or os.path.join(root, 'data', 'blc1', 'md5_9e', 'box')
    notes = read_notes(root)
    src, src_sha = {}, {}
    for label, d in (('mac', mac_dir), ('box', box_dir)):
        for band in BANDS:
            p = os.path.join(d, 'query_%s.json' % band)
            if os.path.exists(p):
                ent, sha, err = parse_api_raw(p)
                src[(label, band)] = (ent, err); src_sha[(label, band)] = (sha, os.path.relpath(p, root))
    c2 = load_commit2_md5(root)
    plan = [r for r in load_plan(root) if r['url'] and r['role'] not in SKIP_ROLES]
    cols = ['role', 'band', 'stem', 'md5_mac', 'md5_box', 'md5_commit2', 'size_mac', 'size_box', 'status', 'flag', 'integrity_label']
    out = []; stop = []; notes_out = []; sha_unreg = []
    for (label, band), (sha, rel) in sorted(src_sha.items()):
        if sha not in notes: sha_unreg.append(rel + ' (sha256 ' + sha + ')')
    for band in BANDS:
        for label in ('mac', 'box'):
            if (label, band) not in src:
                (stop if band == 'blc03' else notes_out).append('resposta bruta ausente: %s/query_%s.json' % (label, band))
            elif src[(label, band)][1]:
                (stop if band == 'blc03' else notes_out).append('resposta bruta ilegivel: %s/%s: %s' % (label, band, src[(label, band)][1]))
    for r in plan:
        band = r['band']; mac = src.get(('mac', band), (None, None))[0]; box = src.get(('box', band), (None, None))[0]
        em, eb = (mac or {}).get(r['url']), (box or {}).get(r['url'])
        mm, mb = md5_of(em), md5_of(eb)
        mc = c2.get(key_of(r), '') if band == 'blc03' else ''
        szm = str((em or {}).get('size', '') or ''); szb = str((eb or {}).get('size', '') or '')
        expected = r['expected_size']
        row = dict(role=r['role'], band=band, stem=stem_of(r), md5_mac=mm, md5_box=mb, md5_commit2=mc, size_mac=szm, size_box=szb, status='', flag='', integrity_label='')
        cond = r['url_status'].startswith('NAO_CONFIRMADA')
        if band == 'blc03':
            if not mm or not mb:
                row['status'] = 'PARAR'; stop.append('blc03 %s: md5 ausente em %s' % (row['stem'], ' e '.join(x for x, v in (('Mac', mm), ('caixa', mb)) if not v)))
            elif mm != mb or (mc and mc != mm):
                row['status'] = 'PARAR'; stop.append('blc03 %s: md5 diverge entre fontes' % row['stem'])
            elif expected and ((szm and szm != expected) or (szb and szb != expected)):
                row['status'] = 'PARAR'; stop.append('blc03 %s: tamanho da API diverge do plano' % row['stem'])
            else:
                row['status'] = 'aceito_3_fontes' if mc else 'aceito_2_fontes_sem_md5_api_commit2'
                if not mc: row['flag'] = 'sinalizado: sem md5_api do commit 2 (fora do dia 1 e de 03-04/05)'
        else:
            row['integrity_label'] = 'integridade em 2 fontes'          # 9e.2: vale para os 12 companheiros (6 ON + 6 OFF)
            missing_band = mac is None or box is None or bool(src.get(('mac', band), (None, None))[1]) or bool(src.get(('box', band), (None, None))[1])
            if cond and (missing_band or em is None or eb is None or not mm or not mb):
                if missing_band:
                    row['status'] = 'pendente_consulta_9e4'; row['flag'] = 'consulta de banda ainda nao disponivel nos dois caminhos; conferir a convencao de centro (9e.3) se voltar vazia'
                else:
                    row['status'] = 'retirado_do_plano_9e4'; row['flag'] = 'ausente das novas consultas ou sem md5: fora do plano; registrar no relatorio'
            elif missing_band:
                row['status'] = 'pendente_consulta_9e'; row['flag'] = 'consulta de banda ainda nao disponivel nos dois caminhos: companheiro NAO e lido; conferir a convencao de centro (9e.3) se voltar vazia'
            elif (em is None or not mm) and (eb is None or not mb):
                row['status'] = 'indeterminado_7c_prime'; row['flag'] = 'as respostas das consultas nao trazem md5 (nem o arquivo) para este companheiro'
            elif not mm or not mb:
                row['status'] = 'PARAR'; stop.append('%s %s: md5 ausente em uma das duas fontes (Mac/caixa)' % (band, row['stem']))
            elif mm != mb:
                row['status'] = 'PARAR'; stop.append('%s %s: md5 diverge entre Mac e caixa' % (band, row['stem']))
            elif not (szm and szb):
                row['status'] = 'PARAR'; stop.append('%s %s: tamanho ausente na resposta' % (band, row['stem']))
            elif szm != szb:
                row['status'] = 'PARAR'; stop.append('%s %s: tamanho diverge entre Mac e caixa' % (band, row['stem']))
            elif expected and expected != szm:
                row['status'] = 'PARAR'; stop.append('%s %s: tamanho da API diverge do plano' % (band, row['stem']))
            else:
                row['status'] = ('incluido_apos_consulta_9e4' if cond else 'aceito_2_fontes')
                row['flag'] = 'exige ainda cabecalho .fil x metadados e Content-Length do HEAD = tamanho listado (fase 1)'
        out.append(row)
    # respostas de banda vazias para companheiros
    for band in ('blc01', 'blc02'):
        n = sum(1 for x in out if x['band'] == band)
        got = sum(1 for x in out if x['band'] == band and (x['md5_mac'] or x['md5_box']))
        if n and got == 0:
            notes_out.append('%s: nenhum companheiro com md5 nas respostas: conferir a convencao de centro (9e.3) antes de declarar 7c-prime indeterminado' % band)
    res = dict(utc=now_utc().isoformat(), stop=stop, notes=notes_out, raw_sha256={'%s/%s' % k: v[0] for k, v in src_sha.items()}, raw_sha_not_in_notes=sha_unreg,
               sources=dict(mac=os.path.relpath(mac_dir, root), box=os.path.relpath(box_dir, root)))
    od = os.path.join(root, 'runs', 'blc1'); os.makedirs(od, exist_ok=True)
    with open(os.path.join(od, 'md5_reconcile.tsv'), 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=cols, delimiter='	', lineterminator='\n'); w.writeheader(); [w.writerow(x) for x in out]
    json.dump(res, open(os.path.join(od, 'md5_reconcile.json'), 'w'), indent=1, ensure_ascii=False)
    import collections
    cnt = collections.Counter(x['status'] for x in out)
    print('md5 (9e):', dict(cnt))
    print('  tabela: runs/blc1/md5_reconcile.tsv')
    for n in notes_out: print('  NOTA:', n)
    if sha_unreg: print('  sha256 das respostas brutas ainda NAO registrados em NOTES.md (registrar antes de qualquer leitura):', '; '.join(sha_unreg))
    if stop:
        raise Parar('PARAR 9e: ' + ' | '.join(stop[:5]) + (' | ...' if len(stop) > 5 else ''))

def load_md5(root):
    """md5 reconciliado (9e) por URL; exige runs/blc1/md5_reconcile.json sem PARAR e os sha256 das respostas brutas no NOTES.md."""
    p = os.path.join(root, 'runs', 'blc1', 'md5_reconcile.json')
    if not os.path.exists(p): raise Parar('reconciliacao de md5 (9e) nao executada: rode --phase md5')
    res = json.load(open(p, encoding='utf-8'))
    if res.get('stop'): raise Parar('a reconciliacao de md5 (9e) terminou em PARAR')
    notes = read_notes(root)
    for k, sha in res.get('raw_sha256', {}).items():
        if sha not in notes: raise Parar('sha256 da resposta bruta %s nao registrado em NOTES.md' % k)
    plan = {stem_of(r): r['url'] for r in load_plan(root) if r['url']}
    m = {}
    for r in read_tsv(os.path.join(root, 'runs', 'blc1', 'md5_reconcile.tsv')):
        if r['status'].startswith('aceito') or r['status'] == 'incluido_apos_consulta_9e4':
            if r['md5_mac'] and r['md5_mac'] == r['md5_box'] and r['stem'] in plan:
                m[plan[r['stem']]] = r['md5_mac']
    return m

# ---------------------------------------------------------------- fase canary (fase 0)
CANARY_FIXED = {   # 9e: os dois canarios fixados por id da API e tamanho (Adendo 9c)
    'canario_GET_inteiro': dict(api_id='822710', utc='2019-04-29T12:58:19Z', target='PROXCEN_S', size=134218034),   # GET inteiro: responde 200 (excecao B)
    'canario_Range': dict(api_id='822677', utc='2019-04-29T14:31:11Z', target='J1644-4559_S', size=134218037),        # remontado por Range: 206 obrigatorio
}

def check_canaries_fixed(plan):
    """9e: o plano tem de ter exatamente os dois canarios fixados (id, UTC, alvo). Tamanho conferido quando o plano o traz."""
    got = {r['role']: r for r in plan if r['role'] in CANARY_ROLES}
    if set(got) != set(CANARY_FIXED): raise Parar('PARAR 9e: canarios do plano %s != fixados %s' % (sorted(got), sorted(CANARY_FIXED)))
    for role, fx in CANARY_FIXED.items():
        r = got[role]
        if r['utc_start'] != fx['utc'] or r['target'] != fx['target'] or r.get('api_id', '') != fx['api_id']:
            raise Parar('PARAR 9e: canario %s do plano (%s %s id %s) != fixado (%s %s id %s)' % (role, r['target'], r['utc_start'], r.get('api_id'), fx['target'], fx['utc'], fx['api_id']))
        if str(r['expected_size']) != str(fx['size']):
            raise Parar('PARAR 9e: tamanho do canario %s no plano %s != fixado %d' % (role, r['expected_size'], fx['size']))

def phase_canary(args, root, net):
    need_audit_gate(args, root)
    check_canaries_fixed(load_plan(root))
    md5s = load_md5(root)
    plan = [r for r in load_plan(root) if r['role'] in CANARY_ROLES]
    out_dir = os.path.join(args.rawdir, 'canary'); check_disk(args.rawdir)
    res = dict(utc=now_utc().isoformat(), route_label=args.route_label, chunk=CHUNK, results=[], ok=False)
    for r in plan:
        url, size = r['url'], int(r['expected_size']); stem = stem_of(r)
        if url not in md5s: raise Parar('sem md5 reconciliado (9e) para ' + stem)
        path = os.path.join(out_dir, stem + '.fil'); os.makedirs(out_dir, exist_ok=True)
        logp = os.path.join(args.logdir, 'raw_buffers_blc1_canary_%s.sha256' % stem)
        md5 = hashlib.md5(); sh = hashlib.sha256(); nreq = 0; mode = CANARY_ROLES[r['role']]
        with open(path, 'wb') as f:
            if mode == 'get':
                def sink(b): f.write(b); md5.update(b); sh.update(b)
                if r['role'] != 'canario_GET_inteiro': raise Parar('GET simples inteiro so e permitido para o canario GET (9e)')
                st, hd = net.stream_get(url, sink, size); nreq = 1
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
        res['results'].append(dict(stem=stem, mode=mode, bytes=got, requests=nreq, md5=md5.hexdigest(), md5_9e=md5s[url], md5_ok=ok_md5, sha256=sh.hexdigest(), all_206=(mode == 'range')))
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

def reconcile_table(root):
    p = os.path.join(root, 'runs', 'blc1', 'md5_reconcile.json')
    if not os.path.exists(p): raise Parar('reconciliacao de md5 (9e) nao executada: rode --phase md5')
    res = json.load(open(p, encoding='utf-8'))
    if res.get('stop'): raise Parar('a reconciliacao de md5 (9e) terminou em PARAR')
    return {r['stem']: r for r in read_tsv(os.path.join(root, 'runs', 'blc1', 'md5_reconcile.tsv'))}

def apply_reconcile(root, rows, plan, only=None):
    """9e.2/9e.4: companheiros (blc01/blc02) recebem tamanho/n_int/hdr_len da reconciliacao; os OFF condicionais (NAO_CONFIRMADA) entram so se
    'incluido_apos_consulta_9e4'; os 'retirado_do_plano_9e4' saem. Devolve (linhas, retirados)."""
    tab = reconcile_table(root)
    dropped = []; outl = []
    have = {stem_of(r) for r in rows}
    extra = [r for r in plan if r['url'] and r['url_status'].startswith('NAO_CONFIRMADA') and (not only or r['role'] in only)]
    for r in rows + extra:
        stem = stem_of(r); t = tab.get(stem)
        if r['band'] in ('blc01', 'blc02'):
            st = t['status'] if t else ''
            if st not in ('incluido_apos_consulta_9e4', 'aceito_2_fontes'):
                dropped.append(stem + (' (' + st + ')' if st else ' (sem linha na reconciliacao)')); continue
            if True:
                r = dict(r)
                size = int(t['size_mac'])
                nint = size // INT_BYTES
                r.update(expected_size=str(size), n_int=str(nint), hdr_len_expected=str(size - nint * INT_BYTES))
        outl.append(r)
    return outl, dropped


# ---------------------------------------------------------------- fase 1
P1_COLS = ['role', 'stem', 'status', 'head_status', 'content_length', 'cl_ok', 'accept_ranges', 'range206', 'hdr_len', 'nchans', 'nbits', 'nifs', 'tsamp', 'fch1', 'foff', 'tstart',
           'center_MHz', 'hdr_errors', 'windows(ch_c,lo,first_offset,stride,length)', 'n_int']

def phase1(args, root, net):
    need_audit_gate(args, root)           # 9e.5: fase 1 tambem atras do portao AUDITADO
    falta = check_registered(root)
    if falta: raise Parar('registro previo ausente: ' + '; '.join(falta))
    plan = load_plan(root); ref = load_ref(root)
    rows = readable_rows(plan, args.only) + [r for r in plan if r['role'] in CANARY_ROLES and (not args.only or r['role'] in args.only)]
    rows, dropped = apply_reconcile(root, rows, plan, args.only)          # 9e.4 companheiros OFF; 9e.2 tamanhos
    out = []; sess = {}; stop = None
    for d in dropped: print('  9e.4 retirado do plano:', d)
    try:
        for r in rows:
            stem = stem_of(r); rf = dict(ref[(r['band'], r['utc_start'])]); size = int(r['expected_size'])
            if not rf.get('size_bytes'):          # companheiro OFF 9e.4: o tamanho de referencia e o listado nas novas consultas (reconciliacao 9e)
                rf['size_bytes'] = str(size); rf['hdr_len_expected'] = r['hdr_len_expected']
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
def recheck_header_reference(root):
    """9e (Q1 da Kryptos): antes da fase 2, header_reference.tsv e reconferida contra as respostas brutas INTEIRAS da fase md5
    (Mac http + caixa independente), que tem de estar salvas com sha256 registrado no NOTES.md.
    Compara size, mjd (tstart_mjd_ref) e center_freq quando a resposta os traz e a referencia declara fonte API.
    Linha sem fonte bruta => 'referencia nao verificavel': o arquivo correspondente nao e lido na fase 2.
    Divergencia => PARAR. Devolve o conjunto de (band, utc_start) nao verificaveis."""
    notes = read_notes(root); raw = {}; problems = []
    for label in ('mac', 'box'):
        d = os.path.join(root, 'data', 'blc1', 'md5_9e', label)
        for band in BANDS:
            p = os.path.join(d, 'query_%s.json' % band)
            if not os.path.exists(p): continue
            ent, sha, err = parse_api_raw(p)
            if err: problems.append('%s/%s: %s' % (label, band, err)); continue
            if sha not in notes: problems.append('%s/%s: sha256 da resposta bruta nao registrado no NOTES.md' % (label, band)); continue
            raw[(label, band)] = ent
    if problems: raise Parar('PARAR 9e (Q1): respostas brutas da fase md5 ausentes/ilegiveis/nao registradas: ' + '; '.join(problems))
    if not raw: raise Parar('PARAR 9e (Q1): nenhuma resposta bruta inteira da fase md5 disponivel para reconferir header_reference.tsv')
    plan_by = {(r['band'], r['utc_start']): r for r in load_plan(root) if r['url']}
    unverifiable = set(); bad = []
    for key, ref in load_ref(root).items():
        band = key[0]; pr = plan_by.get(key)
        entries = [raw[(l, band)].get(pr['url']) for l in ('mac', 'box') if (l, band) in raw] if pr else []
        entries = [e for e in entries if e]
        if not entries:
            unverifiable.add(key); continue
        for e in entries:
            if ref.get('size_bytes') and e.get('size') not in (None, '') and str(e['size']) != str(ref['size_bytes']):
                bad.append('%s %s: size referencia %s != resposta %s' % (band, key[1], ref['size_bytes'], e['size']))
            if ref.get('tstart_ref_source', '').startswith('API') and e.get('mjd') not in (None, ''):
                if abs(float(e['mjd']) - float(ref['tstart_mjd_ref'])) > 1e-6:
                    bad.append('%s %s: mjd referencia %s != resposta %s' % (band, key[1], ref['tstart_mjd_ref'], e['mjd']))
            if ref.get('center_ref_source', '').startswith('API') and e.get('center_freq') not in (None, ''):
                if abs(float(e['center_freq']) - float(ref['center_freq_MHz_ref'])) > 1e-6:
                    bad.append('%s %s: center_freq referencia %s != resposta %s' % (band, key[1], ref['center_freq_MHz_ref'], e['center_freq']))
    if bad: raise Parar('PARAR 9e (Q1): header_reference.tsv diverge das respostas brutas da fase md5: ' + '; '.join(bad[:5]))
    return unverifiable

def phase2(args, root, net):
    need_audit_gate(args, root)
    unverifiable = recheck_header_reference(root)
    canary_valid(root, args.route_label)
    p1 = load_phase1(root); plan = load_plan(root)
    rows = readable_rows(plan, args.only)
    rows, _dropped = apply_reconcile(root, rows, plan, args.only)
    if args.limit_files: rows = rows[:args.limit_files]
    skipped_unref = [stem_of(r) for r in rows if (r['band'], r['utc_start']) in unverifiable]
    rows = [r for r in rows if (r['band'], r['utc_start']) not in unverifiable]
    if skipped_unref: print('referencia nao verificavel (9e Q1): NAO lidos na fase 2:', ', '.join(skipped_unref))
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
def iter_log_entries(logdir, include_chunks=False):
    """gera (arquivo_de_log, sha, caminho_relativo, info_extra) das entradas dos logs de integridade.
    Fatias/canarios: '<sha>  <rel>  offset=.. length=..'; por requisicao do canario Range: '<sha>  chunk_<n>_<a>-<b>'."""
    if not os.path.isdir(logdir): return
    for fn in sorted(os.listdir(logdir)):
        if fn.startswith('raw_buffers_blc1_') and fn.endswith('.sha256'):
            for l in open(os.path.join(logdir, fn), encoding='utf-8'):
                t = l.split()
                if len(t) < 2: continue
                if t[1].startswith('chunk_') and not include_chunks: continue
                yield fn, t[0], t[1], t[2:]

def phase_verify(args, root, net=None):
    """9e (Q3 da Kryptos): TODOS os arquivos listados nos logs tem de existir; ausencia => PARAR. Os sha por requisicao do canario Range sao
    recalculados a partir do arquivo remontado e comparados. So leitura local."""
    bad = 0; missing = 0; n = 0; nchunk = 0
    entries = list(iter_log_entries(args.logdir, include_chunks=True))
    if not entries: raise Parar('PARAR 9e (Q3): nenhum log de integridade encontrado em %s' % os.path.relpath(args.logdir, root))
    whole = {}
    for fn, sha, rel, extra in entries:
        if rel.startswith('chunk_'): continue
        p = os.path.join(args.rawdir, rel)
        if not os.path.exists(p):
            missing += 1; print('AUSENTE:', rel); continue
        n += 1; whole[fn] = p
        if sha256_file(p) != sha: bad += 1; print('DIVERGE:', rel)
    for fn, sha, rel, extra in entries:
        if not rel.startswith('chunk_'): continue
        m = re.match(r'chunk_(\d+)_(\d+)-(\d+)$', rel)
        if not m or fn not in whole:
            missing += 1; print('AUSENTE: arquivo do canario Range para', rel, '(log %s)' % fn); continue
        a_, b_ = int(m.group(2)), int(m.group(3)); nchunk += 1
        with open(whole[fn], 'rb') as f:
            f.seek(a_); buf = f.read(b_ - a_ + 1)
        if len(buf) != b_ - a_ + 1 or hashlib.sha256(buf).hexdigest() != sha: bad += 1; print('DIVERGE (requisicao):', rel)
    if bad or missing:
        raise Parar('PARAR 9d.4/9e: %d divergencias e %d ausencias entre os arquivos listados nos logs' % (bad, missing))
    print('verify OK: %d arquivos e %d requisicoes do canario Range conferem com o sha256 do ponto de download; nenhum ausente' % (n, nchunk))

def phase_purge(args, root, net=None):
    if not args.reduction_done: raise Parar('--phase purge exige --reduction-done (buffers brutos so depois da reducao)')
    raw = os.path.realpath(args.rawdir); n = 0
    for fn, sha, rel, _x in iter_log_entries(args.logdir):
        p = os.path.realpath(os.path.join(args.rawdir, rel))
        if not p.startswith(raw + os.sep) or not os.path.exists(p): continue
        os.remove(p); n += 1
    print('purge: %d buffers brutos apagados; logs de integridade preservados' % n)

ROUTE_LABEL_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
OPERATOR_LOG = 'blc1_operator_options.log'   # log de integridade (so acrescimo) das opcoes do operador; em --logdir

def check_operator_options(args, root):
    """9e (Q5 da Kryptos): registra os valores usados; --only so aceita roles que existem no plano; --limit-files >= 0;
    --route-label com formato fixo. Uso de --only/--limit-files marca a execucao como EXPLORATORIA."""
    plan_roles = {r['role'] for r in load_plan(root)}
    only = None
    if args.only:
        only = set(x for x in args.only.split(',') if x)
        bad = only - plan_roles
        if bad: raise Parar('--only com role fora do plano: %s' % ', '.join(sorted(bad)))
    if args.limit_files < 0: raise Parar('--limit-files negativo')
    if args.route_label and not ROUTE_LABEL_RE.match(args.route_label): raise Parar('--route-label invalido (use letras, digitos, . _ -, ate 64 caracteres)')
    args.only = only
    explor = bool(only) or bool(args.limit_files)
    line = 'opcoes do operador: phase=%s only=%s limit_files=%s route_label=%r%s' % (args.phase, ','.join(sorted(only)) if only else 'todos', args.limit_files or 'sem limite', args.route_label,
          '  => EXECUCAO EXPLORATORIA: nao entra no veredito (registrar no NOTES.md com motivo)' if explor else '')
    print(line)
    # Decisoes pos-auditoria do commit 4 (f): a mesma linha vai tambem para um log de integridade so de acrescimo (log_append),
    # exceto em --dry-run, que nao escreve nenhum arquivo. Nome fora do padrao raw_buffers_blc1_*.sha256: verify/purge/retomada da fase 2 nao leem este arquivo.
    if not args.dry_run and args.phase:
        log_append(os.path.join(args.logdir, OPERATOR_LOG), '%s  %s' % (now_utc().isoformat().replace('+00:00', 'Z'), line))
    return explor


# ---------------------------------------------------------------- dry-run
def dry_run(args, root):
    plan = load_plan(root); rows = readable_rows(plan, args.only)
    print('PLANO (--dry-run: nenhuma conexao, nenhum arquivo escrito)')
    print('  linhas no plano: %d (lacuna: %d; canarios: %d; nao confirmados: %d)' % (len(plan), sum(r['role'] in SKIP_ROLES for r in plan), sum(r['role'] in CANARY_ROLES for r in plan),
          sum(r['url_status'].startswith('NAO_CONFIRMADA') for r in plan)))
    print('  md5 (9e, offline): consultas de banda'); [print('    %s: %s' % (k, query_url(k))) for k in MD5_QUERIES]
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
    ap.add_argument('--only', default=None, help='somente leitura de teste/diagnostico: lista de roles do plano; o resultado e marcado EXPLORATORIO (9e, Q5)')
    ap.add_argument('--limit-files', type=int, default=0, help='somente leitura de teste/diagnostico: limita o numero de arquivos; resultado marcado EXPLORATORIO (9e, Q5)')
    ap.add_argument('--reduction-done', action='store_true')
    ap.add_argument('--root', default=ROOT, help='raiz do repositorio (testes)')
    ap.add_argument('--pause', type=float, default=0.0)
    ap.add_argument('--mac-dir', default=None, help='fase md5: diretorio com as respostas brutas do Mac (query_blc01/02/03.json); padrao data/blc1/md5_9e/mac')
    ap.add_argument('--box-dir', default=None, help='fase md5: diretorio com as respostas brutas da caixa (query_blc01/02/03.json); padrao data/blc1/md5_9e/box')
    args = ap.parse_args(argv)
    root = args.root
    try:
        check_operator_options(args, root)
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

#!/usr/bin/env python3
"""blc1_fetch.py - ferramenta de leitura de BLC1 (Adendos 9, 9b, 9c, 9d, 9e). Biblioteca padrao apenas (Python >= 3.8); roda no Mac da Firefly.

NENHUM dado e lido ao importar ou com --dry-run. TODAS as fases de leitura que tocam o servidor de dados (phase1, canary e phase2) exigem:
  (1) --audited; (2) NOTES.md com registros AUDITADO de Elyra Kryptos E de Elyra Voynich que citem o sha256 do PREREG.md COMPLETO atual (9d.7, 9e.7) e, desde o
      commit 13/14, tambem o do ADENDO_9f_BLC1.md e o deste script, no formato exato AUDITADO_RE (ver Commit 14 abaixo);
  (3) os shas de header_reference.tsv, blc1_fetch_plan.tsv e deste script registrados no NOTES.md ANTES (9d.3).
A fase phase1 (HEAD e bytes do cabecalho .fil, nenhum byte espectral) tambem fica atras desse portao (9e.5). A fase md5 e offline e nao toca o servidor de dados.

Fases (--phase):
  md5      reconciliacao OFFLINE do md5 (Adendo 9e): respostas brutas salvas do Mac (http) e da caixa (caminho independente), mais a coluna md5_api do commit 2 (so blc03).
           blc03: 3 fontes; blc01/blc02: 2 fontes + cabecalho + Content-Length ("integridade em 2 fontes"). Divergencia => PARAR. Nao faz nenhuma conexao.
  canary   fase 0 (9c.2/9d.4, com o Adendo 9f do commit 12): NENHUM GET inteiro. Os DOIS arquivos-canario (PROXCEN_S 12:58:19, id 822710; J1644-4559_S 14:31:11,
           id 822677) sao remontados INTEIROS so por Range (513 req de 262144 B contiguas, todas 206; 200, Content-Range ou tamanho errado => PARAR) e o md5 do
           arquivo remontado e conferido com o md5 reconciliado (9e); divergencia => PARAR (o .fil nao fica). Grava canary.json (method=range, deviation_id,
           md5 esperado e obtido, bytes, blocos). Registra rota + horario; vale 48 h e so na mesma --route-label.
  phase1   HEAD de cada URL (status, Content-Length, Accept-Ranges), Range do cabecalho (precisa 206), parse SIGPROC, comparacao com header_reference.tsv, offsets das janelas.
  phase2   so com --audited: cada fatia por Range DUAS vezes (conexoes novas), sha256 iguais; guarda a fatia + sha256; aborta em qualquer divergencia.
  verify   (na caixa) recalcula o sha256 de tudo que esta nos logs e compara (9d.4).
  purge    apaga os buffers brutos (nunca os logs de integridade) com --reduction-done.
Qualquer falha das checagens => PARAR (exit 3), sem tentar contornar. Nunca usa -k / verificacao de TLS desligada. Nao imprime segredos.
Commit 12: este script NAO tem caminho de GET sem Range para dados (Net.request so faz HEAD; toda leitura de corpo passa por Net.range_get, que exige 206 e le no
maximo pedido+1 bytes); check_disk confere o piso de 15 GB em --rawdir E no diretorio de saida reduzida (--reduced-dir, padrao a raiz do repositorio);
o portao exige o sha DESTE script na linha BLC1_FETCH_ATUAL do NOTES e recusa os revogados (da65decc...). Sem proxy, sem host alternativo. TLS: a verificacao de certificado so existe para URL https,
e as URLs do PLANO sao http puro: o TLS NAO protege o caminho real de dados; a defesa e o md5 (que vem da mesma origem, 9e.6/9f.4: corrupcao e adulteracao casual, nao autenticacao forte) mais a leitura dupla das fatias.
Commit 13 (endurecimento, sem mudanca de metodo): (1) LISTA DE HOSTS PERMITIDOS derivada do plano fixado (so os pares host:porta das URLs do plano; qualquer outro host, ou
redirecionamento para fora, => PARAR antes de conectar; sem lista configurada => PARAR); (2) canary.json e invalidado ATOMICAMENTE no inicio do canario (o antigo vai de lado por
rename e um canary.json ok=false/'in_progress' o substitui) e termina ok=false em QUALQUER excecao (nao so Parar); grava script_sha256 e a fase 2 so aceita o canario feito por ESTE
script; (2b, U-2) canary e phase2 so abrem com uma linha AUDITADO de Kryptos E de Voynich que cite JUNTOS o sha do PREREG.md, o do ultimo adendo em vigor (9f) e o sha deste script
(a linha do 9e sozinha, ou uma linha de outro sha de script, nao conta); (2c, U-1) Content-Range com total '*' ou diferente do tamanho esperado => PARAR; (3) --dry-run sai com codigo != 0 se o script (em execucao ou no repositorio) estiver revogado ou nao for o ATUAL do NOTES; (4) todo arquivo aberto e fechado (sem ResourceWarning).
Commit 14 (endurecimento, sem mudanca de metodo; V-1..V-6 da Kryptos e N1..N7 da Firefly ao commit 13): (1) a linha AUDITADO so conta se for a LINHA INTEIRA, na coluna 0, no formato
exato AUDITADO_RE (o formato do 9d.7 + os shas do adendo em vigor e deste script), fora de bloco de codigo cercado e de comentario HTML; "NAO AUDITADO:", linha recuada, citacao '>' ou
texto em volta nao contam; a mesma auditora duas vezes conta uma so; (2) phase1, canary e phase2 usam o MESMO portao estrito (as linhas do 9e nao abrem nada com este script);
(3) a fase 1 passa expected_total ao range_get; (4) qualquer outro arquivo ADENDO* em prereg_addenda (sem diferenciar maiusculas: ADENDO_9g, ADENDO_9G, ADENDO_9f2, ADENDO_10_...)
fecha o portao; (5) o canario confere todos os portoes ANTES de mexer no canary.json; (6) Location malformado e canary.json sem campos => PARAR (rc 3), sem traceback;
(7, W-4 da Voynich) plano e header_reference so passam se forem o da ULTIMA linha valida PLANO_ATUAL / HEADER_REF_ATUAL do NOTES (antes bastava o sha em qualquer lugar);
(8, W-5) a fase 1 grava runs/blc1/phase1_binding.json (sha do relatorio, do script, do plano e da header_reference) e a fase 2 recusa relatorio que nao bata, recalcula os
offsets a partir do plano, da header_reference e do cabecalho do relatorio e recusa qualquer pedido fora deles; (9, W-10) a lista de hosts e de triplas (esquema, host, porta).
LIMITE (dito tambem no NOTES e no README): a linha AUDITADO e TEXTO SEM AUTENTICACAO. Nao ha assinatura: a integridade dela vem so de o NOTES.md ser so de acrescimo e de so mudar
pelo portao da Firefly (historico do git, revisao), nao de criptografia. Quem tem poder de commit no repositorio consegue escrever uma linha valida.
"""
import argparse, csv, datetime, hashlib, http.client, json, os, re, shutil, socket, ssl, struct, sys, time, urllib.parse

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
CHUNK = 262144                    # 9d.4: tamanho de requisicao das fatias e do canario por Range (65536 canais x 4 B)
WIN_MAIN = 65536
F_BLC1 = 982.0026                 # MHz
MIN_FREE_GB = 15                  # Adendo 9 item 8a
MAX_RANGE_BYTES = 1 << 20         # commit 12: nenhuma leitura Range passa de 1 MiB (a maior fatia/requisicao real e 262144 B); acima disso => PARAR, nunca vira download do arquivo
DEVIATION_ID = 'ADENDO-9f-CANARIO-RANGE'   # prereg_addenda/ADENDO_9f_BLC1.md: canario do id 822710 remontado por Range (md5) no lugar do GET inteiro
FETCH_SCRIPT = 'src/blc1_fetch.py'
FETCH_CURRENT_TAG = 'BLC1_FETCH_ATUAL'      # linha do NOTES (inicio de linha) "BLC1_FETCH_ATUAL: sha256=<64 hex>"; vale a ULTIMA
FETCH_REVOKED_TAG = 'BLC1_FETCH_REVOGADO'   # linhas do NOTES "BLC1_FETCH_REVOGADO: sha256=<64 hex>" (uniao com a lista abaixo)
REVOKED_FETCH_SHA256 = {     # versoes anteriores deste script, REVOGADAS para toda leitura atras do portao (canary, phase1, phase2); o sha deste script nao pode estar aqui
    'da65decc85d203d40ad52bdafa452bda0951213910f67c778bebea3ad0665a6e': 'commits 5 a 11: canario por GET inteiro; check_disk so do --rawdir',
    '82692f065f4e57711322a21272b6232bcffd8ceec1bd9eaf5e6d3fb2d9be428e': 'commit 12: superseded by commit 13 fail-closed fixes (lista de hosts permitidos, canary.json invalidado e com script_sha256, --dry-run fechado)',
    'dd59f1e37351b4db5f019e4513a1b6d9c5391b9919d00bf53da8e937c6e94c77': 'commit 13: superseded by commit 14 fail-closed fixes (AUDITADO ancorado fora de codigo/comentario, fase 1 no portao estrito, adendo novo em qualquer grafia fecha)',
}
CANARY_MAX_AGE_H = 48             # 9c.2
USER_AGENT = 'blc1_fetch/1.0 (seti-case-files; leitura por Range)'
MD5_QUERIES = {                   # 9e.3: filtro de frequencia da API = CENTRO da banda (centros 1024 / 768 / 896 MHz)
    'blc03': (1020, 1030),
    'blc01': (760, 776),
    'blc02': (888, 904),
}
# commit 12 (Adendo 9f): o papel 'canario_GET_inteiro' do plano (fixado, sha do plano inalterado) NAO faz mais GET inteiro: e remontado por Range, como o outro
CANARY_ROLES = {'canario_GET_inteiro': 'range', 'canario_Range': 'range'}
SKIP_ROLES = {'LACUNA'}
TOL = dict(abs_foff_Hz=(3.8147, 0.0001), tsamp_s=(16.777, 0.01), tstart_s=2.0, center_MHz=0.01)   # 9d.3

class Parar(Exception):
    """Regra de parada do pre-registro: nada mais e lido."""

def now_utc():
    return datetime.datetime.now(datetime.timezone.utc)

def utc_z(dt=None):
    """Timestamp ISO-8601 em UTC com 'Z' (ex.: 2026-12-10T08:15:00Z), independente do fuso do relogio da maquina (o Mac do operador esta em MST)."""
    return (dt or now_utc()).astimezone(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')

def parse_utc(s):
    """Le 'Z' ou '+00:00' (python < 3.11 nao le 'Z'); sem fuso explicito => PARAR (nao se adivinha o fuso)."""
    d = datetime.datetime.fromisoformat(str(s).replace('Z', '+00:00'))
    if d.tzinfo is None: raise Parar('timestamp sem fuso (esperado UTC com Z): %r' % (s,))
    return d.astimezone(datetime.timezone.utc)

def read_text(p):
    with open(p, encoding='utf-8') as f:
        return f.read()

def read_bytes(p):
    with open(p, 'rb') as f:
        return f.read()

def load_json(p):
    with open(p, encoding='utf-8') as f:
        return json.load(f)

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
def endpoint_of(u):
    """(host em minusculas, porta) de uma URL http/https; esquema estranho, usuario:senha na URL, porta invalida ou host vazio => PARAR."""
    try: p = urllib.parse.urlsplit(u)
    except ValueError: raise Parar('URL malformada (commit 14, V-3)')
    if p.scheme not in ('http', 'https'): raise Parar('esquema nao suportado: ' + p.scheme)
    if p.username is not None or p.password is not None: raise Parar('URL com usuario/senha recusada')
    try: port = p.port
    except ValueError: raise Parar('porta invalida na URL')
    host = (p.hostname or '').lower()
    if not host: raise Parar('URL sem host')
    return host, (port or (443 if p.scheme == 'https' else 80))

def endpoint3_of(u):
    """commit 14 (W-10): (esquema, host, porta) de uma URL; mesmas recusas do endpoint_of."""
    host, port = endpoint_of(u)
    return urllib.parse.urlsplit(u).scheme, host, port

def fmt_ep(ep):
    return '%s://%s:%d' % ep

def plan_hosts(plan):
    """Commit 13 + 14 (W-10): lista de hosts permitidos = as triplas (esquema, host, porta) das URLs do PLANO fixado (o PLANO_ATUAL do NOTES). So estas
    (o plano real da http://blpd2.ssl.berkeley.edu:80; https na porta 80, ou http em outra porta, => PARAR)."""
    return frozenset(endpoint3_of(r['url']) for r in plan if r.get('url'))

class Net(object):
    def __init__(self, timeout=60, pause=0.0, allowed_hosts=None):
        """allowed_hosts: iteravel de triplas (esquema, host, porta) vindo do plano fixado (plan_hosts). None/vazio => nenhuma conexao e aberta (falha fechada).
        commit 14 (W-10): par (host, porta) sem esquema nao e aceito (PARAR)."""
        self.timeout = timeout; self.pause = pause; self.requests = 0
        al = set()
        for e in (allowed_hosts or ()):
            if not (isinstance(e, tuple) and len(e) == 3 and e[0] in ('http', 'https')): raise Parar('lista de hosts permitidos tem de ser de triplas (esquema, host, porta) (commit 14, W-10): %r' % (e,))
            al.add((e[0], str(e[1]).lower(), int(e[2])))
        self.allowed = frozenset(al)

    def check_host(self, u):
        ep = endpoint3_of(u)
        if not self.allowed: raise Parar('sem lista de hosts permitidos (a do plano fixado): nenhuma conexao e aberta (commit 13)')
        if ep not in self.allowed:
            raise Parar('host %s fora da lista de hosts permitidos (so os do plano fixado: %s) (commit 13/14)' % (fmt_ep(ep), ', '.join(fmt_ep(h) for h in sorted(self.allowed))))
        return ep[1], ep[2]

    def refuse_redirect(self, url, status, hdrs):
        """3xx nunca e seguido. Se o Location aponta para fora da lista de hosts permitidos, a mensagem diz isso (so o host, nunca a URL inteira)."""
        if not 300 <= status < 400: return
        loc = hdrs.get('location', '')
        try: tgt = endpoint3_of(urllib.parse.urljoin(url, loc)) if loc else None
        except (Parar, ValueError): tgt = None          # commit 14 (V-3): Location malformado (ex.: 'http://[bad') => PARAR limpo, nunca traceback
        if tgt is None or tgt not in self.allowed:
            raise Parar('redirecionamento %d para host fora da lista de hosts permitidos (%s): nunca seguido (commit 13)' % (status, '%s:%d' % tgt[1:] if tgt else 'destino ilegivel'))
        raise Parar('redirecionamento %d nunca e seguido (commit 13)' % status)

    def _conn(self, u):
        host, port = self.check_host(u)          # commit 13: lista de hosts permitidos ANTES de abrir qualquer conexao
        p = urllib.parse.urlsplit(u)
        if p.scheme == 'https':
            c = http.client.HTTPSConnection(host, port, timeout=self.timeout, context=ssl.create_default_context())  # https: verificacao de certificado ligada, sempre (as URLs do plano sao http: sem TLS, ver U-5)
        else:
            c = http.client.HTTPConnection(host, port, timeout=self.timeout)
        path = p.path + ('?' + p.query if p.query else '')
        return c, path

    def request(self, method, url, rng=None):
        """SO HEAD (commit 12, falha fechada): nao ha caminho de GET sem Range para dados aqui. Qualquer outro metodo, ou um Range passado a este metodo,
        => PARAR ANTES de abrir conexao; toda leitura de corpo passa por range_get (206 obrigatorio, corpo limitado). Conexao nova a cada chamada; nunca
        segue redirecionamento. Devolve (status, headers_dict_minusculo, corpo_bytes vazio)."""
        if method != 'HEAD' or rng is not None:
            raise Parar('metodo %s%s proibido: so HEAD aqui; GET so por Range via range_get (commit 12)' % (method, ' com Range' if rng else ''))
        if self.pause: time.sleep(self.pause)
        c, path = self._conn(url)
        hd = {'User-Agent': USER_AGENT, 'Accept-Encoding': 'identity', 'Connection': 'close'}
        try:
            c.request('HEAD', path, headers=hd)
            r = c.getresponse()
            hdrs = {k.lower(): v for k, v in r.getheaders()}
            self.requests += 1
            self.refuse_redirect(url, r.status, hdrs)
            return r.status, hdrs, b''
        except Parar:
            raise
        except ssl.SSLError as ex:
            raise Parar('erro TLS (sem fallback, sem -k): %s' % ex.__class__.__name__)
        except (OSError, http.client.HTTPException) as ex:
            raise Parar('falha de rede: %s' % ex.__class__.__name__)
        finally:
            c.close()

    def range_get(self, url, a, b, expected_total=None):
        """Leitura Range (9e, Q4 da Kryptos): confere o status e o Content-Range ANTES de ler o corpo; nunca le mais que (tamanho pedido + 1) bytes;
        resposta 200 (arquivo inteiro) ou corpo maior que o pedido => PARAR sem baixar o resto. Commit 13 (U-1, 9f.3.2): o total do Content-Range tem de ser
        NUMERICO ('*' => PARAR) e, se expected_total vier, IGUAL a ele (antes do corpo ser lido). Devolve (corpo, total)."""
        want = b - a + 1
        if a < 0 or want < 1 or want > MAX_RANGE_BYTES:
            raise Parar('faixa Range %d-%d invalida ou maior que %d B (commit 12): leitura Range nunca vira download do arquivo' % (a, b, MAX_RANGE_BYTES))
        if self.pause: time.sleep(self.pause)
        c, path = self._conn(url)
        try:
            c.request('GET', path, headers={'User-Agent': USER_AGENT, 'Accept-Encoding': 'identity', 'Connection': 'close', 'Range': 'bytes=%d-%d' % (a, b)})
            r = c.getresponse(); h = {k.lower(): v for k, v in r.getheaders()}
            self.requests += 1
            self.refuse_redirect(url, r.status, h)
            if r.status != 206:
                raise Parar('Range %d-%d: status %d (esperado 206) em %s; corpo NAO lido' % (a, b, r.status, url.rsplit('/', 1)[-1]))
            m = re.match(r'bytes (\d+)-(\d+)/(\d+|\*)$', h.get('content-range', ''))
            if not m or int(m.group(1)) != a or int(m.group(2)) != b: raise Parar('Content-Range inesperado: %r; corpo NAO lido' % h.get('content-range'))
            if not m.group(3).isdigit(): raise Parar('Content-Range com total %r (9f.3.2 exige o total exato do arquivo); corpo NAO lido' % m.group(3))
            if expected_total is not None and int(m.group(3)) != int(expected_total):
                raise Parar('Content-Range total %s != %d esperado (9f.3.2); corpo NAO lido' % (m.group(3), int(expected_total)))
            cl = h.get('content-length')
            if cl is not None and cl.isdigit() and int(cl) != want: raise Parar('Content-Length %s != %d pedidos; corpo NAO lido' % (cl, want))
            buf = bytearray()
            while len(buf) < want + 1:
                part = r.read(min(1 << 16, want + 1 - len(buf)))
                if not part: break
                buf += part
            if len(buf) != want: raise Parar('corpo com %s%d B, pedidos %d' % ('mais de ' if len(buf) > want else '', len(buf), want))
            return bytes(buf), int(m.group(3))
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
    """commit 14: lido SEM traducao de fim de linha (newline=''), para que um CR no fim de uma linha AUDITADO fique visivel e a linha nao case o formato exato."""
    p = os.path.join(root, 'NOTES.md')
    if not os.path.exists(p): return ''
    with open(p, encoding='utf-8', newline='') as f:
        return f.read()

def fetch_gate(root, notes):
    """Commit 12: o script SO roda com o seu proprio sha ATUAL (a mesma ideia do adaptador, S-1). O sha do script em execucao E o da copia
    em <root>/src/blc1_fetch.py tem de ser iguais ao da ULTIMA linha 'BLC1_FETCH_ATUAL: sha256=<64 hex>' do NOTES e nao podem estar revogados
    (REVOKED_FETCH_SHA256 + linhas 'BLC1_FETCH_REVOGADO: sha256=<64 hex>'). Antes, qualquer sha presente no NOTES (inclusive o da65decc...)
    passava. Devolve lista de problemas (vazia = ok). Limite: uma copia antiga deste script, rodada por si mesma, nao tem este portao."""
    revoked = dict(REVOKED_FETCH_SHA256); cur = []; bad = []
    for l in notes.splitlines():
        t = l.strip()
        for key, store in ((FETCH_REVOKED_TAG, None), (FETCH_CURRENT_TAG, cur)):
            if t.startswith(key + ':'):
                m = re.match(r'^%s:\s*sha256=([0-9a-f]{64})\s*$' % key, t)
                if m is None: bad.append('linha %s ilegivel no NOTES.md' % key)
                elif store is None: revoked.setdefault(m.group(1), 'NOTES.md')
                else: store.append(m.group(1))
    mine = [('script em execucao', sha256_file(os.path.abspath(__file__)))]
    p = os.path.join(root, FETCH_SCRIPT)
    if os.path.exists(p): mine.append((FETCH_SCRIPT + ' do repositorio', sha256_file(p)))
    for label, sha in mine:
        if sha in revoked: bad.append('%s com sha256 %s... REVOGADO (%s)' % (label, sha[:12], revoked[sha]))
    if not cur: bad.append('NOTES.md sem a linha %s (sha256 do blc1_fetch.py atual)' % FETCH_CURRENT_TAG)
    else:
        if cur[-1] in revoked: bad.append('a linha %s do NOTES.md aponta para sha REVOGADO %s...' % (FETCH_CURRENT_TAG, cur[-1][:12]))
        for label, sha in mine:
            if sha != cur[-1] and sha not in revoked: bad.append('%s com sha256 %s... != %s do NOTES.md (%s...): so o script atual passa' % (label, sha[:12], FETCH_CURRENT_TAG, cur[-1][:12]))
    return bad

PINNED_TAGS = {'data/blc1/blc1_fetch_plan.tsv': 'PLANO_ATUAL', 'data/blc1/header_reference.tsv': 'HEADER_REF_ATUAL'}   # commit 14 (W-4)

def pinned_current(notes, tag):
    """commit 14 (W-4 da Voynich): a ULTIMA linha valida '<TAG>: sha256=<64 hex>' do NOTES: linha inteira, coluna 0, viva (fora de bloco de codigo e de comentario HTML;
    citacao '>' e linha recuada nao comecam com o rotulo e nao contam). Linha na coluna 0 com o rotulo e outro formato => problema (PARAR). Devolve (sha ou None, problemas)."""
    cur = []; bad = []
    for line in notes_live_lines(notes):
        if not line.startswith(tag + ':'): continue
        m = re.fullmatch(r'%s: sha256=([0-9a-f]{64})' % tag, line)
        if m: cur.append(m.group(1))
        else: bad.append('linha %s ilegivel no NOTES.md (formato: "%s: sha256=<64 hex>")' % (tag, tag))
    return (cur[-1] if cur else None), bad

def pinned_problems(notes, rel, sha):
    """problemas do arquivo `rel` (com sha256 `sha`) contra a sua linha *_ATUAL (lista vazia = ok)."""
    tag = PINNED_TAGS[rel]; cur, bad = pinned_current(notes, tag)
    if bad: return ['%s: %s (commit 14, W-4)' % (rel, b) for b in bad]
    if cur is None: return ['%s: NOTES.md sem a linha %s (commit 14, W-4)' % (rel, tag)]
    if sha != cur: return ['%s com sha256 %s... != %s do NOTES.md (%s...): so o atual passa (commit 14, W-4)' % (rel, sha[:12], tag, cur[:12])]
    return []

def check_registered(root, what=('data/blc1/header_reference.tsv', 'data/blc1/blc1_fetch_plan.tsv', 'src/blc1_fetch.py')):
    """9d.3 e Adendo 9: shas registrados no NOTES.md antes de qualquer leitura (e, commit 12, o script so passa se for o ATUAL e nao revogado; commit 14, W-4, o plano e a
    header_reference so passam se forem os da ULTIMA linha PLANO_ATUAL / HEADER_REF_ATUAL, e nao "o sha em qualquer lugar do NOTES"). Devolve lista de faltas."""
    notes = read_notes(root); falta = []
    for w in what:
        p = os.path.join(root, w)
        if not os.path.exists(p): falta.append(w + ' (inexistente)'); continue
        if w in PINNED_TAGS: falta.extend(pinned_problems(notes, w, sha256_file(p))); continue
        if sha256_file(p) not in notes: falta.append(w + ' (sha256 nao registrado em NOTES.md)')
        if w == FETCH_SCRIPT: falta.extend('%s: %s (commit 12)' % (w, x) for x in fetch_gate(root, notes))
    return falta

# commit 14 (V-1 da Kryptos, N2 da Firefly): o formato EXATO da linha AUDITADO. E o formato do 9d.7 ("AUDITADO: <nome>, <data/hora>, PREREG.md sha256 <64 hex>"), com a
# data/hora em UTC com Z e, depois, os shas do adendo em vigor e deste script, cada um com o seu rotulo. A linha inteira tem de casar (re.fullmatch, coluna 0, nada antes nem depois;
# so um '- ' de item de lista e aceito antes do AUDITADO, como nas outras linhas do NOTES e no checklist da Voynich).
AUDITADO_RE = re.compile(r'(?:- )?AUDITADO: (?:Elyra )?(Kryptos|Voynich), (\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?Z), PREREG\.md sha256 ([0-9a-f]{64}), '
                         r'ADENDO_9f_BLC1\.md sha256 ([0-9a-f]{64}), src/blc1_fetch\.py sha256 ([0-9a-f]{64})')
AUDITADO_FORMAT = '[- ]AUDITADO: <Kryptos|Voynich>, <AAAA-MM-DDTHH:MM:SSZ>, PREREG.md sha256 <64 hex>, ADENDO_9f_BLC1.md sha256 <64 hex>, src/blc1_fetch.py sha256 <64 hex>'
_FENCE_RE = re.compile(r'^ {0,3}(`{3,}|~{3,})')

def notes_live_lines(notes):
    """commit 14 (V-1): as linhas do NOTES que estao FORA de bloco de codigo cercado (``` ou ~~~, fecha com a mesma marca de comprimento >= o da abertura) e FORA de comentario
    HTML (<!-- ... -->, inclusive de varias linhas). Uma linha que abre, fecha ou contem um comentario tambem nao vale (nao e uma linha limpa). Bloco sem fechamento ate o fim do
    arquivo: tudo depois da abertura fica de fora (falha fechada). Separa so por '\n': uma linha com CR no fim nao casa o formato exato."""
    out = []; fence = None; in_comment = False
    for line in notes.split('\n'):
        if fence is not None:
            m = _FENCE_RE.match(line)
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not line[m.end():].strip(): fence = None
            continue
        if in_comment:
            if '-->' in line: in_comment = line.rfind('<!--') > line.rfind('-->')
            continue
        m = _FENCE_RE.match(line)
        if m: fence = m.group(1); continue
        if '<!--' in line:
            in_comment = line.rfind('<!--') > line.rfind('-->'); continue
        out.append(line)
    return out

def audited_records(root):
    """{nome: [(utc, pre, adendo, script), ...]} das linhas AUDITADO validas (formato exato, linha viva). A mesma auditora duas vezes conta como UMA auditora."""
    rec = {}
    for line in notes_live_lines(read_notes(root)):
        m = AUDITADO_RE.fullmatch(line)
        if not m: continue
        try: parse_utc(m.group(2))
        except (ValueError, Parar): continue
        rec.setdefault(m.group(1), []).append(m.group(3, 4, 5))
    return rec

ADDENDUM_IN_FORCE = 'prereg_addenda/ADENDO_9f_BLC1.md'     # commit 13 (U-2): o ULTIMO adendo em vigor (fora do PREREG.md); um adendo mais novo na pasta => PARAR ate o script ser atualizado
KNOWN_ADDENDA = ('ADENDO_9_BLC1.md', 'ADENDO_9b_BLC1.md', 'ADENDO_9c_BLC1.md', 'ADENDO_9d_BLC1.md', 'ADENDO_9e_BLC1.md', 'ADENDO_9f_BLC1.md')   # grafia exata
ADDENDUM_ANY_RE = re.compile(r'^adendo', re.I)

def unknown_addenda(root):
    """commit 14 (V-2, N3): todo arquivo de prereg_addenda cujo nome comeca com 'adendo' (sem diferenciar maiusculas) e nao e um dos KNOWN_ADDENDA, na grafia exata, e um
    adendo que este script nao conhece (9g, 9G, 9f2, 10_..., ou ate um '9a' estranho): fecha o portao. Devolve a lista ordenada (vazia = ok)."""
    d = os.path.join(root, 'prereg_addenda')
    return sorted(n for n in (os.listdir(d) if os.path.isdir(d) else []) if ADDENDUM_ANY_RE.match(n) and n not in KNOWN_ADDENDA)

def audit_gate_strict(root):
    """Commit 13 (U-2) + commit 14 (V-1, V-2, V-5). O UNICO portao AUDITADO de toda leitura (phase1, canary, phase2): Kryptos E Voynich, cada uma com ao menos UMA linha no formato
    exato AUDITADO_RE, viva (fora de codigo/comentario), que cite (1) o sha256 do PREREG.md completo, (2) o do ADENDO_9f_BLC1.md e (3) o do blc1_fetch.py EM EXECUCAO. Linha com
    outro sha (o dd59f1e3 do commit 13, o 82692f06 do commit 12, PREREG/9f errado) nao conta; as linhas do 9e (so o PREREG) nao contam. Devolve (ok, motivo)."""
    extra = unknown_addenda(root)
    if extra:
        return False, 'adendo(s) novo(s) ou desconhecido(s) em prereg_addenda (%s): este script so conhece ate o %s; atualizar o script e a auditoria (commit 14)' % (', '.join(extra), os.path.basename(ADDENDUM_IN_FORCE))
    ap = os.path.join(root, ADDENDUM_IN_FORCE)
    if not os.path.exists(ap): return False, 'adendo em vigor ausente: ' + ADDENDUM_IN_FORCE
    pre, add, me = sha256_file(os.path.join(root, 'PREREG.md')), sha256_file(ap), sha256_file(os.path.abspath(__file__))
    rec = audited_records(root)
    found = {n for n, rs in rec.items() if any(r == (pre, add, me) for r in rs)}
    miss = [n for n in ('Kryptos', 'Voynich') if n not in found]
    if miss:
        return False, ('faltam linhas AUDITADO validas de: %s (linha inteira, coluna 0, fora de bloco de codigo e de comentario, no formato "%s", citando o PREREG.md %s..., o %s %s... '
                       'e este blc1_fetch.py %s...) (commit 14)' % (', '.join(miss), AUDITADO_FORMAT, pre[:8], os.path.basename(ADDENDUM_IN_FORCE), add[:8], me[:8]))
    return True, 'ok'

# commit 14: o portao antigo do 9d.7 (audit_gate, so o PREREG) foi REMOVIDO; o adaptador importa audit_gate_strict (W-2b). Um adaptador antigo que importe
# audit_gate falha no import (falha fechada).

def need_audit_gate(args, root):
    """commit 14 (V-5): phase1, canary e phase2 passam TODAS pelo mesmo portao: --audited, portao estrito e registros previos (9d.3 + script ATUAL)."""
    if not args.audited: raise Parar('leitura do servidor de dados exige --audited')
    ok, why = audit_gate_strict(root)
    if not ok: raise Parar('portao de auditoria fechado: ' + why)
    f = check_registered(root)
    if f: raise Parar('registro previo ausente: ' + '; '.join(f))

def free_gb(path):
    os.makedirs(path, exist_ok=True)
    return shutil.disk_usage(path).free / 1e9

def check_disk(*paths):
    """Adendo 9 item 8a + NOTES (Commit 11): o piso de 15 GB vale nos DOIS discos, o dos buffers brutos (--rawdir) e o da saida reduzida
    (--reduced-dir); livre < 15 GB em QUALQUER um => PARAR. Chame sempre com os dois caminhos (o segundo vem de reduced_dir())."""
    if not paths: raise Parar('check_disk sem caminho')
    for path in paths:
        g = free_gb(path)
        if g < MIN_FREE_GB:
            raise Parar('disco livre %.1f GB < %d GB em %s (Adendo 9 item 8a, nos dois discos); buffers brutos nao sao apagados automaticamente: use --phase purge' % (g, MIN_FREE_GB, os.path.basename(os.path.normpath(path)) or path))

def reduced_dir(args, root):
    """diretorio da saida reduzida (runs/, logs, canary.json); padrao a raiz do repositorio."""
    return args.reduced_dir or root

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
    raw = read_bytes(path); sha = hashlib.sha256(raw).hexdigest()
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
    res = dict(utc=utc_z(), stop=stop, notes=notes_out, raw_sha256={'%s/%s' % k: v[0] for k, v in src_sha.items()}, raw_sha_not_in_notes=sha_unreg,
               sources=dict(mac=os.path.relpath(mac_dir, root), box=os.path.relpath(box_dir, root)))
    od = os.path.join(root, 'runs', 'blc1'); os.makedirs(od, exist_ok=True)
    with open(os.path.join(od, 'md5_reconcile.tsv'), 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=cols, delimiter='	', lineterminator='\n'); w.writeheader(); [w.writerow(x) for x in out]
    with open(os.path.join(od, 'md5_reconcile.json'), 'w', encoding='utf-8') as f: json.dump(res, f, indent=1, ensure_ascii=False)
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
    res = load_json(p)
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

def reassemble_canary(net, r, md5_expected, rawdir, logdir):
    """Commit 12 (Adendo 9f): remonta o arquivo-canario INTEIRO so por pedidos Range em blocos de CHUNK (262144 B), todos 206 (range_get: 200, Content-Range
    ou tamanho errado => PARAR sem ler o corpo), confere o total do arquivo, o numero de blocos, o tamanho final e o md5 do arquivo remontado contra o md5
    reconciliado (9e; a mesma fonte que o 9c.2 manda usar para o GET inteiro). Falha fechada: o arquivo so passa a existir (.fil) se o md5 bater; qualquer PARAR
    apaga o parcial e nao grava nada no log de integridade. Devolve (entrada_para_o_canary.json, motivo_da_falha ou None)."""
    url, size, stem = r['url'], int(r['expected_size']), stem_of(r)
    out_dir = os.path.join(rawdir, 'canary'); os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, stem + '.fil'); part = path + '.partial'
    logp = os.path.join(logdir, 'raw_buffers_blc1_canary_%s.sha256' % stem)
    md5 = hashlib.md5(); sh = hashlib.sha256(); nreq = 0; got = 0; lines = []; why = None
    exp_req = -(-size // CHUNK)
    try:
        with open(part, 'wb') as f:
            a = 0
            while a < size:
                b = min(a + CHUNK, size) - 1
                body, total = net.range_get(url, a, b, expected_total=size); nreq += 1
                if total != size: raise Parar('Content-Range total %s != %d no canario %s' % (total, size, stem))
                f.write(body); md5.update(body); sh.update(body); got += len(body)
                lines.append('%s  chunk_%06d_%d-%d' % (hashlib.sha256(body).hexdigest(), nreq - 1, a, b))
                a = b + 1
        if nreq != exp_req: raise Parar('canario Range %s: %d requisicoes != %d esperadas' % (stem, nreq, exp_req))
        if got != size: raise Parar('canario Range %s: %d B remontados != %d B listados' % (stem, got, size))
        if md5.hexdigest() != md5_expected:
            raise Parar('PARAR 9c.2/9f: md5 do canario %s remontado por Range (%s) != md5 reconciliado (%s). Nada mais e lido.' % (stem, md5.hexdigest(), md5_expected))
        os.replace(part, path)
        for l in lines: log_append(logp, l)
        log_append(logp, '%s  %s/%s.fil  bytes=%d requests=%d mode=range' % (sh.hexdigest(), 'canary', stem, got, nreq))
    except Parar as ex:
        why = str(ex)
    finally:
        if os.path.exists(part): os.remove(part)
    m5 = md5.hexdigest()
    return dict(stem=stem, mode='range', result='ok' if why is None else 'falha', reason=why, md5_expected=md5_expected, md5_obtained=m5, md5_ok=(why is None and m5 == md5_expected),
                md5=m5, md5_9e=md5_expected, bytes=got, size_listed=size, blocks=nreq, blocks_expected=exp_req, requests=nreq, sha256=sh.hexdigest(), all_206=(why is None), full_get=False), why

def canary_path(root):
    return os.path.join(root, 'runs', 'blc1', 'canary.json')

def write_json_atomic(path, obj):
    """escreve em <path>.tmp (fsync) e troca por os.replace: o leitor ve o arquivo antigo OU o novo inteiro, nunca um parcial."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    try:
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(obj, f, indent=1); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try: os.remove(tmp)                      # so o proprio arquivo temporario deste script
        except OSError: pass
        raise

def invalidate_canary(root):
    """Commit 13 (B3): no INICIO do canario, qualquer canary.json anterior e posto de lado por rename atomico (canary.json.invalidado-<UTC>; rename nao usa espaco em disco).
    Se o rename falhar, tenta sobrescrever no lugar com ok=false; se nem isso der, PARAR (o canario antigo nao pode continuar valendo). Devolve o caminho de lado ou None."""
    p = canary_path(root)
    if not os.path.lexists(p): return None
    base = '%s.invalidado-%s' % (p, utc_z().replace(':', '')); aside = base; n = 1
    while os.path.lexists(aside): n += 1; aside = '%s-%d' % (base, n)
    try:
        os.replace(p, aside); return aside
    except OSError:
        try:
            write_json_atomic(p, dict(ok=False, state='invalidado', utc=utc_z(), reason='canary.json anterior invalidado no inicio de um novo canario (rename falhou)', results=[]))
            return None
        except OSError:
            raise Parar('nao consegui invalidar o canary.json anterior (rename e sobrescrita falharam): nada e lido')

def phase_canary(args, root, net):
    # commit 13 (B3): o canary.json ANTERIOR e invalidado antes de qualquer leitura (commit 14: depois dos portoes); um canary.json ok=false/'in_progress' o substitui; em QUALQUER
    # excecao (Parar, OSError/disco cheio, Ctrl-C...) o arquivo termina ok=false. So o ultimo save, depois dos dois arquivos conferidos, grava ok=true (e atomico).
    res = dict(utc=utc_z(), route_label=args.route_label, method='range', deviation_id=DEVIATION_ID, chunk=CHUNK, script_sha256=sha256_file(os.path.abspath(__file__)),
               state='in_progress', ok=False, results=[])
    def save(): write_json_atomic(canary_path(root), res)
    # commit 14 (N4): TODOS os portoes e checagens locais ANTES de mexer no canary.json. Se algum fecha, nada e lido e o canary.json (se existir) fica como estava: nenhum
    # canario novo foi tentado, e a fase 2 exige o mesmo portao estrito. So depois o anterior vai de lado e o 'in_progress' (ok=false) o substitui.
    need_audit_gate(args, root)                          # commit 13/14: AUDITADO estrito (PREREG + adendo em vigor + ESTE script), --audited e registros previos
    check_canaries_fixed(load_plan(root))
    md5s = load_md5(root)
    plan = [r for r in load_plan(root) if r['role'] in CANARY_ROLES]
    check_disk(args.rawdir, reduced_dir(args, root))
    invalidate_canary(root)
    save()
    try:
        for r in plan:
            if r['url'] not in md5s:
                res['results'].append(dict(stem=stem_of(r), result='falha', reason='sem md5 reconciliado (9e)')); raise Parar('sem md5 reconciliado (9e) para ' + stem_of(r))
            entry, why = reassemble_canary(net, r, md5s[r['url']], args.rawdir, args.logdir)
            res['results'].append(entry)
            if why: raise Parar(why)                                       # canary.json com ok=false: o canario nao vale
        res['ok'] = True; res['state'] = 'completo'; save()
    except BaseException as ex:
        res['ok'] = False; res['state'] = 'abortado'
        res['reason'] = str(ex) if isinstance(ex, Parar) else 'excecao nao prevista: %s' % ex.__class__.__name__
        try: save()
        except BaseException: pass          # o canary.json 'in_progress' (ok=false) do inicio, ou o ultimo save (sempre ok=false), continua valendo como invalido
        raise
    print('canario OK (%s: os 2 arquivos remontados INTEIROS so por Range, todos 206, md5 conferido; sem GET inteiro) em %s; valido por %d h na rota %r. '
          'Copie os arquivos do canario e os logs para a caixa e rode --phase verify la.' % (DEVIATION_ID, res['utc'], CANARY_MAX_AGE_H, args.route_label))

def canary_valid(root, route_label):
    p = canary_path(root)
    if not os.path.exists(p): raise Parar('canario (fase 0) nao executado')
    try: c = load_json(p)
    except ValueError: raise Parar('canary.json ilegivel: repetir o canario')
    need = dict(ok=bool, state=str, script_sha256=str, utc=str, route_label=str, method=str, deviation_id=str, results=list)     # commit 14 (V-4): campo faltando ou do tipo errado => PARAR
    if isinstance(c, dict):
        bad = sorted(k for k, t in need.items() if not isinstance(c.get(k), t))
        if bad or not all(isinstance(x, dict) for x in c['results']):
            raise Parar('canary.json sem campo(s) ou com tipo errado (%s): repetir o canario (commit 14, V-4)' % (', '.join(bad) or 'results'))
    if not isinstance(c, dict) or c.get('ok') is not True: raise Parar('canario falhou ou nao terminou (ok != true; estado %r)' % (c.get('state') if isinstance(c, dict) else None))
    mine = sha256_file(os.path.abspath(__file__))
    if c.get('state') != 'completo': raise Parar('canario sem state=completo (%r): repetir' % c.get('state'))
    if c.get('script_sha256') != mine:
        raise Parar('canario feito por outro script (script_sha256 %s... != %s... deste script): repetir o canario com o script atual (commit 13)' % (str(c.get('script_sha256'))[:12], mine[:12]))
    rs = c.get('results', [])
    if c.get('method') != 'range' or c.get('deviation_id') != DEVIATION_ID or len(rs) != len(CANARY_ROLES) or \
       not all(x.get('mode') == 'range' and x.get('result') == 'ok' and x.get('md5_ok') is True and x.get('full_get') is False and x.get('md5_expected')
               and x.get('md5_expected') == x.get('md5_obtained') and x.get('blocks') == x.get('blocks_expected') for x in rs):
        raise Parar('canario sem method=range / deviation_id %s / md5 conferido nos dois arquivos (feito por script anterior ao commit 12?): repetir (9c.2, Adendo 9f)' % DEVIATION_ID)
    try: age = (now_utc() - parse_utc(c['utc'])).total_seconds() / 3600
    except ValueError: raise Parar('canary.json com utc ilegivel (%r): repetir o canario (commit 14, V-4)' % c['utc'])
    if age > CANARY_MAX_AGE_H: raise Parar('canario com %.1f h (> %d h): repetir (9c.2)' % (age, CANARY_MAX_AGE_H))
    if c['route_label'] != route_label: raise Parar('rota diferente do canario (%r != %r): repetir (9c.2)' % (c['route_label'], route_label))
    return c

def reconcile_table(root):
    p = os.path.join(root, 'runs', 'blc1', 'md5_reconcile.json')
    if not os.path.exists(p): raise Parar('reconciliacao de md5 (9e) nao executada: rode --phase md5')
    res = load_json(p)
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
    need_audit_gate(args, root)           # 9e.5 + commit 14 (V-5): fase 1 atras do MESMO portao estrito do canario e da fase 2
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
                body, total = net.range_get(r['url'], 0, hl - 1, expected_total=size)       # so os bytes do cabecalho; commit 14 (N1): total do Content-Range = tamanho esperado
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
            f.write('# fase 1 (HEAD + 206 + cabecalho) gerada em %s; nenhum byte espectral lido; parada: %s\n' % (utc_z(), stop or 'nao'))
            w = csv.DictWriter(f, fieldnames=P1_COLS, delimiter='\t', lineterminator='\n'); w.writeheader(); [w.writerow(x) for x in out]
    if stop: raise Parar(stop)
    b = dict(utc=utc_z(), report='runs/blc1/phase1_report.tsv', report_sha256=sha256_file(p), script_sha256=sha256_file(os.path.abspath(__file__)),
             plan_sha256=sha256_file(os.path.join(root, 'data', 'blc1', 'blc1_fetch_plan.tsv')), header_ref_sha256=sha256_file(os.path.join(root, 'data', 'blc1', 'header_reference.tsv')), n_files=len(out))
    write_json_atomic(phase1_binding_path(root), b)                                   # commit 14 (W-5): amarra o relatorio a este script, ao plano e a referencia
    log_append(os.path.join(args.logdir, PHASE1_BINDING_LOG), json.dumps(b, sort_keys=True))
    print('fase 1 OK: %d arquivos; relatorio em runs/blc1/phase1_report.tsv (sha256 %s..., amarrado em runs/blc1/phase1_binding.json)' % (len(out), b['report_sha256'][:12]))

PHASE1_BINDING_LOG = 'blc1_phase1_binding.log'    # commit 14 (W-5): log so de acrescimo (em --logdir) com cada amarracao gravada pela fase 1
P1_WINCOL = 'windows(ch_c,lo,first_offset,stride,length)'

def phase1_binding_path(root):
    return os.path.join(root, 'runs', 'blc1', 'phase1_binding.json')

def load_phase1(root):
    """commit 14 (W-5 da Voynich): o relatorio da fase 1 so vale se o sha256 dele for o do phase1_binding.json gravado pela fase 1 DESTE script, com o plano e a
    header_reference de agora. Limite: o binding e um arquivo local, sem assinatura; a defesa real e o recalculo dos offsets em phase2_requests."""
    p = os.path.join(root, 'runs', 'blc1', 'phase1_report.tsv')
    if not os.path.exists(p): raise Parar('fase 1 nao executada')
    bp = phase1_binding_path(root)
    if not os.path.exists(bp): raise Parar('fase 1 sem amarracao (runs/blc1/phase1_binding.json): rode a fase 1 com este script (commit 14, W-5)')
    try: b = load_json(bp)
    except ValueError: raise Parar('phase1_binding.json ilegivel: repetir a fase 1 (commit 14, W-5)')
    keys = ('report_sha256', 'script_sha256', 'plan_sha256', 'header_ref_sha256')
    if not isinstance(b, dict) or not all(isinstance(b.get(k), str) for k in keys): raise Parar('phase1_binding.json sem campos: repetir a fase 1 (commit 14, W-5)')
    now = dict(report_sha256=sha256_file(p), script_sha256=sha256_file(os.path.abspath(__file__)), plan_sha256=sha256_file(os.path.join(root, 'data', 'blc1', 'blc1_fetch_plan.tsv')),
               header_ref_sha256=sha256_file(os.path.join(root, 'data', 'blc1', 'header_reference.tsv')))
    bad = [k for k in keys if b[k] != now[k]]
    if bad: raise Parar('relatorio da fase 1 nao amarrado (%s diferente do phase1_binding.json): repetir a fase 1 com este script (commit 14, W-5)' % ', '.join(bad))
    txt = read_text(p)
    if 'parada: nao' not in txt.splitlines()[0]: raise Parar('fase 1 terminou com PARAR')
    return {r['stem']: r for r in read_tsv(p)}

def phase2_requests(root, rows, p1):
    """commit 14 (W-5): os pedidos da fase 2 sao RECALCULADOS de forma deterministica a partir do plano (janelas, n_int, hdr_len), da header_reference (compare_header)
    e do cabecalho que a fase 1 leu (colunas do relatorio); a coluna de janelas do relatorio tem de ser IGUAL a recalculada. Devolve {stem: [(tag, first, stride, length, n_int)]}."""
    ref = load_ref(root); out = {}
    for r in rows:
        stem = stem_of(r); row = p1.get(stem)
        if row is None: raise Parar('arquivo fora da fase 1: ' + stem)
        if row.get('status') != 'ok': raise Parar('fase 1 sem status ok para %s (commit 14, W-5)' % stem)
        try:
            hd = dict(nchans=int(row['nchans']), nbits=int(row['nbits']), nifs=int(row['nifs']), fch1=float(row['fch1']), foff=float(row['foff']),
                      tsamp=float(row['tsamp']), tstart=float(row['tstart']))
            hlen = int(row['hdr_len']); nint = int(r['n_int'])
            rf = ref[(r['band'], r['utc_start'])]
        except (KeyError, ValueError, TypeError) as ex:
            raise Parar('relatorio da fase 1 ilegivel para %s (%s) (commit 14, W-5)' % (stem, ex.__class__.__name__))
        err = compare_header(hd, hlen, rf, r['hdr_len_expected'])
        if err: raise Parar('cabecalho do relatorio da fase 1 diverge da referencia em %s: %s (commit 14, W-5)' % (stem, '; '.join(err)))
        if str(row.get('n_int')) != str(nint): raise Parar('n_int do relatorio (%s) != plano (%d) em %s (commit 14, W-5)' % (row.get('n_int'), nint, stem))
        fields = []; wins = []
        for tag, fc, nw in parse_windows(r['windows']):
            w = window_offsets(hd, hlen, fc, nw)
            fields.append('%s:%s' % (tag, ('%d,%d,%d,%d,%d' % (w['ch_c'], w['lo'], w['first'], w['stride'], w['length'])) if w['status'] == 'ok' else 'indeterminado_borda'))
            if w['status'] == 'ok': wins.append((tag, w['first'], w['stride'], w['length'], nint))
        if ' '.join(fields) != row.get(P1_WINCOL, ''):
            raise Parar('janelas do relatorio da fase 1 != recalculadas do plano e do cabecalho em %s (commit 14, W-5)' % stem)
        out[stem] = wins
    return out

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
    need_audit_gate(args, root)                          # commit 13 (U-2) / 14
    unverifiable = recheck_header_reference(root)
    canary_valid(root, args.route_label)
    p1 = load_phase1(root); plan = load_plan(root)
    rows = readable_rows(plan, args.only)
    rows, _dropped = apply_reconcile(root, rows, plan, args.only)
    if args.limit_files: rows = rows[:args.limit_files]
    skipped_unref = [stem_of(r) for r in rows if (r['band'], r['utc_start']) in unverifiable]
    rows = [r for r in rows if (r['band'], r['utc_start']) not in unverifiable]
    if skipped_unref: print('referencia nao verificavel (9e Q1): NAO lidos na fase 2:', ', '.join(skipped_unref))
    reqs = phase2_requests(root, rows, p1)                       # commit 14 (W-5): recalculados; nada e pedido fora deles
    allowed = {stem: {(first + i * stride, length) for _t, first, stride, length, n in ws for i in range(n)} for stem, ws in reqs.items()}
    n_slices = 0
    for r in rows:
        stem = stem_of(r)
        check_disk(args.rawdir, reduced_dir(args, root))
        logp = os.path.join(args.logdir, 'raw_buffers_blc1_%s.sha256' % stem)
        done = set()
        if os.path.exists(logp):
            for l in read_text(logp).splitlines(): done.add(l.split()[1]) if len(l.split()) >= 2 else None
        for tag, first, stride, length, nint in reqs[stem]:
            for i in range(nint):
                rel = '%s/%s/int_%04d.bin' % (stem, tag, i)
                path = os.path.join(args.rawdir, rel)
                if rel in done and os.path.exists(path): continue
                off = first + i * stride
                if (off, length) not in allowed[stem]: raise Parar('pedido %d+%d fora dos recalculados para %s (commit 14, W-5)' % (off, length, stem))
                a, _ = net.range_get(r['url'], off, off + length - 1, expected_total=int(r['expected_size']))
                b, _ = net.range_get(r['url'], off, off + length - 1, expected_total=int(r['expected_size']))           # segunda leitura, conexao nova (9b.3 c)
                sa, sb = hashlib.sha256(a).hexdigest(), hashlib.sha256(b).hexdigest()
                if sa != sb: raise Parar('PARAR 9b.3(c): duas leituras de %s diferem (offset %d)' % (rel, off))
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, 'wb') as f: f.write(a)
                log_append(logp, '%s  %s  offset=%d length=%d' % (sa, rel, off, length)); n_slices += 1
                if n_slices % 200 == 0: check_disk(args.rawdir, reduced_dir(args, root))
    print('fase 2: %d fatias novas (cada uma lida 2x, sha256 iguais); logs em %s. Rode --phase verify na caixa apos a transferencia.' % (n_slices, args.logdir))

# ---------------------------------------------------------------- verify / purge
def iter_log_entries(logdir, include_chunks=False):
    """gera (arquivo_de_log, sha, caminho_relativo, info_extra) das entradas dos logs de integridade.
    Fatias/canarios: '<sha>  <rel>  offset=.. length=..'; por requisicao do canario Range: '<sha>  chunk_<n>_<a>-<b>'."""
    if not os.path.isdir(logdir): return
    for fn in sorted(os.listdir(logdir)):
        if fn.startswith('raw_buffers_blc1_') and fn.endswith('.sha256'):
            for l in read_text(os.path.join(logdir, fn)).splitlines():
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
    line = 'opcoes do operador: phase=%s only=%s limit_files=%s route_label=%r script_sha256=%s%s' % (args.phase, ','.join(sorted(only)) if only else 'todos', args.limit_files or 'sem limite', args.route_label, sha256_file(os.path.abspath(__file__)),
          '  => EXECUCAO EXPLORATORIA: nao entra no veredito (registrar no NOTES.md com motivo)' if explor else '')
    print(line)
    # Decisoes pos-auditoria do commit 4 (f): a mesma linha vai tambem para um log de integridade so de acrescimo (log_append),
    # exceto em --dry-run, que nao escreve nenhum arquivo. Nome fora do padrao raw_buffers_blc1_*.sha256: verify/purge/retomada da fase 2 nao leem este arquivo.
    if not args.dry_run and args.phase:
        log_append(os.path.join(args.logdir, OPERATOR_LOG), '%s  %s' % (utc_z(), line))
    return explor


# ---------------------------------------------------------------- dry-run
def _free_of_existing(path):
    """dry-run: nao cria diretorio; mede o primeiro ancestral que existe."""
    p = os.path.abspath(path)
    while not os.path.exists(p) and os.path.dirname(p) != p: p = os.path.dirname(p)
    return shutil.disk_usage(p).free / 1e9

def dry_run(args, root):
    plan = load_plan(root); rows = readable_rows(plan, args.only)
    print('PLANO (--dry-run: nenhuma conexao, nenhum arquivo escrito)')
    print('  linhas no plano: %d (lacuna: %d; canarios: %d; nao confirmados: %d)' % (len(plan), sum(r['role'] in SKIP_ROLES for r in plan), sum(r['role'] in CANARY_ROLES for r in plan),
          sum(r['url_status'].startswith('NAO_CONFIRMADA') for r in plan)))
    print('  md5 (9e, offline): consultas de banda'); [print('    %s: %s' % (k, query_url(k))) for k in MD5_QUERIES]
    for r in plan:
        if r['role'] in CANARY_ROLES:
            sz = int(r['expected_size']); print('  canario %-20s %s  %d B  %s' % (r['role'], stem_of(r), sz, 'remontado so por Range, %d requisicoes de %d B, md5 conferido (sem GET inteiro; %s)' % (-(-sz // CHUNK), CHUNK, DEVIATION_ID)))
    tot = 0; reqs = 0
    by = {}
    for r in rows:
        b = int(r['slice_bytes_per_pass']); tot += b; reqs += 2 * sum(1 for _ in parse_windows(r['windows'])) * int(r['n_int'])
        by.setdefault(r['role'], [0, 0]); by[r['role']][0] += 1; by[r['role']][1] += b
    for k, (n, b) in sorted(by.items()): print('  fase 2 %-22s %3d arquivos  %.3f GB/passada' % (k, n, b / 1e9))
    print('  fase 2 total: %d arquivos, %.3f GB por passada, %.3f GB com a leitura dupla, %d requisicoes Range' % (len(rows), tot / 1e9, 2 * tot / 1e9, reqs))
    print('  portao ESTRITO de phase1, canary e phase2 (commit 14: linha AUDITADO inteira, coluna 0, fora de codigo/comentario, de Kryptos E Voynich, citando o PREREG.md, o %s e ESTE script): %s'
          % (os.path.basename(ADDENDUM_IN_FORCE), audit_gate_strict(root)[1]))
    print('  formato exato da linha AUDITADO: %s  (texto sem autenticacao: vale pelo NOTES so de acrescimo e pelo portao da Firefly, nao por criptografia)' % AUDITADO_FORMAT)
    print('  registros previos faltando em NOTES.md: %s' % (check_registered(root) or 'nenhum'))
    hosts = plan_hosts(plan)
    nhttp = sum(1 for r in plan if r.get('url', '').startswith('http://')); nhttps = sum(1 for r in plan if r.get('url', '').startswith('https://'))
    print('  URLs do plano: %d http, %d https. %s' % (nhttp, nhttps, 'ATENCAO (U-5): as de dados sao http puro, o TLS NAO protege o caminho; a defesa e o md5 (mesma origem, 9e.6/9f.4) e a leitura dupla das fatias.' if nhttp else 'TLS verificado em todas.'))
    print('  hosts permitidos (so os do plano fixado, com esquema; qualquer outro, ou redirecionamento para fora => PARAR): %s' % (', '.join(fmt_ep(h) for h in sorted(hosts)) or 'nenhum'))
    bad = fetch_gate(root, read_notes(root))
    print('  portao do script (BLC1_FETCH_ATUAL e revogados; commit 13: falha o --dry-run): %s' % ('; '.join(bad) or 'ok'))
    if bad: raise Parar('--dry-run: o script nao pode rodar (revogado ou diferente do BLC1_FETCH_ATUAL do NOTES): ' + '; '.join(bad))
    print('  disco: minimo livre %d GB nos DOIS discos (commit 12): %s (hoje %.1f GB) e a saida reduzida %s (hoje %.1f GB)' % (MIN_FREE_GB, 'rawdir', _free_of_existing(args.rawdir), 'reduced-dir', _free_of_existing(reduced_dir(args, root))))

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--phase', choices=['md5', 'canary', 'phase1', 'phase2', 'verify', 'purge'])
    ap.add_argument('--dry-run', action='store_true', help='so imprime o plano; nenhuma rede, nenhuma escrita')
    ap.add_argument('--audited', action='store_true', help='confirma o portao de auditoria (alem de checar NOTES.md)')
    ap.add_argument('--route-label', default='', help='rotulo da rota/rede (ex.: mac-firefly-casa); o canario vale so para o mesmo rotulo, 48 h')
    ap.add_argument('--rawdir', default=os.path.join(ROOT, 'blc1_raw'))
    ap.add_argument('--logdir', default=os.path.join(ROOT, 'data'))
    ap.add_argument('--reduced-dir', default=None, help='diretorio da saida reduzida (commit 12): o piso de 15 GB tambem vale aqui; padrao a raiz do repositorio (--root)')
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
        net = Net(pause=args.pause, allowed_hosts=plan_hosts(load_plan(root)))        # commit 13: so os hosts do plano fixado
        {'md5': phase_md5, 'canary': phase_canary, 'phase1': phase1, 'phase2': phase2, 'verify': phase_verify, 'purge': phase_purge}[args.phase](args, root, net)
        return 0
    except Parar as ex:
        print('PARAR: %s' % ex, file=sys.stderr)
        return 3

if __name__ == '__main__':
    sys.exit(main())

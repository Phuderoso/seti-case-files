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
Commit 15 (endurecimento, sem mudanca de metodo; W-15..W-21 da Voynich, K14-1..K14-5 da Kryptos, G-2/G-4/G-6 da Firefly ao commit 14): (1, W-17/K14-1) a linha AUDITADO
fixa o CONJUNTO auditado inteiro: alem do PREREG.md, do 9f e deste script, cita o sha do adaptador (src/cse_realdata_adapter.py), do plano e da header_reference; o formato e
EXATO (sem "- " e sem "Elyra " opcionais; segundos obrigatorios; G-4/G-6) e de proposito incompativel com as linhas do commit 14; PLANO_REVOGADO / HEADER_REF_REVOGADO existem, e
um sha revogado (ou um ATUAL ja substituido) nunca volta a valer como ATUAL; TODAS as linhas *_ATUAL / *_REVOGADO passam pelo mesmo rastreador, e uma delas escondida (em codigo,
comentario, citacao, <pre> ou <details>) ou fora do formato => PARAR; (2, W-15) a data/hora da linha AUDITADO tem de existir, nao pode estar no futuro (folga de 10 min) nem ser
anterior ao 9f; (3, W-16) <pre>, <details> (e outros blocos HTML) e a continuacao preguicosa de uma citacao nao contam; (4, W-18) canario datado no futuro => PARAR;
(5, W-20) relatorio, amarracao, canary.json, logs e fatias nunca sao escritos atraves de symlink (lstat + O_NOFOLLOW); (6, W-21) qualquer arquivo ou pasta em prereg_addenda/, em
qualquer nivel, que nao seja um dos adendos conhecidos (grafia exata) fecha o portao, e o nome e normalizado (NFKC, confusiveis, largura zero) para dizer se e um adendo/addendum novo;
(7, W-19/K14-2/G-2) a fase 1 grava na amarracao, por arquivo, o sha256 dos bytes do cabecalho e os campos lidos; a fase 2 exige relatorio = amarracao = recalculo SEM tolerancia (0
GETs se algo diverge), rele o cabecalho de cada arquivo por Range (bytes 0..hdr_len-1) ANTES do primeiro GET de dado e exige os mesmos bytes; os pedidos de dado so passam se forem
EXATAMENTE as janelas do plano recalculadas a partir desse cabecalho relido (conjunto independente do relatorio).
LIMITE (dito tambem no NOTES e no README): a linha AUDITADO e TEXTO SEM AUTENTICACAO. Nao ha assinatura: a integridade dela vem so de o NOTES.md ser so de acrescimo e de so mudar
pelo portao da Firefly (historico do git, revisao), nao de criptografia. Quem tem poder de commit no repositorio consegue escrever uma linha valida.
"""
import argparse, csv, datetime, errno, hashlib, http.client, json, os, re, shutil, socket, ssl, struct, sys, time, unicodedata, urllib.parse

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
    'de27615a8de219074416c0a48e0d40387719875bfce1e931917d76c66876f9b7': 'commit 14: superseded by commit 15 fail-closed fixes (AUDITADO fixa o conjunto auditado inteiro, fase 2 sem tolerancia com o cabecalho relido, sem symlink, adendo em qualquer nivel)',
}
ADAPTER_SCRIPT = 'src/cse_realdata_adapter.py'
PLAN_REL = 'data/blc1/blc1_fetch_plan.tsv'
REF_REL = 'data/blc1/header_reference.tsv'
REVOKED_PLAN_SHA256 = {       # commit 15 (W-17): versoes anteriores do plano; nunca voltam a valer como PLANO_ATUAL
    'f6addeaf4f97a74d84eeb077eeab220ba59ef7e4a715bfef4ed338db7118ee06': 'commit 3 (Adendo 9d): substituido pelo plano do commit 4 (Adendo 9e)',
}
REVOKED_HEADER_REF_SHA256 = {  # commit 15 (W-17): versoes anteriores da header_reference
    '1a2a1f923a8ff230d5cac073479635ab34f81a633f9687232e079709853a9b75': 'commit 3 (Adendo 9d): substituida pela do commit 4 (Adendo 9e, colunas *_source)',
}
CLOCK_SKEW_S = 600                # commit 15 (W-15/W-18): folga de relogio aceita para "no futuro" (10 min)
AUDIT_MIN_UTC = '2026-12-10T08:22:00Z'   # commit 15 (W-15): o 9f e de 2026-12-10 01:22 (America/Vancouver); lido na hora mais cedo possivel (UTC-7), uma linha AUDITADO anterior nao vale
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

def pin_tag_problems(notes):
    """commit 15 (K14-1 da Kryptos, W-17): toda linha com cara de *_ATUAL / *_REVOGADO ('<ROTULO>: sha256=<64 hex>', em qualquer grafia de espacos/caixa, depois de NFKC) que
    NAO seja uma linha viva exata na coluna 0 (fora de codigo, comentario, citacao, <pre>, <details>) e uma linha ESCONDIDA ou torta: PARAR. Assim um ADAPTADOR_ATUAL (ou PLANO_ATUAL...)
    dentro de <!-- --> ou de ``` nao consegue nem abrir nem fechar em silencio. Devolve a lista de problemas (vazia = ok)."""
    live = _live_flags(notes); bad = []
    for i, line in enumerate(notes.split('\n')):
        norm = ''.join(ch for ch in unicodedata.normalize('NFKC', line).translate(_CONFUSABLES) if unicodedata.category(ch) != 'Cf')   # cirilico, largura zero, BOM, fullwidth
        if not _PIN_ANY_RE.search(norm): continue
        if live[i] and _PIN_EXACT_RE.fullmatch(line): continue
        bad.append('linha %d do NOTES.md com rotulo *_ATUAL/*_REVOGADO escondida (codigo, comentario, citacao, bloco HTML) ou fora do formato "<ROTULO>: sha256=<64 hex>" na coluna 0 (commit 15, K14-1)' % (i + 1))
    return bad

def pinned_state(notes, cur_tag, rev_tag, code_revoked=None):
    """commit 15 (W-17): estado de um par de rotulos (<X>_ATUAL, <X>_REVOGADO) do NOTES, lido SO das linhas vivas (notes_live_lines) e no formato exato '<TAG>: sha256=<64 hex>'
    na coluna 0. Revogados = lista do codigo + linhas <X>_REVOGADO + todo ATUAL que foi substituido depois por outro ATUAL (um ATUAL antigo nunca volta). Vale a ULTIMA linha ATUAL;
    se ela estiver revogada => problema. Linha viva com o rotulo e outro formato => problema. Devolve (atual ou None, {sha: motivo}, problemas)."""
    revoked = dict(code_revoked or {}); cur = []; bad = []
    for line in notes_live_lines(notes):
        for tag in (rev_tag, cur_tag):
            if not line.startswith(tag + ':'): continue
            m = re.fullmatch(r'%s: sha256=([0-9a-f]{64})' % tag, line)
            if m is None: bad.append('linha %s ilegivel no NOTES.md (formato: "%s: sha256=<64 hex>")' % (tag, tag))
            elif tag == rev_tag: revoked.setdefault(m.group(1), 'NOTES.md (%s)' % rev_tag)
            else: cur.append(m.group(1))
    for i, s in enumerate(cur):
        if any(t != s for t in cur[i + 1:]): revoked.setdefault(s, '%s anterior, substituido no NOTES.md: um ATUAL antigo nunca volta (commit 15)' % cur_tag)
    last = cur[-1] if cur else None
    if last is not None and last in revoked: bad.append('a linha %s do NOTES.md aponta para sha REVOGADO %s... (%s)' % (cur_tag, last[:12], revoked[last]))
    return last, revoked, bad

def fetch_gate(root, notes):
    """Commit 12: o script SO roda com o seu proprio sha ATUAL (a mesma ideia do adaptador, S-1). O sha do script em execucao E o da copia
    em <root>/src/blc1_fetch.py tem de ser iguais ao da ULTIMA linha 'BLC1_FETCH_ATUAL: sha256=<64 hex>' do NOTES e nao podem estar revogados
    (REVOKED_FETCH_SHA256 + linhas 'BLC1_FETCH_REVOGADO: sha256=<64 hex>'). Commit 15: lido pelo mesmo rastreador (pinned_state), linha escondida => PARAR.
    Devolve lista de problemas (vazia = ok). Limite: uma copia antiga deste script, rodada por si mesma, nao tem este portao."""
    cur, revoked, bad = pinned_state(notes, FETCH_CURRENT_TAG, FETCH_REVOKED_TAG, REVOKED_FETCH_SHA256)
    bad = list(bad) + pin_tag_problems(notes)
    mine = [('script em execucao', sha256_file(os.path.abspath(__file__)))]
    p = os.path.join(root, FETCH_SCRIPT)
    if os.path.exists(p): mine.append((FETCH_SCRIPT + ' do repositorio', sha256_file(p)))
    for label, sha in mine:
        if sha in revoked: bad.append('%s com sha256 %s... REVOGADO (%s)' % (label, sha[:12], revoked[sha]))
    if cur is None: bad.append('NOTES.md sem a linha %s (sha256 do blc1_fetch.py atual)' % FETCH_CURRENT_TAG)
    else:
        for label, sha in mine:
            if sha != cur: bad.append('%s com sha256 %s... != %s do NOTES.md (%s...): so o script atual passa' % (label, sha[:12], FETCH_CURRENT_TAG, cur[:12]))
    return bad

PINNED = {PLAN_REL: ('PLANO_ATUAL', 'PLANO_REVOGADO', REVOKED_PLAN_SHA256),                  # commit 14 (W-4) + commit 15 (W-17: *_REVOGADO)
          REF_REL: ('HEADER_REF_ATUAL', 'HEADER_REF_REVOGADO', REVOKED_HEADER_REF_SHA256)}
PINNED_TAGS = {rel: v[0] for rel, v in PINNED.items()}

def pinned_current(notes, tag):
    """commit 14 (W-4): a ULTIMA linha valida '<TAG>: sha256=<64 hex>' (linha viva, coluna 0). Commit 15: via pinned_state (revogados e ATUAL substituido contam).
    Devolve (sha ou None, problemas)."""
    rev = {v[0]: v for v in PINNED.values()}.get(tag, (tag, tag.replace('_ATUAL', '_REVOGADO'), {}))
    cur, _revoked, bad = pinned_state(notes, rev[0], rev[1], rev[2])
    return cur, bad

def pinned_problems(notes, rel, sha):
    """problemas do arquivo `rel` (com sha256 `sha`) contra a sua linha *_ATUAL e os *_REVOGADO (lista vazia = ok)."""
    tag, rtag, code = PINNED[rel]; cur, revoked, bad = pinned_state(notes, tag, rtag, code)
    if bad: return ['%s: %s (commit 14/15, W-4/W-17)' % (rel, b) for b in bad]
    if sha in revoked: return ['%s com sha256 %s... REVOGADO (%s; %s/%s) (commit 15, W-17)' % (rel, sha[:12], revoked[sha], tag, rtag)]
    if cur is None: return ['%s: NOTES.md sem a linha %s (commit 14, W-4)' % (rel, tag)]
    if sha != cur: return ['%s com sha256 %s... != %s do NOTES.md (%s...): so o atual passa (commit 14, W-4)' % (rel, sha[:12], tag, cur[:12])]
    return []

def check_registered(root, what=(REF_REL, PLAN_REL, 'src/blc1_fetch.py')):
    """9d.3 e Adendo 9: shas registrados no NOTES.md antes de qualquer leitura (e, commit 12, o script so passa se for o ATUAL e nao revogado; commit 14, W-4, o plano e a
    header_reference so passam se forem os da ULTIMA linha PLANO_ATUAL / HEADER_REF_ATUAL; commit 15, W-17: e nao revogados, com linha escondida => PARAR). Devolve lista de faltas."""
    notes = read_notes(root); falta = []
    hidden = pin_tag_problems(notes)
    if hidden: falta.extend(hidden)
    for w in what:
        p = os.path.join(root, w)
        if not os.path.exists(p): falta.append(w + ' (inexistente)'); continue
        if w in PINNED: falta.extend(x for x in pinned_problems(notes, w, sha256_file(p)) if x not in falta); continue
        if sha256_file(p) not in notes: falta.append(w + ' (sha256 nao registrado em NOTES.md)')
        if w == FETCH_SCRIPT: falta.extend('%s: %s (commit 12)' % (w, x) for x in fetch_gate(root, notes) if x not in hidden)
    return falta

# commit 15 (W-17/K14-1, G-4, G-6): o formato EXATO da linha AUDITADO. Fixa o conjunto auditado INTEIRO: PREREG.md, o adendo em vigor (9f), este script, o adaptador,
# o plano e a header_reference. Uma linha so, na coluna 0, sem nada antes nem depois (nem "- ", nem "Elyra "), data/hora em UTC com segundos e 'Z'. O regex e GERADO a partir
# do formato impresso (AUDITADO_FORMAT), entao o que o --dry-run mostra e exatamente o que o portao aceita. De proposito incompativel com as linhas do commit 14 (que nao
# citam adaptador, plano e header_reference): nenhuma linha antiga vale.
AUDITED_FILES = ('PREREG.md', 'prereg_addenda/ADENDO_9f_BLC1.md', FETCH_SCRIPT, ADAPTER_SCRIPT, PLAN_REL, REF_REL)
AUDITADO_FORMAT = ('AUDITADO: <Kryptos|Voynich>, <AAAA-MM-DDTHH:MM:SSZ>, PREREG.md sha256 <64 hex>, ADENDO_9f_BLC1.md sha256 <64 hex>, src/blc1_fetch.py sha256 <64 hex>, '
                   'src/cse_realdata_adapter.py sha256 <64 hex>, data/blc1/blc1_fetch_plan.tsv sha256 <64 hex>, data/blc1/header_reference.tsv sha256 <64 hex>')
_AUDIT_PH = {'<Kryptos|Voynich>': '(Kryptos|Voynich)', '<AAAA-MM-DDTHH:MM:SSZ>': r'(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)', '<64 hex>': '([0-9a-f]{64})'}
AUDITADO_RE = re.compile(''.join(_AUDIT_PH.get(t, re.escape(t)) for t in re.split(r'(<Kryptos\|Voynich>|<AAAA-MM-DDTHH:MM:SSZ>|<64 hex>)', AUDITADO_FORMAT) if t))
_FENCE_RE = re.compile(r'^ {0,3}(`{3,}|~{3,})')
_HTML_BLOCK_TAGS = ('pre', 'details', 'div', 'script', 'style', 'textarea', 'table', 'summary', 'blockquote', 'template', 'noscript')   # ate a tag de fechamento
_HTML_TAG_RE = re.compile(r'<\s*(/?)\s*([A-Za-z][A-Za-z0-9-]*)')
_HTML_START_RE = re.compile(r'^ {0,3}<[/!?]?[A-Za-z]')
_QUOTE_RE = re.compile(r'^ {0,3}>')
_PIN_EXACT_RE = re.compile(r'(BLC1_FETCH|ADAPTADOR|PLANO|HEADER_REF)_(ATUAL|REVOGADO): sha256=[0-9a-f]{64}')
_PIN_ANY_RE = re.compile(r'(BLC1_FETCH|ADAPTADOR|PLANO|HEADER_REF)_(ATUAL|REVOGADO)\s*:\s*sha256\s*=\s*[0-9a-f]{16}', re.I)   # um sha de verdade (a prosa "<64 hex>" nao casa)

def _live_flags(notes):
    """commit 14 (V-1) + commit 15 (W-16): para cada linha do NOTES (separado so por '\n'), True se ela esta VIVA: fora de bloco de codigo cercado (``` ou ~~~, fecha com a mesma
    marca de comprimento >= o da abertura), fora de comentario HTML (<!-- -->, inclusive de varias linhas; linha que abre, fecha ou contem um comentario nao vale), fora de bloco
    HTML (<pre>, <details>, <div>, ... ate a tag de fechamento correspondente, mesmo com linhas em branco no meio; tag aberta em qualquer ponto da linha conta; qualquer outra
    linha que comeca com '<tag' abre um bloco HTML ate a linha em branco, como no CommonMark) e fora de citacao ('>' e as linhas de continuacao preguicosa que a seguem ate a linha
    em branco). Bloco sem fechamento ate o fim do arquivo: tudo depois fica de fora (falha fechada)."""
    flags = []; fence = None; in_comment = False; html = []; html_para = False; quote = False
    for line in notes.split('\n'):
        live = False
        if fence is not None:
            m = _FENCE_RE.match(line)
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not line[m.end():].strip(): fence = None
        elif in_comment:
            if '-->' in line: in_comment = line.rfind('<!--') > line.rfind('-->')
        elif html:
            for close, name in _HTML_TAG_RE.findall(line):
                name = name.lower()
                if name not in _HTML_BLOCK_TAGS: continue
                if not close: html.append(name)
                elif name in html:
                    while html and html.pop() != name: pass
        elif html_para and line.strip():
            pass
        elif quote and line.strip():
            pass
        else:
            html_para = quote = False
            m = _FENCE_RE.match(line)
            tags = [(c, n.lower()) for c, n in _HTML_TAG_RE.findall(line) if n.lower() in _HTML_BLOCK_TAGS]
            if m: fence = m.group(1)
            elif '<!--' in line or '-->' in line: in_comment = line.rfind('<!--') > line.rfind('-->')
            elif tags:
                for close, name in tags:
                    if not close: html.append(name)
                    elif name in html:
                        while html and html.pop() != name: pass
            elif _HTML_START_RE.match(line): html_para = True
            elif _QUOTE_RE.match(line): quote = True
            else: live = True
        flags.append(live)
    return flags

def notes_live_lines(notes):
    """as linhas VIVAS do NOTES (ver _live_flags): so elas podem conter linhas AUDITADO e *_ATUAL / *_REVOGADO que valem. Uma linha com CR no fim nao casa o formato exato."""
    return [l for l, ok in zip(notes.split('\n'), _live_flags(notes)) if ok]

def audit_utc_problem(s, now=None):
    """commit 15 (W-15, G-6): a data/hora da linha AUDITADO tem de EXISTIR (AAAA-MM-DDTHH:MM:SSZ; hora 24, segundo 60, 30/02 nao), nao pode estar no futuro (folga de
    CLOCK_SKEW_S) nem ser anterior ao adendo em vigor (AUDIT_MIN_UTC). Devolve None (ok) ou o motivo."""
    try: d = datetime.datetime.strptime(s, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc)
    except ValueError: return 'data/hora inexistente'
    now = now or now_utc()
    if d > now + datetime.timedelta(seconds=CLOCK_SKEW_S): return 'data/hora no futuro'
    if d < parse_utc(AUDIT_MIN_UTC): return 'data/hora anterior ao %s' % os.path.basename(ADDENDUM_IN_FORCE)
    return None

def audited_records(root):
    """{nome: [(pre, adendo, script, adaptador, plano, header_ref), ...]} das linhas AUDITADO validas (formato exato, linha viva, data/hora valida). A mesma auditora duas vezes
    conta como UMA auditora."""
    rec = {}
    for line in notes_live_lines(read_notes(root)):
        m = AUDITADO_RE.fullmatch(line)
        if not m or audit_utc_problem(m.group(2)): continue
        rec.setdefault(m.group(1), []).append(m.group(3, 4, 5, 6, 7, 8))
    return rec

ADDENDUM_IN_FORCE = 'prereg_addenda/ADENDO_9f_BLC1.md'     # commit 13 (U-2): o ULTIMO adendo em vigor (fora do PREREG.md); um adendo mais novo na pasta => PARAR ate o script ser atualizado
KNOWN_ADDENDA = ('ADENDO_9_BLC1.md', 'ADENDO_9b_BLC1.md', 'ADENDO_9c_BLC1.md', 'ADENDO_9d_BLC1.md', 'ADENDO_9e_BLC1.md', 'ADENDO_9f_BLC1.md')   # grafia exata, no topo de prereg_addenda/
IGNORED_IN_ADDENDA = ('.DS_Store',)
# commit 15 (W-21): letras de outros alfabetos que se parecem com as latinas (o suficiente para "adendo"/"addendum" e os nomes dos adendos), mapeadas antes de comparar
_CONFUSABLES = str.maketrans({'\u0430': 'a', '\u0410': 'A', '\u0435': 'e', '\u0415': 'E', '\u043e': 'o', '\u041e': 'O', '\u0440': 'p', '\u0420': 'P', '\u0441': 'c',
                              '\u0421': 'C', '\u0443': 'y', '\u0445': 'x', '\u0425': 'X', '\u0456': 'i', '\u0406': 'I', '\u0458': 'j', '\u0455': 's', '\u0501': 'd',
                              '\u041d': 'H', '\u041a': 'K', '\u041c': 'M', '\u0422': 'T', '\u0412': 'B', '\u0391': 'A', '\u0392': 'B', '\u0395': 'E', '\u0397': 'H',
                              '\u0399': 'I', '\u039a': 'K', '\u039c': 'M', '\u039d': 'N', '\u039f': 'O', '\u03a1': 'P', '\u03a4': 'T', '\u03a7': 'X', '\u03bf': 'o',
                              '\u03b1': 'a', '\u03b5': 'e', '\u03b9': 'i', '\u03bd': 'v', '\u0251': 'a', '\u13a0': 'D', '\u13aa': 'A', '\u13ac': 'E', '\u0131': 'i'})
ADDENDUM_WORD_RE = re.compile(r'ad+end(o|um|a)')

def addendum_key(name):
    """commit 15 (W-21): nome normalizado para reconhecer um adendo: NFKC, confusiveis -> latinas, sem caracteres de formato/largura zero, espacos e marcas combinantes, casefold."""
    s = unicodedata.normalize('NFKC', name).translate(_CONFUSABLES)
    s = ''.join(ch for ch in unicodedata.normalize('NFKD', s) if unicodedata.category(ch) not in ('Cf', 'Cc', 'Mn', 'Zs', 'Zl', 'Zp'))
    return s.casefold()

def unknown_addenda(root):
    """commit 14 (V-2, N3) + commit 15 (W-21): TODO arquivo ou pasta de prereg_addenda/, em QUALQUER nivel (inclusive symlink), que nao seja um dos KNOWN_ADDENDA na grafia exata,
    no topo e como arquivo comum, fecha o portao (so o .DS_Store e ignorado). O motivo diz se o nome, normalizado (addendum_key), e o de um adendo/addendum novo
    (АDENDO cirilico, ADDENDUM_9g, sub/ADENDO_9g, 9g com largura zero...) ou um arquivo desconhecido. Devolve a lista ordenada (vazia = ok)."""
    d = os.path.join(root, 'prereg_addenda')
    if os.path.islink(d): return ['prereg_addenda (symlink)']
    if not os.path.isdir(d): return []
    out = []
    for dirpath, dirnames, filenames in os.walk(d):
        rel_dir = os.path.relpath(dirpath, d)
        for n in sorted(dirnames + filenames):
            rel = n if rel_dir == '.' else os.path.join(rel_dir, n)
            full = os.path.join(dirpath, n)
            if n in IGNORED_IN_ADDENDA and not os.path.islink(full): continue
            if rel_dir == '.' and n in KNOWN_ADDENDA and os.path.isfile(full) and not os.path.islink(full): continue
            kind = 'adendo novo' if ADDENDUM_WORD_RE.search(addendum_key(n)) else 'desconhecido'
            out.append('%s (%s%s)' % (rel, kind, ', symlink' if os.path.islink(full) else ''))
    return sorted(out)

def current_set(root, adapter_shas=None):
    """commit 15 (W-17): os shas do conjunto auditado AGORA: PREREG, 9f, este script (o EM EXECUCAO), o adaptador (a copia do repositorio; o adaptador passa tambem o sha
    dele em execucao, e todos tem de ser iguais), o plano e a header_reference. Devolve (tupla de 6 shas, problemas)."""
    bad = []; out = []
    for rel in AUDITED_FILES:
        if rel == FETCH_SCRIPT: out.append(sha256_file(os.path.abspath(__file__))); continue
        p = os.path.join(root, rel)
        s = sha256_file(p) if os.path.isfile(p) else None
        if rel == ADAPTER_SCRIPT:
            got = set(adapter_shas or ()) | ({s} if s else set())
            if len(got) != 1: bad.append('adaptador %s: %s' % (rel, 'ausente' if not got else 'o em execucao e a copia do repositorio diferem'))
            s = sorted(got)[0] if got else None
        elif s is None: bad.append('%s ausente' % rel)
        out.append(s)
    return tuple(out), bad

def audit_gate_strict(root, adapter_shas=None):
    """Commits 13/14/15. O UNICO portao AUDITADO de toda leitura (phase1, canary, phase2) e do adaptador: Kryptos E Voynich, cada uma com ao menos UMA linha no formato exato
    AUDITADO_RE, viva, com data/hora valida, que cite o conjunto auditado INTEIRO de agora (PREREG.md, 9f, este blc1_fetch.py EM EXECUCAO, o adaptador, o plano e a
    header_reference). Linha com qualquer sha diferente nao conta. Devolve (ok, motivo)."""
    extra = unknown_addenda(root)
    if extra:
        return False, 'adendo(s) novo(s) ou arquivo(s) desconhecido(s) em prereg_addenda (%s): este script so conhece ate o %s; atualizar o script e a auditoria (commit 15, W-21)' % (', '.join(extra), os.path.basename(ADDENDUM_IN_FORCE))
    want, bad = current_set(root, adapter_shas)
    if bad: return False, 'conjunto auditado incompleto: ' + '; '.join(bad) + ' (commit 15, W-17)'
    rec = audited_records(root)
    found = {n for n, rs in rec.items() if any(r == want for r in rs)}
    miss = [n for n in ('Kryptos', 'Voynich') if n not in found]
    if miss:
        return False, ('faltam linhas AUDITADO validas de: %s (linha inteira, coluna 0, viva: fora de bloco de codigo, comentario, citacao e bloco HTML; data/hora real, nao futura, '
                       'nao anterior ao 9f; no formato exato "%s", citando %s) (commit 15)' % (', '.join(miss), AUDITADO_FORMAT,
                       ', '.join('%s %s...' % (os.path.basename(r) if r.startswith('prereg') else r, s[:8]) for r, s in zip(AUDITED_FILES, want))))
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

_O_NOFOLLOW = getattr(os, 'O_NOFOLLOW', 0)

def refuse_symlinks(path, root=None):
    """commit 15 (W-20): PARAR se `path` for um symlink ou, quando `root` e dado e `path` esta dentro dele, se algum diretorio entre `root` e `path` for symlink
    (runs/, runs/blc1/ plantados como link). Nunca se escreve atraves de um link."""
    p = os.path.abspath(path)
    if os.path.islink(p): raise Parar('recusado escrever/ler atraves de symlink: %s (commit 15, W-20)' % os.path.basename(p))
    if root is None: return
    r = os.path.abspath(root); d = os.path.dirname(p)
    if not (d == r or d.startswith(r + os.sep)): return
    while d != r and len(d) > len(r):
        if os.path.islink(d): raise Parar('recusado escrever/ler atraves de diretorio symlink: %s (commit 15, W-20)' % os.path.relpath(d, r))
        d = os.path.dirname(d)

def open_nofollow(path, mode, root=None):
    """commit 15 (W-20): abre para escrita ('w', 'wb', 'a') SEM seguir symlink: lstat antes (refuse_symlinks) e O_NOFOLLOW no open (fecha a corrida entre os dois)."""
    refuse_symlinks(path, root)
    flags = os.O_WRONLY | os.O_CREAT | _O_NOFOLLOW | (os.O_APPEND if mode.startswith('a') else os.O_TRUNC)
    try: fd = os.open(path, flags, 0o644)
    except OSError as ex:
        if os.path.islink(path) or ex.errno in (errno.ELOOP, errno.EMLINK):
            raise Parar('recusado escrever atraves de symlink: %s (commit 15, W-20)' % os.path.basename(path))
        raise
    return os.fdopen(fd, mode, **({} if 'b' in mode else dict(encoding='utf-8', newline='')))

def log_append(path, line):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open_nofollow(path, 'a') as f:     # logs de integridade: so append, nunca apagados; commit 15 (W-20): nunca atraves de symlink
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
        with open_nofollow(part, 'wb') as f:                                  # commit 15 (W-20)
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

def write_json_atomic(path, obj, root=None):
    """escreve em <path>.tmp (fsync) e troca por os.replace: o leitor ve o arquivo antigo OU o novo inteiro, nunca um parcial. Commit 15 (W-20): nem o destino nem o .tmp
    (nem, com root, um diretorio entre root e o destino) podem ser symlink; o .tmp e aberto com O_NOFOLLOW."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    refuse_symlinks(path, root); refuse_symlinks(tmp, root)
    try:
        with open_nofollow(tmp, 'w', root) as f:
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
            write_json_atomic(p, dict(ok=False, state='invalidado', utc=utc_z(), reason='canary.json anterior invalidado no inicio de um novo canario (rename falhou)', results=[]), root)
            return None
        except OSError:
            raise Parar('nao consegui invalidar o canary.json anterior (rename e sobrescrita falharam): nada e lido')

def phase_canary(args, root, net):
    # commit 13 (B3): o canary.json ANTERIOR e invalidado antes de qualquer leitura (commit 14: depois dos portoes); um canary.json ok=false/'in_progress' o substitui; em QUALQUER
    # excecao (Parar, OSError/disco cheio, Ctrl-C...) o arquivo termina ok=false. So o ultimo save, depois dos dois arquivos conferidos, grava ok=true (e atomico).
    res = dict(utc=utc_z(), route_label=args.route_label, method='range', deviation_id=DEVIATION_ID, chunk=CHUNK, script_sha256=sha256_file(os.path.abspath(__file__)),
               state='in_progress', ok=False, results=[])
    def save(): write_json_atomic(canary_path(root), res, root)          # commit 15 (W-20): nunca atraves de symlink
    # commit 14 (N4): TODOS os portoes e checagens locais ANTES de mexer no canary.json. Se algum fecha, nada e lido e o canary.json (se existir) fica como estava: nenhum
    # canario novo foi tentado, e a fase 2 exige o mesmo portao estrito. So depois o anterior vai de lado e o 'in_progress' (ok=false) o substitui.
    need_audit_gate(args, root)                          # commit 13/14: AUDITADO estrito (PREREG + adendo em vigor + ESTE script), --audited e registros previos
    check_canaries_fixed(load_plan(root))
    md5s = load_md5(root)
    plan = [r for r in load_plan(root) if r['role'] in CANARY_ROLES]
    check_disk(args.rawdir, reduced_dir(args, root))
    refuse_symlinks(canary_path(root), root); refuse_symlinks(canary_path(root) + '.tmp', root)    # commit 15 (W-20): canary.json plantado como link => PARAR antes de mexer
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
    refuse_symlinks(p, root)                                                           # commit 15 (W-20)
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
    if age < -CLOCK_SKEW_S / 3600.0: raise Parar('canario datado no futuro (%s, %.2f h a frente do relogio): repetir o canario (commit 15, W-18)' % (c['utc'], -age))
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
            row = dict.fromkeys(P1_COLS, ''); row.update(role=r['role'], stem=stem, n_int=r['n_int']); row['_hdr_sha256'] = ''
            st, h, _ = net.request('HEAD', r['url']); row['head_status'] = st
            if st != 200: row['status'] = 'PARAR'; out.append(row); raise Parar('HEAD %d em %s' % (st, stem))
            cl = int(h.get('content-length', -1)); row.update(content_length=cl, cl_ok=int(cl == size), accept_ranges=h.get('accept-ranges', ''))
            if cl != size or cl != int(rf['size_bytes']): row['status'] = 'PARAR'; out.append(row); raise Parar('Content-Length %d != esperado %d em %s (9b.3a)' % (cl, size, stem))
            hl = int(r['hdr_len_expected'])
            try:
                body, total = net.range_get(r['url'], 0, hl - 1, expected_total=size)       # so os bytes do cabecalho; commit 14 (N1): total do Content-Range = tamanho esperado
            except Parar as ex:
                row['status'] = 'PARAR'; row['range206'] = 0; out.append(row); raise
            row['range206'] = 1; row['_hdr_sha256'] = hashlib.sha256(body).hexdigest()           # commit 15 (W-19): os bytes exatos do cabecalho lido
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
        with open_nofollow(p, 'w', root) as f:                                        # commit 15 (W-20): nunca atraves de symlink
            f.write('# fase 1 (HEAD + 206 + cabecalho) gerada em %s; nenhum byte espectral lido; parada: %s\n' % (utc_z(), stop or 'nao'))
            w = csv.DictWriter(f, fieldnames=P1_COLS, delimiter='\t', lineterminator='\n', extrasaction='ignore'); w.writeheader(); [w.writerow(x) for x in out]
    if stop: raise Parar(stop)
    files = {x['stem']: dict({k: str(x[k]) for k in P1_BOUND}, hdr_sha256=x['_hdr_sha256']) for x in out}   # commit 15 (W-19): por arquivo, o que a fase 2 tem de reencontrar
    b = dict(utc=utc_z(), report='runs/blc1/phase1_report.tsv', report_sha256=sha256_file(p), script_sha256=sha256_file(os.path.abspath(__file__)),
             plan_sha256=sha256_file(os.path.join(root, PLAN_REL)), header_ref_sha256=sha256_file(os.path.join(root, REF_REL)), n_files=len(out), files=files)
    write_json_atomic(phase1_binding_path(root), b, root)                             # commit 14 (W-5): amarra o relatorio a este script, ao plano e a referencia
    log_append(os.path.join(args.logdir, PHASE1_BINDING_LOG), json.dumps(b, sort_keys=True))
    print('fase 1 OK: %d arquivos; relatorio em runs/blc1/phase1_report.tsv (sha256 %s..., amarrado em runs/blc1/phase1_binding.json)' % (len(out), b['report_sha256'][:12]))

PHASE1_BINDING_LOG = 'blc1_phase1_binding.log'    # commit 14 (W-5): log so de acrescimo (em --logdir) com cada amarracao gravada pela fase 1
P1_WINCOL = 'windows(ch_c,lo,first_offset,stride,length)'
P1_HDR = ('hdr_len', 'nchans', 'nbits', 'nifs', 'tsamp', 'fch1', 'foff', 'tstart')
P1_BOUND = P1_HDR + (P1_WINCOL, 'n_int')                # commit 15 (W-19): campos de cada arquivo fixados na amarracao (texto exato do relatorio)

def phase1_binding_path(root):
    return os.path.join(root, 'runs', 'blc1', 'phase1_binding.json')

def load_phase1(root):
    """commit 14 (W-5 da Voynich): o relatorio da fase 1 so vale se o sha256 dele for o do phase1_binding.json gravado pela fase 1 DESTE script, com o plano e a
    header_reference de agora. Limite: o binding e um arquivo local, sem assinatura; a defesa real e o recalculo dos offsets em phase2_requests."""
    p = os.path.join(root, 'runs', 'blc1', 'phase1_report.tsv')
    refuse_symlinks(p, root); refuse_symlinks(phase1_binding_path(root), root)          # commit 15 (W-20)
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
    if not isinstance(b.get('files'), dict) or not all(isinstance(v, dict) for v in b['files'].values()):
        raise Parar('phase1_binding.json sem os campos por arquivo (commit 15, W-19): repetir a fase 1 com este script')
    txt = read_text(p)
    if 'parada: nao' not in txt.splitlines()[0]: raise Parar('fase 1 terminou com PARAR')
    return {r['stem']: r for r in read_tsv(p)}

def load_binding(root):
    """commit 15 (W-19): o phase1_binding.json (depois de load_phase1 ter conferido os shas)."""
    refuse_symlinks(phase1_binding_path(root), root)
    return load_json(phase1_binding_path(root))

def plan_slices(plan_row, hd, hlen):
    """commit 15 (G-2, W-19): o conjunto EXATO de pedidos (offset, comprimento) das janelas do plano para um arquivo, calculado SO a partir da linha do plano (janelas,
    n_int) e de um cabecalho (hd, hlen). A fase 2 usa este conjunto com o cabecalho RELIDO do servidor, independente do relatorio da fase 1."""
    out = set(); nint = int(plan_row['n_int'])
    for _tag, fc, nw in parse_windows(plan_row['windows']):
        w = window_offsets(hd, hlen, fc, nw)
        if w['status'] == 'ok': out.update((w['first'] + i * w['stride'], w['length']) for i in range(nint))
    return out

def _hdr_of_row(row, stem):
    try:
        return dict(nchans=int(row['nchans']), nbits=int(row['nbits']), nifs=int(row['nifs']), fch1=float(row['fch1']), foff=float(row['foff']),
                    tsamp=float(row['tsamp']), tstart=float(row['tstart'])), int(row['hdr_len'])
    except (KeyError, ValueError, TypeError) as ex:
        raise Parar('relatorio da fase 1 ilegivel para %s (%s) (commit 14, W-5)' % (stem, ex.__class__.__name__))

def phase2_requests(root, rows, p1, binding=None):
    """commit 14 (W-5) + commit 15 (W-19): os pedidos da fase 2 sao RECALCULADOS de forma deterministica a partir do plano (janelas, n_int, hdr_len), da header_reference
    (compare_header) e do cabecalho que a fase 1 leu. Commit 15: SEM TOLERANCIA entre as fontes locais: os campos do cabecalho, o n_int e a coluna de janelas do relatorio tem de ser
    IGUAIS (texto exato) aos gravados por arquivo no phase1_binding.json, e a coluna de janelas igual a recalculada; qualquer diferenca => PARAR antes de qualquer GET.
    Devolve {stem: [(tag, first, stride, length, n_int)]}."""
    ref = load_ref(root); out = {}
    if binding is None: binding = load_binding(root)
    bfiles = binding.get('files') if isinstance(binding, dict) else None
    if not isinstance(bfiles, dict): raise Parar('phase1_binding.json sem os campos por arquivo (commit 15, W-19): repetir a fase 1 com este script')
    for r in rows:
        stem = stem_of(r); row = p1.get(stem)
        if row is None: raise Parar('arquivo fora da fase 1: ' + stem)
        if row.get('status') != 'ok': raise Parar('fase 1 sem status ok para %s (commit 14, W-5)' % stem)
        bf = bfiles.get(stem)
        if not isinstance(bf, dict): raise Parar('arquivo %s ausente da amarracao da fase 1 (commit 15, W-19)' % stem)
        diff = [k for k in P1_BOUND if str(bf.get(k)) != str(row.get(k))]
        if diff: raise Parar('relatorio da fase 1 != amarracao em %s (%s), sem tolerancia: repetir a fase 1 (commit 15, W-19)' % (stem, ', '.join(diff)))
        hd, hlen = _hdr_of_row(row, stem)
        try:
            nint = int(r['n_int']); rf = ref[(r['band'], r['utc_start'])]
        except (KeyError, ValueError, TypeError) as ex:
            raise Parar('plano/referencia ilegivel para %s (%s) (commit 14, W-5)' % (stem, ex.__class__.__name__))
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

def phase2_header_recheck(net, rows, p1, binding):
    """commit 15 (W-19, K14-2): ANTES do primeiro GET de dado, o cabecalho de CADA arquivo e relido do servidor por Range (bytes 0..hdr_len-1, total do Content-Range = tamanho
    esperado). Os bytes tem de ter o sha256 gravado na amarracao, e o cabecalho relido tem de dar EXATAMENTE os campos do relatorio (sem tolerancia). Devolve
    {stem: conjunto exato de (offset, comprimento) das janelas do plano recalculadas a partir do cabecalho RELIDO} (independente do relatorio)."""
    allowed = {}
    for r in rows:
        stem = stem_of(r); row = p1[stem]; bf = binding['files'][stem]
        hd0, hlen0 = _hdr_of_row(row, stem)
        body, _t = net.range_get(r['url'], 0, hlen0 - 1, expected_total=int(r['expected_size']))
        if hashlib.sha256(body).hexdigest() != bf.get('hdr_sha256'):
            raise Parar('cabecalho relido de %s != o da fase 1 (sha256 dos bytes), sem tolerancia: nenhum dado e lido (commit 15, W-19)' % stem)
        try: hd, hlen = parse_sigproc(body)
        except ValueError as ex: raise Parar('cabecalho relido ilegivel em %s: %s (commit 15, W-19)' % (stem, ex))
        if hlen != hlen0 or any(hd.get(k) != hd0[k] for k in hd0):
            raise Parar('cabecalho relido de %s != campos do relatorio da fase 1, sem tolerancia: nenhum dado e lido (commit 15, W-19)' % stem)
        allowed[stem] = plan_slices(r, hd, hlen)
    return allowed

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
    binding = load_binding(root)
    reqs = phase2_requests(root, rows, p1, binding)              # commit 14 (W-5) + 15 (W-19): recalculados, relatorio = amarracao, sem tolerancia; 0 GETs se diverge
    allowed = phase2_header_recheck(net, rows, p1, binding)      # commit 15 (W-19, G-2): cabecalho relido do servidor; conjunto exato e independente do relatorio
    for r in rows:                                               # commit 15 (G-2): TODOS os pedidos conferidos ANTES do primeiro GET de dado: o conjunto pedido = o do plano, exato
        stem = stem_of(r); want = {(f + i * st, ln) for _t, f, st, ln, n in reqs[stem] for i in range(n)}
        if want != allowed[stem]:
            raise Parar('pedidos da fase 2 para %s != janelas do plano recalculadas do cabecalho relido (%d fora, %d faltando): nada e lido (commit 15, G-2)'
                        % (stem, len(want - allowed[stem]), len(allowed[stem] - want)))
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
                if (off, length) not in allowed[stem]: raise Parar('pedido %d+%d fora das janelas do plano recalculadas do cabecalho relido para %s: nada e lido (commit 15, G-2)' % (off, length, stem))
                a, _ = net.range_get(r['url'], off, off + length - 1, expected_total=int(r['expected_size']))
                b, _ = net.range_get(r['url'], off, off + length - 1, expected_total=int(r['expected_size']))           # segunda leitura, conexao nova (9b.3 c)
                sa, sb = hashlib.sha256(a).hexdigest(), hashlib.sha256(b).hexdigest()
                if sa != sb: raise Parar('PARAR 9b.3(c): duas leituras de %s diferem (offset %d)' % (rel, off))
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open_nofollow(path, 'wb') as f: f.write(a)                      # commit 15 (W-20): nunca atraves de symlink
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
    print('  fase 2 total: %d arquivos, %.3f GB por passada, %.3f GB com a leitura dupla, %d requisicoes Range de dado + %d releituras do cabecalho (commit 15, W-19: antes do 1o GET de dado)' % (len(rows), tot / 1e9, 2 * tot / 1e9, reqs, len(rows)))
    print('  portao ESTRITO de phase1, canary, phase2 e do adaptador (commit 15: linha AUDITADO inteira, coluna 0, viva, de Kryptos E Voynich, citando o conjunto auditado inteiro: %s): %s'
          % (', '.join(AUDITED_FILES), audit_gate_strict(root)[1]))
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

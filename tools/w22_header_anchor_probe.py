#!/usr/bin/env python3
"""w22_header_anchor_probe.py v3 (commit 18); v2 = commit 17 — sonda separada para a W-22 (Voynich, baixo, classe U-5); plano interino da Kryptos.

Depois da rodada no Mac (fase 1 e canario com o codigo de bbe2df7d), compara, para os DOIS canarios do plano:
  - o cabecalho gravado pela fase 1: hdr_sha256 e hdr_len em runs/blc1/phase1_binding.json (por arquivo);
  - o cabecalho (primeiros hdr_len bytes) do arquivo-canario remontado <rawdir>/canary/<stem>.fil, cujo md5 do arquivo INTEIRO
    tem de bater com o md5 reconciliado (9e) E com o md5 gravado no canary.json (que tem de estar ok=true, state=completo, method=range,
    com UMA entrada por canario, result=ok e md5_ok=true; entrada ausente, duplicada ou com md5 diferente = falha).
Fonte do md5 reconciliado (v2, G16-1 + sugestoes da Voynich e da Kryptos):
  1. a copia registrada data/blc1/phase1_actions_48485660934/runs/blc1/md5_reconcile.tsv e SEMPRE lida e tem de ter o sha256 registrado no NOTES
     (6141347c...); sem isso a sonda para. Ela e a ancora.
  2. se runs/blc1/md5_reconcile.tsv existe, ela e a tabela usada, mas so vale se (a) for reconhecida como a tabela de reconciliacao (mesmo cabecalho da
     copia registrada), (b) os md5 dos DOIS canarios nela forem iguais aos da copia registrada, e (c) o sha256 dela for o registrado (6141347c...):
     uma tabela com o mesmo cabecalho e os mesmos canarios, mas outro conteudo, e recusada. Lixo ou outra tabela => recusada.
     Se ela nao existe, usa-se a copia registrada.
  O sha256 do arquivo de md5 EFETIVAMENTE usado e impresso (o relatorio da rodada deve citar essa linha).
Leitura sem seguir links (v2, G16-2 + G16-4): todo arquivo e aberto passo a passo a partir da raiz (ou do --rawdir, se ficar fora da raiz) com lstat em cada
componente do caminho e open com O_NOFOLLOW (diretorios e arquivo) por dir_fd, entao qualquer symlink abaixo da raiz (runs/, raw/canary/, o arquivo final,
data/blc1/...) e recusado e a corrida entre o lstat e o open fica fechada. A raiz e o --rawdir dados pelo operador sao as ancoras (resolvidas com realpath; o
que esta ACIMA delas, como /tmp -> /private/tmp no Mac, nao e conferido). Sem O_NOFOLLOW/dir_fd na plataforma a sonda para.
Commit 18 (G17-1/V17-1, G17-2/V17-3, V17-2, V17-4): qualquer entrada malformada da rc 3, nunca rc 1 nem traceback (guarda no topo do main; hdr_len so digitos ASCII [0-9]+;
hdr_sha256 tem de ser texto de 64 hex e e comparado em minusculas; stem de canary.json nao-texto = falha; JSON aninhado demais = falha; chaves JSON duplicadas = falha;
os 2 canarios do plano tem de ter stems distintos).
So LE arquivos locais: nao abre rede, nao importa src/blc1_fetch.py, nao escreve nada.
Codigos de saida: 0 = os dois canarios ancoram a sessao; 3 = QUALQUER problema de ancora (cabecalho diferente, md5 que nao confere, tabela de md5 adulterada ou
nao reconhecida, canary.json invalido ou sem entrada, symlink, arquivo ausente ou ilegivel); 2 = uso errado da linha de comando (argparse).
Limite: so ancora a sessao dos canarios; e uma conferencia a posteriori, nao um portao. Nao valida o script_sha256/idade/rota do canary.json (isso e do portao do
blc1_fetch). Status aceitos na tabela: "aceito*" com md5_mac = md5_box (o load_md5 do blc1_fetch tambem aceita incluido_apos_consulta_9e4; os canarios sao
aceito_3_fontes, entao nao muda nada aqui).
"""
import argparse, csv, hashlib, json, os, re, stat, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT_DEFAULT = os.path.dirname(HERE)
CANARY_ROLES = ('canario_GET_inteiro', 'canario_Range')
VERSION = 'v3 (commit 18)'


class Falha(Exception):
    pass


class Ausente(Falha):
    """um componente do caminho nao existe (diferente de existir e ser recusado)"""


_NOFOLLOW = getattr(os, 'O_NOFOLLOW', 0)
_DIRECTORY = getattr(os, 'O_DIRECTORY', 0)


def open_under(anchor, parts):
    """Abre (so leitura) o arquivo anchor/parts... sem seguir NENHUM symlink abaixo da ancora: lstat em cada componente (mensagem clara) e open com O_NOFOLLOW por
    dir_fd (fecha a corrida lstat/open). Devolve um fd de arquivo comum. Falha / Ausente caso contrario."""
    if not _NOFOLLOW or not _DIRECTORY or os.open not in os.supports_dir_fd or os.lstat not in os.supports_dir_fd:
        raise Falha('plataforma sem O_NOFOLLOW/O_DIRECTORY/dir_fd: a sonda nao consegue recusar symlink com seguranca')
    if not parts: raise Falha('caminho vazio')
    for p in parts:
        if not p or p in ('.', '..') or os.sep in p: raise Falha('componente de caminho invalido: %r' % (p,))
    try: dfd = os.open(anchor, os.O_RDONLY | _DIRECTORY)
    except OSError as ex: raise Falha('ancora ilegivel %s: %s' % (anchor, ex.strerror))
    rel = ''
    try:
        for i, name in enumerate(parts):
            last = (i == len(parts) - 1); rel = os.path.join(rel, name)
            try: st = os.lstat(name, dir_fd=dfd)
            except FileNotFoundError: raise Ausente('ausente: %s' % rel)
            except OSError as ex: raise Falha('ilegivel %s: %s' % (rel, ex.strerror))
            if stat.S_ISLNK(st.st_mode): raise Falha('symlink recusado: %s' % rel)
            if last and not stat.S_ISREG(st.st_mode): raise Falha('nao e arquivo comum: %s' % rel)
            if not last and not stat.S_ISDIR(st.st_mode): raise Falha('nao e diretorio: %s' % rel)
            try: nfd = os.open(name, os.O_RDONLY | _NOFOLLOW | getattr(os, 'O_NONBLOCK', 0) | (0 if last else _DIRECTORY), dir_fd=dfd)
            except FileNotFoundError: raise Ausente('ausente: %s' % rel)
            except OSError as ex: raise Falha('symlink recusado ou ilegivel: %s (%s)' % (rel, ex.strerror))   # O_NOFOLLOW: ELOOP se trocado por um link depois do lstat
            if last and not stat.S_ISREG(os.fstat(nfd).st_mode):
                os.close(nfd); raise Falha('nao e arquivo comum: %s' % rel)
            os.close(dfd); dfd = nfd
        fd, dfd = dfd, None
        return fd
    finally:
        if dfd is not None: os.close(dfd)


def read_under(anchor, parts):
    with os.fdopen(open_under(anchor, parts), 'rb') as f: return f.read()


def _no_dup_keys(pairs):
    """V17-4: chave repetida no mesmo objeto JSON => falha (o json.loads padrao fica com a ultima)."""
    d = {}
    for k, v in pairs:
        if k in d: raise Falha('JSON com chave duplicada: %r' % (k,))
        d[k] = v
    return d


def read_json_under(anchor, parts):
    try:
        return json.loads(read_under(anchor, parts).decode('utf-8'), object_pairs_hook=_no_dup_keys)
    except RecursionError:
        raise Falha('JSON aninhado demais em %s (RecursionError)' % '/'.join(parts))


def split_rel(base, path):
    """partes de `path` relativas a `base` se ele estiver dentro (ou for) `base`; None se estiver fora."""
    b = os.path.abspath(base); p = os.path.abspath(path)
    if p == b: return []
    if p.startswith(b.rstrip(os.sep) + os.sep): return [x for x in p[len(b):].split(os.sep) if x]
    return None


def read_plan(anchor):
    txt = read_under(anchor, ['data', 'blc1', 'blc1_fetch_plan.tsv']).decode('utf-8')
    return list(csv.DictReader((l for l in txt.splitlines() if not l.startswith('#')), delimiter='\t'))


RECONCILE_REGISTERED = 'data/blc1/phase1_actions_48485660934/runs/blc1/md5_reconcile.tsv'
RECONCILE_SHA256 = '6141347c5a6f4c6f6c4ac317f82941c88dbdf583a20d188ebc0d54bb3425e28a'   # NOTES, fase md5 local (box), 2026-12-09
RUNS_RECONCILE = ['runs', 'blc1', 'md5_reconcile.tsv']


def sha256_of(b):
    return hashlib.sha256(b).hexdigest()


def table_rows(txt):
    return list(csv.DictReader(txt.splitlines(), delimiter='\t'))


def accepted_md5(rows):
    """{stem: md5} dos aceitos na reconciliacao 9e (status aceito*, md5_mac = md5_box), como no load_md5 do blc1_fetch."""
    out = {}
    for r in rows:
        stem = r.get('stem')
        if not isinstance(stem, str): continue                                          # commit 18: stem nao-texto nunca casa com um canario
        if (r.get('status') or '').startswith('aceito') and r.get('md5_mac') and r['md5_mac'] == r.get('md5_box'):
            out[stem] = r['md5_mac'].lower()
    return out


def reconciled_md5(anchor, canary_stems):
    """Devolve (md5 por stem, fonte, sha256 do arquivo efetivamente usado). Falha se a tabela usada nao for a registrada (G16-1)."""
    reg = read_under(anchor, RECONCILE_REGISTERED.split('/'))
    reg_sha = sha256_of(reg)
    if reg_sha != RECONCILE_SHA256:
        raise Falha('copia registrada da reconciliacao com sha256 %s diferente do NOTES (%s)' % (reg_sha, RECONCILE_SHA256))
    reg_txt = reg.decode('utf-8'); reg_md5 = accepted_md5(table_rows(reg_txt))
    for s in canary_stems:
        if len(reg_md5.get(s, '')) != 32: raise Falha('copia registrada sem md5 aceito para o canario %s' % s)
    try: used = read_under(anchor, RUNS_RECONCILE)
    except Ausente: return reg_md5, RECONCILE_REGISTERED + ' (copia registrada)', reg_sha
    src = '/'.join(RUNS_RECONCILE)
    txt = used.decode('utf-8', 'replace'); used_sha = sha256_of(used)
    if (txt.splitlines() or [''])[0] != (reg_txt.splitlines() or [''])[0]:
        raise Falha('%s (sha256 %s) nao e reconhecida como a tabela de reconciliacao 9e (cabecalho diferente da copia registrada)' % (src, used_sha))
    used_md5 = accepted_md5(table_rows(txt))
    for s in canary_stems:
        if used_md5.get(s) != reg_md5[s]:
            raise Falha('md5 do canario %s em %s (%s) != copia registrada (%s)' % (s, src, used_md5.get(s) or 'ausente/nao aceito', reg_md5[s]))
    if used_sha != RECONCILE_SHA256:
        raise Falha('%s tem o mesmo cabecalho e os mesmos md5 dos canarios do conjunto registrado, mas sha256 %s != %s: conteudo alterado' % (src, used_sha, RECONCILE_SHA256))
    return used_md5, src, used_sha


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


def hashes_under(anchor, parts):
    """(primeiros 64 KiB, md5 do arquivo inteiro), lendo pelo fd aberto sem seguir link."""
    m5 = hashlib.md5()
    with os.fdopen(open_under(anchor, parts), 'rb') as f:
        head = f.read(65536); m5.update(head)
        while True:
            b = f.read(1 << 20)
            if not b: break
            m5.update(b)
    return head, m5.hexdigest()


_HEX64 = re.compile(r'[0-9a-fA-F]{64}')
_DIGITS = re.compile(r'[0-9]+')


def norm_sha256(v, what):
    """G17-2/V17-3: um sha256 tem de ser texto de 64 hex; devolvido em minusculas para a comparacao."""
    if not isinstance(v, str) or not _HEX64.fullmatch(v):
        raise Falha('%s nao e um sha256 de 64 hex (%s)' % (what, 'nao e texto' if not isinstance(v, str) else repr(v[:80])))
    return v.lower()


def parse_hdr_len(v, what):
    """G17-1/V17-1: hdr_len so como inteiro nao negativo ou texto de digitos ASCII [0-9]+ (isdigit() aceita '2' sobrescrito e int() falha)."""
    if isinstance(v, bool): raise Falha('%s com hdr_len invalido (%r)' % (what, v))
    if isinstance(v, int) and v >= 0: return v
    if isinstance(v, str) and _DIGITS.fullmatch(v): return int(v)
    raise Falha('%s com hdr_len que nao e inteiro de digitos ASCII [0-9]+ (%r)' % (what, v if not isinstance(v, str) else v[:40]))


def check_canary_json(canary, stems):
    """G16-3: canary.json ok=true, state=completo, method=range e UMA entrada por canario (result=ok, md5_ok=true). Devolve {stem: entrada}."""
    if not isinstance(canary, dict): raise Falha('canary.json nao e um objeto')
    if canary.get('ok') is not True: raise Falha('canary.json com ok != true (state %r): o canario nao vale' % (canary.get('state'),))
    if canary.get('state') != 'completo': raise Falha('canary.json com state != completo (%r)' % (canary.get('state'),))
    if canary.get('method') != 'range': raise Falha('canary.json com method != range (%r)' % (canary.get('method'),))
    rs = canary.get('results')
    if not isinstance(rs, list) or not all(isinstance(x, dict) for x in rs): raise Falha('canary.json sem results (lista de objetos)')
    if len(rs) != len(stems): raise Falha('canary.json com %d entradas em results, esperadas %d (uma por canario)' % (len(rs), len(stems)))
    by = {}
    for e in rs:
        if not isinstance(e.get('stem'), str): raise Falha('canary.json com entrada cujo stem nao e texto (%s)' % type(e.get('stem')).__name__)   # G17-1
        if e.get('stem') in by: raise Falha('canary.json com entrada duplicada para %s' % e.get('stem'))
        by[e.get('stem')] = e
    for s in stems:
        e = by.get(s)
        if e is None: raise Falha('canary.json sem entrada para o canario %s' % s)
        if e.get('result') != 'ok' or e.get('md5_ok') is not True:
            raise Falha('canary.json: entrada de %s com result=%r md5_ok=%r (esperado ok e true)' % (s, e.get('result'), e.get('md5_ok')))
    return by


def main(argv=None):
    ap = argparse.ArgumentParser(description='sonda W-22 %s: cabecalho da fase 1 vs cabecalho do canario remontado e conferido por md5 (so leitura local, sem seguir symlink)' % VERSION)
    ap.add_argument('--root', default=ROOT_DEFAULT, help='raiz do repositorio (plano, runs/blc1)')
    ap.add_argument('--rawdir', default=None, help='pasta dos brutos (padrao: <root>/blc1_raw); os canarios ficam em <rawdir>/canary/')
    a = ap.parse_args(argv)          # uso errado => rc 2 (argparse), antes de qualquer conferencia de ancora
    try:
        return _anchor_check(a)
    except Exception as ex:          # G17-1/V17-1: guarda no topo: qualquer excecao inesperada na conferencia da ancora => rc 3, sem traceback
        print('PARAR: erro inesperado na conferencia da ancora (%s: %s)' % (type(ex).__name__, str(ex)[:200]))
        print('W-22: NAO ancorado (erro inesperado)'); return 3


def _anchor_check(a):
    root_abs = os.path.abspath(a.root); raw_abs = os.path.abspath(a.rawdir or os.path.join(a.root, 'blc1_raw'))
    problems = []; lines = []
    print('sonda W-22 %s' % VERSION)
    try:
        root = os.path.realpath(root_abs)
        rel = split_rel(root_abs, raw_abs)
        raw_anchor, raw_parts = (root, rel) if rel is not None else (os.path.realpath(raw_abs), [])
        plan = [r for r in read_plan(root) if r.get('role') in CANARY_ROLES]
        if len(plan) != 2: raise Falha('plano sem os 2 canarios (%d encontrados)' % len(plan))
        stems = [stem_of(r) for r in plan]
        if len(set(stems)) != 2: raise Falha('plano com os 2 canarios no mesmo stem (%r): V17-2' % (stems[0],))
        binding = read_json_under(root, ['runs', 'blc1', 'phase1_binding.json'])
        bfiles = binding.get('files') if isinstance(binding, dict) else None
        if not isinstance(bfiles, dict): raise Falha('phase1_binding.json sem os campos por arquivo (fase 1 anterior ao commit 15?)')
        cres = check_canary_json(read_json_under(root, ['runs', 'blc1', 'canary.json']), stems)
        md5s, msrc, msha = reconciled_md5(root, stems)
    except (Falha, ValueError, OSError) as ex:
        print('PARAR: %s' % ex); return 3
    print('md5 reconciliado (9e): %s' % msrc)
    print('sha256 do arquivo de md5 usado: %s' % msha)
    for r in plan:
        stem = stem_of(r)
        try:
            bf = bfiles.get(stem)
            if not isinstance(bf, dict) or not bf.get('hdr_sha256') or bf.get('hdr_len') in (None, ''):
                raise Falha('%s: binding sem hdr_sha256/hdr_len' % stem)
            hlen = parse_hdr_len(bf['hdr_len'], stem)
            bsha = norm_sha256(bf['hdr_sha256'], '%s: hdr_sha256 do binding' % stem)
            head, md5_file = hashes_under(raw_anchor, raw_parts + ['canary', stem + '.fil'])
            md5_plan = md5s.get(stem, '')
            if len(md5_plan) != 32:
                raise Falha('%s: sem md5 reconciliado (9e) aceito' % stem)
            if md5_file != md5_plan: raise Falha('%s: md5 do arquivo remontado %s != md5 reconciliado %s' % (stem, md5_file, md5_plan))
            c = cres[stem]
            for k in ('md5_obtained', 'md5', 'md5_expected'):
                if k in c and str(c.get(k, '')).lower() != md5_file: raise Falha('%s: canary.json (%s=%s) nao confirma o md5 deste arquivo' % (stem, k, c.get(k)))
            if not any(k in c for k in ('md5_obtained', 'md5')): raise Falha('%s: canary.json sem md5 obtido para este canario' % stem)
            try: hlen_file = sigproc_header_len(head)
            except ValueError as ex: raise Falha('%s: cabecalho do canario ilegivel (%s)' % (stem, ex))
            if hlen_file != hlen: raise Falha('%s: hdr_len do canario %d != fase 1 %d' % (stem, hlen_file, hlen))
            h_file = hashlib.sha256(head[:hlen]).hexdigest()
            if h_file != bsha:
                raise Falha('%s: cabecalho da fase 1 (%s...) != cabecalho do canario conferido por md5 (%s...): W-22, nada mais deve ser lido' % (stem, bsha[:12], h_file[:12]))
            lines.append('OK %s: cabecalho da fase 1 = cabecalho do canario remontado (hdr_len %d, sha256 %s...); md5 do arquivo confere com o 9e e com o canary.json'
                         % (stem, hlen, h_file[:12]))
        except (Falha, OSError) as ex:
            problems.append(str(ex))
    for l in lines: print(l)
    for p in problems: print('PARAR: ' + p)
    if problems or len(lines) != 2:
        print('W-22: NAO ancorado (%d de 2 canarios ok)' % len(lines)); return 3
    print('W-22: os 2 canarios ancoram a sessao blc03 2019-04-29 (conferencia a posteriori; nao e portao)'); return 0


if __name__ == '__main__':
    sys.exit(main())

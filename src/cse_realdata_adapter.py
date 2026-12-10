#!/usr/bin/env python3
"""cse_realdata_adapter.py - adaptador do CSE (Adendo 9d.1 / 9b.2 / 9e.10) para os DADOS REAIS das fatias de BLC1 (commit 8).

O que e: a MESMA medida do src/cse_offcompleteness.py (sha aba788da..., que so le ruido sintetico e nao foi alterado), agora sobre as
fatias reais de 65 536 canais (janela W1) de ON1, ON2 e ON3 de cadence A, gravadas por `src/blc1_fetch.py --phase phase2`
(<rawdir>/<stem>/W1/int_NNNN.bin, 262 144 B por integracao; log de integridade <logdir>/raw_buffers_blc1_<stem>.sha256).
E uma MEDIDA DE COMPLETUDE (injecao + recuperacao). Nao procura BLC1, nao classifica nenhum sinal real e nunca rotula nada como deteccao.

Clausulas do pre-registro -> codigo (os numeros vem do modulo C = cse_offcompleteness, nunca reescritos aqui):
  9d.1  15 casos = ON1..ON3 de cadence A x 5 fatias (0-17, 18-35, 36-53, 54-71, 72-89); a de 90-106 nao e lida  -> plan_cases(), C.SLICES, C.N_CASES
  9d.1  amplitude por integracao A = 10,2*sigma/sqrt(107), a mesma em cada fatia de 18 (S/N esperado 4,18)    -> inject_case() (C.SNR_PANEL, C.N_PANEL)
  9e.10(c) sigma = Frame.noise_std do setigen da propria fatia                                                     -> inject_case()
  9e.10(b) perfil retangular de 1 canal (|foff|), constante no tempo                                              -> inject_case() (igual a C.make_case)
  9d.1 + 9e.10(d) canal-indice 48 000 de ARMAZENAMENTO da janela; sinal de foff = o do cabecalho (fase 1)          -> inject_case() (C.CHAN_IDX)
  9e.10(e) trilha comeca no canal 48 000 na 1a integracao de cada fatia (caso independente)                        -> inject_case()
  9d.1  deriva = media dos paineis 1-3 lida de data/blc1/blc1_published.tsv (sha do item 10 do Adendo 9)         -> C.read_drift(), check_published()
  9d.1  seed 20261209+24                                                                                         -> C.SEED_CSE (registrada; o caminho real nao consome numeros aleatorios)
  Ad.9 item 4: turboSETI 2.3.2 (patch do Adendo 1b), n_coarse_chan=1, min_drift 1e-5, max_drift 3, snr 5        -> C.TURBO, C.run_turbo(), check_versions()
  9e.10(f)(g) todos os hits do .dat; frequencia = Uncorrected_Frequency vs canal 48 000 no inicio da fatia        -> C.read_hits(), C.evaluate()
  9d.1  recuperada = SNR >= 5, <= 100 Hz, |d - d_inj| <= 0,01263 Hz/s                                             -> C.evaluate()
  9d.1/9b.2 completude = recuperadas/15; < 50% => ausencia de BLC1 nos OFF "nao informativa", teto "(parcial)"   -> classify() (C.COMPLETENESS_MIN)
  9b.2  taxa de falsos alarmes com os MESMOS 400 offsets de fase do 6.C1-b (m*80,1 Hz, seed +31)                  -> load_null_offsets(), false_alarms()
        (o 6.C1-b ainda nao materializou os offsets: o arquivo e ARGUMENTO OBRIGATORIO sem padrao, com sha no NOTES)
  9b.3/9d.3/9e integridade: cabecalho da fase 1 x header_reference.tsv (compare_header), fch1/foff iguais na
        sessao, Content-Length = tamanho do plano = tamanho do md5_reconcile, e cada int_NNNN.bin com tamanho
        e sha256 iguais ao log da fase 2 (lido 2x la)                                                            -> validate_inputs()
  9e.10 o script so roda com o proprio sha (e os das entradas) registrados no NOTES.md, e atras do portao AUDITADO -> check_gate()
Commit 9 (auditoria da Kryptos do commit 8, notas N-1, N-2, N-4; decisoes da SETI no NOTES, secao Commit 9):
  N-1 nulos: posicao nula a <= 100 Hz (C.FREQ_TOL_HZ) da trilha publicada de BLC1 (paineis dos 3 ON de cadence A, lidos de
        blc1_published.tsv) ou da trilha injetada = "indeterminado (mascarado)", fora do denominador; avisado na validacao  -> mask_intervals(), masked_nulls(), false_alarms()
  N-2 por caso: sigma robusto (MAD, metodo em robust_sigma()), razao sigma_setigen/sigma_robusto, S/N efetivo pela estatistica do
        turboSETI (comp_stats) e S/N do hit do turboSETI; a amplitude continua a do PREREG (Frame.noise_std). Rodada real so com a
        linha FAIXA_SNR_EFETIVO_CSE registrada no NOTES (senao PARAR, exit 3)                                          -> robust_sigma(), turbo_snr_eff(), snr_range()
  N-4 NaN/Inf numa fatia real ou na copia injetada => PARAR (exit 3); nunca vira "nao recuperada"                        -> validate_inputs(), inject_case()
Commit 10 (re-auditoria da Kryptos do commit 9, notas R-2 a R-6; decisoes da SETI no NOTES, secao Commit 10):
  R-3 faixa aceita do S/N efetivo = percentis 2,5-97,5 de 200 fatias sinteticas (src/make_snr_range.py, so sintetico), na linha
        FAIXA_SNR_EFETIVO_CSE do NOTES; caso fora da faixa = sinalizado; mais de 3 dos 15 fora => veredito com "(parcial)" e o motivo
        (descritivo: a contagem de recuperadas e a completude nao mudam)                                                   -> snr_partial(), run()
  R-5 integracao zerada ou de variancia nula (ou ~0 frente a mediana das outras) numa fatia real => PARAR (exit 3)         -> check_integrations(), validate_inputs(), inject_case()
  R-2 diagnostico (so registro): por caso, hits com deriva de BLC1 a <= 500 Hz FORA da mascara publicada                    -> shifted_blc1_hits()

Commit 11 (decisoes da SETI sobre as notas S-1 a S-4; NOTES, secao Commit 11):
  S-1 portao do proprio adaptador: so passa com o sha256 ATUAL (linha ADAPTADOR_ATUAL: sha256=<...> do NOTES, a ultima); sha na lista de
        revogados (REVOKED_ADAPTER_SHA256 + linhas ADAPTADOR_REVOGADO: sha256=<...> do NOTES) => PARAR com o motivo    -> check_gate(), adapter_gate()
  S-2 o veredito diz POR QUE leva "(parcial)": por completude < 50% (9b.2, 9d.8) OU por faixa de S/N efetivo (N/15 fora), com
        redacao propria e distinta para cada motivo                                                                    -> classify(), snr_partial(), build_verdict()
  S-3 integracao quase constante (desvio <= 1e-6 x mediana dos desvios dos arquivos do ON) tambem PARA POR ARQUIVO em validate_inputs  -> check_file_stds()
  S-4 diagnostico R-2: distancia ate a borda da banda publicada de BLC1 alem da distancia ate a borda da mascara (banda +-100 Hz)     -> shifted_blc1_hits()

Commit 13 (portao do script de leitura; NOTES, secao Commit 13):
  o portao do adaptador passa a recusar um src/blc1_fetch.py REVOGADO ou diferente da ultima linha BLC1_FETCH_ATUAL do NOTES (antes bastava o sha estar
        registrado em qualquer lugar do NOTES, e o da65decc... revogado passava)                                         -> check_gate() (usa blc1_fetch.fetch_gate)

Commit 14 (W-2b e W-4 da auditoria da Voynich ao commit 13; NOTES, secao Commit 14):
  o portao AUDITADO do adaptador e o MESMO portao estrito do blc1_fetch (audit_gate_strict: linha inteira no formato exato, fora de codigo/comentario, de Kryptos E
        Voynich, citando o PREREG.md, o ADENDO_9f_BLC1.md e o blc1_fetch.py atuais; qualquer adendo novo fecha); antes era o do 9d.7 (so o PREREG), que as
        linhas do 9e abriam                                                                                                -> check_gate() (usa blc1_fetch.audit_gate_strict)
  plano e header_reference so passam se forem os da ULTIMA linha PLANO_ATUAL / HEADER_REF_ATUAL do NOTES (antes: sha em qualquer lugar) -> check_gate() (pinned_problems)

Commit 15 (W-17 da Voynich, K14-1 da Kryptos; NOTES, secao Commit 15):
  a linha AUDITADO fixa o conjunto auditado inteiro, inclusive o sha DESTE adaptador (o em execucao e a copia do repositorio, iguais): um adaptador trocado mais uma linha
        ADAPTADOR_ATUAL escondida (ou ate visivel) nao abre mais o portao                                                 -> check_gate() (audit_gate_strict(root, [sha]))
  as linhas ADAPTADOR_ATUAL / ADAPTADOR_REVOGADO passam pelo mesmo rastreador do blc1_fetch (fora de codigo, comentario, citacao, <pre>, <details>); linha escondida ou
        torta => PARAR; um ATUAL substituido ou revogado nunca volta                                                     -> adapter_gate() (pinned_state, pin_tag_problems)

Saidas (deterministicas; sem horario, sem caminho absoluto): <outdir>/cse_real_results.json, <outdir>/cse_real_cases.tsv e
<outdir>/cse_real_outputs.sha256. As opcoes do operador vao, com horario UTC, para <outdir>/cse_real_operator_options.log (so acrescimo).
Os .fil com injecao (derivados de dado bruto) ficam numa pasta de trabalho apagada no fim (9b.4: dado bruto nao e redistribuido).
--dry-run valida tudo e nao escreve nada. Nenhuma conexao de rede: o script bloqueia o modulo socket enquanto roda.
Qualquer falha de validacao => PARAR (exit 3).
"""
import argparse, contextlib, csv, datetime, hashlib, json, os, re, shutil, socket, sys, tempfile
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import cse_offcompleteness as C                                                    # noqa: E402  (funcoes e constantes do CSE, sem mudanca)
from blc1_fetch import (Parar, build_sigproc, compare_header, audit_gate_strict, read_notes, read_tsv,   # noqa: E402
                        stem_of, parse_windows, sha256_file, fetch_gate, PINNED_TAGS, pinned_problems, pinned_state, pin_tag_problems)

SCRIPT = 'src/cse_realdata_adapter.py'
WIN_TAG = 'W1'                                   # janela principal de 65 536 canais centrada em 982,0026 MHz (Adendo 9 item 3)
NWIN = C.NCH                                     # 65 536
BYTES_PER_INT = NWIN * 4                         # 262 144 B (nbits 32, nifs 1)
CADENCE_ROLE = 'cadenceA'
PHASE1_DEFAULT = os.path.join('data', 'blc1', 'phase1_actions_48485660934', 'runs', 'blc1', 'phase1_report.tsv')
MD5REC_DEFAULT = os.path.join('data', 'blc1', 'phase1_actions_48485660934', 'runs', 'blc1', 'md5_reconcile.tsv')
PUBLISHED_SHA256 = '295e0e7e72897e60e3a1f0e44f333cd022c83eeb93708aba6f3c22c142a48ff2'          # Adendo 9 item 10
VERSIONS = {'setigen': '2.7.0', 'turbo-seti': '2.3.2', 'blimpy': '2.1.4'}                          # 9e.10, Adendo 9 item 4
# find_doppler.py do turbo-seti 2.3.2 com o patch de 1 linha do Adendo 1b (NOTES, commit 6 (e); repro.yml): unico aceito
FIND_DOPPLER_SHA256 = {'6af918f33c0cbd9a1e9f4a55fa565e1fe306139855fb237bf25bcc744a5f2c07'}
NULL_UNIT_HZ = 80.1                              # 6.C1-b / 9b.2: offsets = m * 80,1 Hz inteiros
NULL_MIN_HZ, NULL_MAX_HZ = 2000.0, 80000.0       # excluidos +-2 kHz da trilha; dentro de +-80 kHz
NULL_N = 400
NULL_SEED = C.SEED_MASTER + 31                   # 20261240, declarado no cabecalho do arquivo de offsets
REGISTERED = ('src/cse_realdata_adapter.py', 'src/cse_offcompleteness.py', 'src/blc1_fetch.py',
              'data/blc1/blc1_fetch_plan.tsv', 'data/blc1/header_reference.tsv')
OUT_JSON, OUT_TSV, OUT_SHA, OUT_LOG = 'cse_real_results.json', 'cse_real_cases.tsv', 'cse_real_outputs.sha256', 'cse_real_operator_options.log'
SNR_RANGE_KEY = 'FAIXA_SNR_EFETIVO_CSE'           # N-2: linha do NOTES (inicio de linha) "FAIXA_SNR_EFETIVO_CSE: min=<x> max=<y>"
SNR_RANGE_RE = re.compile(r'^%s:\s*min=(\d+(?:\.\d+)?)\s+max=(\d+(?:\.\d+)?)\s*$' % SNR_RANGE_KEY)
ROBUST_MEDFILT = 1001                            # N-2: mediana movel (canais) que tira a forma da banda antes do MAD
MAD_TO_SIGMA = 1.4826                            # N-2: MAD -> sigma de gaussiana
SNR_OUT_MAX = 3                                  # R-3: mais de 3 dos 15 casos fora da faixa => "(parcial)" (descritivo)
CURRENT_KEY = 'ADAPTADOR_ATUAL'                  # S-1: linha do NOTES (inicio de linha) "ADAPTADOR_ATUAL: sha256=<64 hex>"; vale a ULTIMA
REVOKED_KEY = 'ADAPTADOR_REVOGADO'               # S-1: linhas do NOTES (inicio de linha) "ADAPTADOR_REVOGADO: sha256=<64 hex>" (uniao com a lista abaixo)
CURRENT_RE = re.compile(r'^%s:\s*sha256=([0-9a-f]{64})\s*$' % CURRENT_KEY)
REVOKED_RE = re.compile(r'^%s:\s*sha256=([0-9a-f]{64})\s*$' % REVOKED_KEY)
# S-1: shas de versoes anteriores deste adaptador, REVOGADAS. O sha do proprio adaptador nao pode estar aqui (circular): a versao
# atual e a linha ADAPTADOR_ATUAL do NOTES; cada commit que muda o adaptador acrescenta o antecessor a esta lista e ao NOTES.
REVOKED_ADAPTER_SHA256 = {
    '7f222ded093d0a8e45ca3f9831944ee2771c7a21332a2abe1032baf9fbbc2833': 'commit 8',
    '5bec605e8e5c99fce145cf27c42f13e37fff3f93b530449293172de9f36bc46e': 'commit 9',
    '917afcaeba19029fcee17209dfb00b33f997c8e4f871e3272579531c54f2c33c': 'commit 10',
    'c2685921fbdea3d430fc19b900ad2bc6af1d6a142e33cf61676f9d5c07f37df3': 'commits 11 e 12: superseded by commit 13 (o portao passa a recusar blc1_fetch.py revogado)',
    'a25beb3484e79d171611d9d9d4472addc54c861c1d8cc967b30b4f7267dee18c': 'commit 13: superseded by commit 14 (portao AUDITADO estrito do blc1_fetch; PLANO_ATUAL / HEADER_REF_ATUAL)',
    'c9d18b918a0fe83ed70f87b4d4cbe15d13257384f245299144e5defe0c58ad53': 'commit 14: superseded by commit 15 (AUDITADO cita o sha do adaptador; ADAPTADOR_* pelo rastreador)',
}
ZERO_VAR_REL = 1e-6                              # R-5: desvio da integracao <= 1e-6 x mediana dos desvios das outras => PARAR
SHIFT_RANGE_HZ = 500.0                           # R-2: distancia maxima (Hz) da borda da mascara de BLC1 para listar um hit deslocado
WORDING = 'medida de completude do CSE (injecao sintetica sobre dado real); nao e busca de sinal e nao e deteccao'


# ---------------------------------------------------------------- rede proibida
class RedeProibida(RuntimeError):
    pass


@contextlib.contextmanager
def sem_rede():
    """bloqueia conexoes e resolucao de nomes enquanto o adaptador roda (inclui turboSETI/setigen/blimpy chamados por ele)."""
    def nega(*a, **k):
        raise RedeProibida('cse_realdata_adapter: acesso a rede proibido')
    saved = (socket.socket.connect, socket.socket.connect_ex, socket.create_connection, socket.getaddrinfo)
    socket.socket.connect = nega; socket.socket.connect_ex = nega; socket.create_connection = nega; socket.getaddrinfo = nega
    try:
        yield
    finally:
        socket.socket.connect, socket.socket.connect_ex, socket.create_connection, socket.getaddrinfo = saved


# ---------------------------------------------------------------- portoes e versoes
def adapter_gate(root, my_sha):
    """S-1 (commit 11): o adaptador so roda com o sha256 ATUAL. (1) sha na lista de revogados (codigo + linhas ADAPTADOR_REVOGADO do
    NOTES) => PARAR com o motivo; (2) tem de existir ao menos uma linha 'ADAPTADOR_ATUAL: sha256=<64 hex>' no NOTES (vale a ULTIMA, o
    NOTES so cresce) e o sha do adaptador tem de ser igual a ela; (3) a linha atual nao pode estar revogada. Antes do commit 11 o portao so
    pedia que o sha aparecesse em QUALQUER lugar do NOTES, entao os shas antigos (que continuam la, como historico) passavam."""
    notes = read_notes(root)
    cur, revoked, bad = pinned_state(notes, CURRENT_KEY, REVOKED_KEY, REVOKED_ADAPTER_SHA256)     # commit 15 (K14-1): linhas vivas, exatas, na coluna 0
    bad = list(bad) + pin_tag_problems(notes)
    if bad: raise Parar('; '.join(bad) + ' (S-1, commit 15)')
    if my_sha in revoked:
        raise Parar('cse_realdata_adapter com sha256 %s... REVOGADO (%s) (S-1): recusado' % (my_sha[:12], revoked[my_sha]))
    if not cur: raise Parar('NOTES.md sem a linha %s (sha256 do cse_realdata_adapter atual) (S-1)' % CURRENT_KEY)
    if my_sha != cur:
        raise Parar('cse_realdata_adapter com sha256 %s... != %s do NOTES.md (%s...): so o adaptador atual passa (S-1)' % (my_sha[:12], CURRENT_KEY, cur[:12]))
    return my_sha


def check_gate(root, extra_paths):
    """9e.10 + 9d.7, commit 14: portao AUDITADO ESTRITO (o mesmo do blc1_fetch: Kryptos e Voynich, PREREG + 9f + blc1_fetch atuais); sha256 do adaptador (S-1: SO o atual, linha
    ADAPTADOR_ATUAL), do CSE sintetico, do blc1_fetch, do plano, da header_reference e de cada entrada registrados no NOTES.md ANTES.
    Devolve {caminho_relativo: sha256}."""
    me = os.path.abspath(__file__)
    ok, why = audit_gate_strict(root, [sha256_file(me)])                                # commit 14 (W-2b) + 15 (W-17/K14-1): a linha AUDITADO cita o sha DESTE adaptador
    if not ok: raise Parar('portao de auditoria fechado: ' + why)
    notes = read_notes(root); shas = {}; falta = []
    for rel in REGISTERED + tuple(extra_paths):
        p = me if rel == SCRIPT else os.path.join(root, rel)
        if not os.path.exists(p): falta.append(rel + ' (inexistente)'); continue
        s = sha256_file(p); shas[rel] = s
        if rel == SCRIPT: adapter_gate(root, s); continue                                # S-1: sha atual, nao "qualquer um registrado"
        if rel in PINNED_TAGS: falta.extend(pinned_problems(notes, rel, s)); continue    # commit 14 (W-4): PLANO_ATUAL / HEADER_REF_ATUAL, a ultima
        if s not in notes: falta.append(rel + ' (sha256 nao registrado em NOTES.md)')
        if rel == 'src/blc1_fetch.py':
            # commit 13: antes qualquer blc1_fetch.py com sha registrado em QUALQUER lugar do NOTES passava (inclusive o da65decc... revogado). Agora vale o mesmo portao do
            # proprio script: o sha da copia em <root>/src e o do modulo importado tem de ser o da ULTIMA linha BLC1_FETCH_ATUAL e nao podem estar revogados
            # (BLC1_FETCH_REVOGADO do NOTES + lista do codigo do blc1_fetch).
            bad = fetch_gate(root, notes)
            if bad: raise Parar('blc1_fetch.py recusado pelo portao do script (commit 13): ' + '; '.join(bad))
    if falta: raise Parar('registro previo ausente: ' + '; '.join(falta))
    return shas


def check_versions():
    from importlib import metadata
    got = {}
    for pkg, want in VERSIONS.items():
        try: v = metadata.version(pkg)
        except metadata.PackageNotFoundError: v = None
        got[pkg] = v
        if v != want: raise Parar('%s %s != registrado %s' % (pkg, v, want))
    import turbo_seti.find_doppler.find_doppler as fd
    s = sha256_file(fd.__file__)
    if s not in FIND_DOPPLER_SHA256:
        raise Parar('find_doppler.py do turbo-seti com sha256 %s... diferente do patch registrado (Adendo 1b)' % s[:12])
    got['find_doppler.py_sha256'] = s
    return got


def check_published(path):
    s = sha256_file(path)
    if s != PUBLISHED_SHA256: raise Parar('blc1_published.tsv com sha256 %s... != registrado no Adendo 9 item 10' % s[:12])
    return s


def load_null_offsets(path):
    """9b.2: os MESMOS 400 offsets de fase do 6.C1-b. Formato: linhas '# ...' (uma delas 'seed=20261240') + coluna offset_Hz.
    Valida: 400, sem repeticao, m*80,1 Hz inteiros, 2 kHz <= |off| <= 80 kHz. Nao sorteia nada."""
    with open(path, encoding='utf-8') as f:
        lines = f.read().splitlines()
    if not any(re.search(r'\bseed\s*=\s*%d\b' % NULL_SEED, l) for l in lines if l.startswith('#')):
        raise Parar('arquivo de offsets nulos sem a declaracao "seed=%d" (6.C1-b, seed 20261209+31)' % NULL_SEED)
    rows = read_tsv(path)
    try: offs = [float(r['offset_Hz']) for r in rows]
    except (KeyError, TypeError, ValueError): raise Parar('arquivo de offsets nulos sem coluna offset_Hz numerica')
    if len(offs) != NULL_N: raise Parar('offsets nulos: %d != 400' % len(offs))
    ms = []
    for o in offs:
        m = o / NULL_UNIT_HZ
        if abs(m - round(m)) > 1e-6: raise Parar('offset %r Hz nao e multiplo inteiro de 80,1 Hz' % o)
        if not (NULL_MIN_HZ <= abs(o) <= NULL_MAX_HZ): raise Parar('offset %r Hz fora de 2-80 kHz' % o)
        ms.append(int(round(m)))
    if len(set(ms)) != len(ms): raise Parar('offsets nulos repetidos')
    return [m * NULL_UNIT_HZ for m in ms]


def snr_range(root):
    """N-2 (commit 9): faixa aceita do S/N efetivo (snr_eff_turbo_stats) registrada no NOTES.md numa linha que COMECA com
    'FAIXA_SNR_EFETIVO_CSE: min=<x> max=<y>'. Devolve (min, max) ou None se ainda nao registrada ("indeterminado"). Mais de uma
    linha, ou min >= max, ou min <= 0 => PARAR."""
    found = [SNR_RANGE_RE.match(l.strip()) for l in read_notes(root).splitlines() if l.strip().startswith(SNR_RANGE_KEY + ':')]
    if not found: return None
    if len(found) > 1: raise Parar('NOTES.md com %d linhas %s (ambiguo)' % (len(found), SNR_RANGE_KEY))
    if found[0] is None: raise Parar('linha %s ilegivel no NOTES.md (formato: "%s: min=<x> max=<y>")' % (SNR_RANGE_KEY, SNR_RANGE_KEY))
    lo, hi = float(found[0].group(1)), float(found[0].group(2))
    if not (0 < lo < hi): raise Parar('%s invalida: min=%r max=%r' % (SNR_RANGE_KEY, lo, hi))
    return lo, hi


def blc1_track_MHz(pub_tsv, ons):
    """N-1 (commit 9): faixa de frequencia (MHz, sem folga) coberta pela trilha PUBLICADA de BLC1 durante os ON de cadence A.
    Para cada ON, o painel de blc1_published.tsv com file_start_utc igual a hora do utc_start do ON; a trilha
    f(t) = f_start + DR*(t - start_utc) e avaliada do inicio ao fim do arquivo (n_int*tsamp), inclusive extrapolada antes de
    start_utc (painel 1 comeca 900 s depois do arquivo; mascarar a mais e o lado conservador). Uniao dos 3 ON."""
    rows = read_tsv(pub_tsv)
    def secs(hms):
        h, m, x = [int(v) for v in hms.split(':')]; return 3600 * h + 60 * m + x
    los, his = [], []
    for r in ons:
        hms = r['utc_start'].split('T')[1].rstrip('Z')
        pan = [p for p in rows if p['file_start_utc'] == hms]
        if len(pan) != 1: raise Parar('ON %s sem painel unico em blc1_published.tsv (N-1)' % r['utc_start'])
        p = pan[0]; f0 = float(p['f_start_MHz']); dr = float(p['DR_Hz_s'])
        t0 = secs(p['file_start_utc']) - secs(p['start_utc']); t1 = t0 + int(r['n_int']) * C.TSAMP
        a = f0 + dr * t0 * 1e-6; b = f0 + dr * t1 * 1e-6
        los.append(min(a, b)); his.append(max(a, b))
    return min(los), max(his)


def mask_intervals(f_inj, drift, blc1_track):
    """N-1: intervalos (MHz) onde uma POSICAO nula nao e avaliavel: a trilha de BLC1 e a trilha injetada na fatia
    (f_inj ate f_inj + d*N_SLICE*tsamp), cada uma com meia-largura C.FREQ_TOL_HZ (100 Hz, a tolerancia da recuperacao)."""
    tol = C.FREQ_TOL_HZ * 1e-6
    a = f_inj; b = f_inj + drift * C.N_SLICE * C.TSAMP * 1e-6
    return [('blc1_publicado', blc1_track[0] - tol, blc1_track[1] + tol), ('injecao', min(a, b) - tol, max(a, b) + tol)]


def _masked_by(f, masks):
    return [name for name, lo, hi in masks if lo <= f <= hi]


def masked_nulls(offsets, f_inj, masks):
    """N-1, validacao: offsets (Hz) cuja posicao f_inj + offset cai numa trilha mascarada -> [(offset, [nomes])]."""
    return [(o, _masked_by(f_inj + o * 1e-6, masks)) for o in offsets if _masked_by(f_inj + o * 1e-6, masks)]


# ---------------------------------------------------------------- entradas reais
def plan_cases(plan):
    """os 3 ON de cadence A, em ordem de horario (ON1, ON2, ON3), e os 15 casos (on, fatia, i0, i1)."""
    ons = sorted([r for r in plan if r['role'] == CADENCE_ROLE and r['on_off'] == 'ON'], key=lambda r: r['utc_start'])
    if len(ons) != C.N_ON: raise Parar('plano com %d ON em cadence A (esperado 3)' % len(ons))
    cases = [(on + 1, k + 1, i0, i1) for on in range(C.N_ON) for k, (i0, i1) in enumerate(C.SLICES)]
    assert len(cases) == C.N_CASES
    return ons, cases


def _f(x):
    return float(x)


def validate_inputs(root, rawdir, logdir, phase1_path, md5rec_path):
    """9b.3/9d.3/9e: confere cabecalhos (fase 1) x referencia x plano x md5_reconcile, e cada fatia real x log da fase 2.
    Devolve (ons_info, cases). ons_info[on] = dict(stem, hdr, fch1_win, foff, tstart, ints{i: path}, log_sha256)."""
    plan = read_tsv(os.path.join(root, 'data', 'blc1', 'blc1_fetch_plan.tsv'))
    ref = {(r['band'], r['utc_start']): r for r in read_tsv(os.path.join(root, 'data', 'blc1', 'header_reference.tsv'))}
    with open(phase1_path, encoding='utf-8') as f:
        txt = f.read().splitlines()
    if not txt or 'parada: nao' not in txt[0]: raise Parar('fase 1 terminou com PARAR ou relatorio ilegivel')
    p1 = {r['stem']: r for r in read_tsv(phase1_path)}
    rec = {r['stem']: r for r in read_tsv(md5rec_path)}
    ons, cases = plan_cases(plan)
    info = {}; sess = None
    for n, r in enumerate(ons, 1):
        stem = stem_of(r); row = p1.get(stem); rr = rec.get(stem); rf = ref.get((r['band'], r['utc_start']))
        if row is None: raise Parar('%s fora do relatorio da fase 1' % stem)
        if rr is None: raise Parar('%s fora do md5_reconcile' % stem)
        if rf is None: raise Parar('%s fora da header_reference.tsv' % stem)
        if row['status'] != 'ok' or row['hdr_errors']: raise Parar('%s: fase 1 status %r, erros %r' % (stem, row['status'], row['hdr_errors']))
        if rr['status'] not in ('aceito_3_fontes', 'aceito_2_fontes'): raise Parar('%s: md5_reconcile status %r' % (stem, rr['status']))
        size = int(r['expected_size'])
        if not (int(row['content_length']) == size == int(rr['size_mac']) == int(rr['size_box']) == int(rf['size_bytes'])):
            raise Parar('%s: Content-Length/tamanhos divergem (9b.3a)' % stem)
        if int(row['n_int']) != int(r['n_int']) or int(r['n_int']) < C.SLICES[-1][1] + 1:
            raise Parar('%s: n_int %s/%s insuficiente para as 5 fatias' % (stem, row['n_int'], r['n_int']))
        try:
            hdr = dict(nchans=int(row['nchans']), nbits=int(row['nbits']), nifs=int(row['nifs']), tsamp=_f(row['tsamp']),
                       fch1=_f(row['fch1']), foff=_f(row['foff']), tstart=_f(row['tstart']))
            hlen = int(row['hdr_len'])
        except (KeyError, ValueError) as ex:
            raise Parar('%s: campo de cabecalho ilegivel na fase 1 (%s)' % (stem, ex))
        err = compare_header(hdr, hlen, rf, r['hdr_len_expected'])                     # 9d.3, mesmas tolerancias do blc1_fetch
        if hdr['nbits'] != 32 or hdr['nifs'] != 1: err.append('nbits/nifs %d/%d (esperado 32/1)' % (hdr['nbits'], hdr['nifs']))
        if err: raise Parar('%s: cabecalho diverge (9d.3): %s' % (stem, '; '.join(err)))
        if sess is None: sess = (hdr['fch1'], hdr['foff'])
        elif abs(sess[0] - hdr['fch1']) > 1e-9 or sess[1] != hdr['foff']: raise Parar('%s: fch1/foff difere dos outros ON da sessao (9d.3)' % stem)
        fc = [w for w in parse_windows(r['windows']) if w[0] == WIN_TAG]
        if len(fc) != 1 or fc[0][2] != NWIN: raise Parar('%s: janela %s de %d canais ausente no plano' % (stem, WIN_TAG, NWIN))
        wins = dict(x.split(':', 1) for x in row['windows(ch_c,lo,first_offset,stride,length)'].split())
        if wins.get(WIN_TAG) in (None, 'indeterminado_borda'):
            raise Parar('%s: janela %s em borda/ausente: CSE "indeterminado" (9d.6)' % (stem, WIN_TAG))
        ch_c, lo, first, stride, length = [int(x) for x in wins[WIN_TAG].split(',')]
        exp_cc = int(round((fc[0][1] - hdr['fch1']) / hdr['foff']))
        if (ch_c, lo, first, stride, length) != (exp_cc, exp_cc - NWIN // 2, hlen + (exp_cc - NWIN // 2) * 4, hdr['nchans'] * 4, BYTES_PER_INT):
            raise Parar('%s: offsets da janela %s na fase 1 nao batem com o cabecalho' % (stem, WIN_TAG))
        logp = os.path.join(logdir, 'raw_buffers_blc1_%s.sha256' % stem)
        if not os.path.exists(logp): raise Parar('%s: log de integridade da fase 2 ausente' % stem)
        logged = {}
        with open(logp, encoding='utf-8') as lf:
            for l in lf:
                t = l.split()
                if len(t) >= 4 and t[1].startswith('%s/%s/int_' % (stem, WIN_TAG)):
                    logged[t[1]] = (t[0], t[2], t[3])
        ints = {}; file_sd = {}
        for i in range(C.SLICES[0][0], C.SLICES[-1][1] + 1):                           # 0..89; 90..106 nao sao lidas (Adendo 9 item 4)
            rel = '%s/%s/int_%04d.bin' % (stem, WIN_TAG, i)
            if rel not in logged: raise Parar('%s ausente do log da fase 2' % rel)
            sha, off, ln = logged[rel]
            if off != 'offset=%d' % (first + i * stride) or ln != 'length=%d' % BYTES_PER_INT: raise Parar('%s: offset/length do log divergem' % rel)
            p = os.path.join(rawdir, rel)
            if not os.path.exists(p): raise Parar('%s ausente em --rawdir' % rel)
            if os.path.getsize(p) != BYTES_PER_INT: raise Parar('%s com %d B (esperado %d)' % (rel, os.path.getsize(p), BYTES_PER_INT))
            if sha256_file(p) != sha: raise Parar('%s: sha256 diverge do log da fase 2' % rel)
            x = np.fromfile(p, dtype='<f4')
            nbad = int((~np.isfinite(x)).sum())
            if nbad: raise Parar('%s: %d valores NaN/Inf (N-4): PARAR, nunca "nao recuperada"' % (rel, nbad))
            check_integrations(x, rel)                                                  # R-5: integracao zerada/variancia nula => PARAR
            file_sd[rel] = float(np.asarray(x, dtype='f8').std())
            ints[i] = p
        check_file_stds(file_sd)                                                        # S-3: quase constante, por arquivo => PARAR
        info[n] = dict(stem=stem, hdr=hdr, lo=lo, fch1_win=hdr['fch1'] + hdr['foff'] * lo, foff=hdr['foff'], ints=ints,
                       log_sha256=sha256_file(logp), utc_start=r['utc_start'])
    return info, cases


# ---------------------------------------------------------------- injecao / avaliacao
def check_integrations(arr, label):
    """R-5 (commit 10): PARAR (exit 3) se alguma integracao (linha) for zerada ou de variancia nula (todos os valores iguais), ou se
    o desvio dela for <= 1e-6 x a mediana dos desvios das integracoes da fatia. Um 1-D e tratado como uma integracao so (so o teste
    de valores iguais). Nunca vira \"nao recuperada\"."""
    a = np.asarray(arr, dtype='f8')
    if a.ndim == 1: a = a[None, :]
    sd = a.std(axis=1)
    for i in range(a.shape[0]):
        if not (a[i] != a[i, 0]).any():
            raise Parar('%s: integracao %d zerada ou de variancia nula (todos os valores iguais a %r) (R-5): PARAR' % (label, i, float(a[i, 0])))
    if a.shape[0] > 1:
        med = float(np.median(sd))
        for i in range(a.shape[0]):
            if sd[i] <= ZERO_VAR_REL * med:
                raise Parar('%s: integracao %d com desvio %.3g <= %g x mediana %.3g (R-5): PARAR' % (label, i, sd[i], ZERO_VAR_REL, med))


def check_file_stds(sds):
    """S-3 (commit 11): por ARQUIVO (cada int_NNNN.bin = 1 integracao), PARAR (exit 3) se o desvio dele for <= 1e-6 x a mediana dos
    desvios dos arquivos do mesmo ON (a mesma regra do R-5, que dentro de validate_inputs so pegava o 'todos os valores iguais').
    sds = {rotulo: desvio}. Nunca vira \"nao recuperada\"."""
    if len(sds) < 2: return
    med = float(np.median(list(sds.values())))
    for rel, sd in sds.items():
        if sd <= ZERO_VAR_REL * med:
            raise Parar('%s: desvio %.3g <= %g x mediana %.3g dos arquivos do ON (S-3, R-5 por arquivo): PARAR' % (rel, sd, ZERO_VAR_REL, med))


def slice_header(on, i0):
    """cabecalho SIGPROC da sub-banda: fch1/foff/tsamp/tstart da fase 1 (janela W1); demais campos iguais aos do CSE sintetico."""
    h = on['hdr']
    return build_sigproc(dict(telescope_id=4, machine_id=0, data_type=1, fch1=on['fch1_win'], foff=on['foff'], nchans=NWIN, nbits=32,
                              tstart=h['tstart'] + i0 * h['tsamp'] / 86400.0, tsamp=h['tsamp'], nifs=1, source_name=on['stem'],
                              src_raj=0.0, src_dej=0.0))


def inject_case(path, on, i0, i1, drift):
    """grava a fatia real (integracoes i0..i1) como .fil e injeta o sinal do 9d.1 como C.make_case, sem gerar ruido."""
    import setigen as stg
    from astropy import units as u
    real = np.stack([np.fromfile(on['ints'][i], dtype='<f4') for i in range(i0, i1 + 1)])
    if real.shape != (C.N_SLICE, NWIN): raise Parar('fatia com forma %r' % (real.shape,))
    nbad = int((~np.isfinite(real)).sum())
    if nbad: raise Parar('fatia %s %d-%d com %d valores NaN/Inf (N-4): PARAR, nunca "nao recuperada"' % (on['stem'], i0, i1, nbad))
    check_integrations(real, '%s %d-%d' % (on['stem'], i0, i1))                         # R-5 (inclui a mediana dos desvios da fatia)
    hb = slice_header(on, i0)
    with open(path, 'wb') as f:
        f.write(hb); real.tofile(f)
    fr = stg.Frame(waterfall=path)
    sigma = float(fr.noise_std)                                                      # 9e.10 (c)
    amp = C.SNR_PANEL * sigma / np.sqrt(C.N_PANEL)                                    # 9d.1
    f_inj = (on['fch1_win'] + on['foff'] * C.CHAN_IDX) * u.MHz                        # 9d.1 / 9e.10 (d): indice de armazenamento
    fr.add_signal(stg.constant_path(f_start=f_inj, drift_rate=drift * u.Hz / u.s),
                  stg.constant_t_profile(level=amp), stg.box_f_profile(width=C.DF_HZ * u.Hz), stg.constant_bp_profile(level=1))
    d = np.asarray(fr.data).reshape(C.N_SLICE, NWIN)
    if not fr.ascending:
        d = d[:, ::-1]
    nbad = int((~np.isfinite(d)).sum())
    if nbad or not np.isfinite(sigma) or not np.isfinite(amp) or sigma <= 0:
        raise Parar('copia injetada %s %d-%d com %d valores NaN/Inf (sigma %r) (N-4): PARAR' % (on['stem'], i0, i1, nbad, sigma))
    with open(path, 'wb') as f:
        f.write(hb); d.astype('<f4').tofile(f)
    injected = d.astype('f8') - real.astype('f8')
    rows = [np.where(injected[i] > 0.05 * amp)[0] for i in (0, C.N_SLICE - 1)]
    rob = robust_sigma(real)
    snr_eff, sd_turbo = turbo_snr_eff(d.astype('<f4'), amp)
    return dict(fch1_win_MHz=on['fch1_win'], foff_MHz=on['foff'], sigma_setigen=sigma, amplitude_per_integration=float(amp),
                expected_slice_snr=C.SNR_PANEL * np.sqrt(C.N_SLICE / C.N_PANEL), f_inj_start_MHz=float(f_inj.value),
                sigma_robusto_mad=rob, sigma_ratio_setigen_robusto=(sigma / rob) if rob > 0 else None,
                std_turbo_comp_stats=sd_turbo, snr_eff_turbo_stats=snr_eff,
                injected_channels_first_row=[int(x) for x in rows[0]], injected_channels_last_row=[int(x) for x in rows[1]])


def robust_sigma(real):
    """N-2 (commit 9), sigma robusto POR INTEGRACAO da fatia real ANTES da injecao (metodo exato, o da auditoria da Kryptos):
    (1) s = soma no tempo das N_SLICE integracoes, em float64; (2) forma da banda = scipy.ndimage.median_filter(s, size=1001,
    mode='nearest'); (3) r = s - forma; (4) sigma = 1,4826 * mediana(|r - mediana(r)|) / sqrt(N_SLICE).
    E so registro (descritivo): a amplitude injetada continua sendo a do PREREG (9e.10 (c), Frame.noise_std)."""
    from scipy.ndimage import median_filter
    s = np.asarray(real, dtype='f8').sum(axis=0)
    r = s - median_filter(s, size=ROBUST_MEDFILT, mode='nearest')
    return float(MAD_TO_SIGMA * np.median(np.abs(r - np.median(r))) / np.sqrt(real.shape[0]))


def turbo_snr_eff(data, amp):
    """N-2/N-3 (commit 9): S/N efetivo da injecao na escala do turboSETI: N_SLICE*A / desvio de comp_stats() (turbo_seti
    helper_functions, a mesma chamada de find_doppler.py linha 414: espectro somado no tempo, cortado entre os percentis 5-95),
    calculado sobre a copia injetada (o que o turboSETI le). Devolve (snr_eff, desvio)."""
    from turbo_seti.find_doppler.helper_functions import comp_stats
    _, sd = comp_stats(np.asarray(data, dtype='f4').sum(axis=0), xp=np)
    sd = float(sd)
    return (float(data.shape[0] * amp / sd) if sd > 0 else None), sd


def window_range_MHz(on):
    a = on['fch1_win']; b = on['fch1_win'] + on['foff'] * (NWIN - 1)
    return min(a, b), max(a, b)


def false_alarms(hits, f_inj, drift, offsets, rng_MHz, masks):
    """9b.2: o criterio de recuperacao aplicado em f_inj + offset (400 offsets do 6.C1-b). Offset cuja posicao (+-100 Hz) sai da janela
    = 'indeterminado' (leitura do 9d.6) e fica fora do denominador. N-1 (commit 9): offset cuja posicao cai numa trilha mascarada
    (mask_intervals: BLC1 publicado ou injecao, +-100 Hz) = 'indeterminado (mascarado)', tambem fora do denominador."""
    lo, hi = rng_MHz; n_ok = n_fa = n_out = n_mask = 0
    for o in offsets:
        f = f_inj + o * 1e-6
        if f - C.FREQ_TOL_HZ * 1e-6 < lo or f + C.FREQ_TOL_HZ * 1e-6 > hi: n_out += 1; continue
        if _masked_by(f, masks): n_mask += 1; continue
        n_ok += 1; n_fa += int(C.evaluate(hits, f, drift)[0])
    return dict(null_evaluable=n_ok, null_matches=n_fa, null_out_of_window_indeterminado=n_out, null_masked_indeterminado=n_mask)


def shifted_blc1_hits(hits, blc1_mask, drift):
    """R-2 (commit 10, so registro; nao entra em classify): hits do turboSETI com deriva compativel com a de BLC1 (|d - d_inj| <=
    C.DRIFT_TOL) que ficam FORA da mascara publicada (blc1_mask = (nome, lo, hi) de mask_intervals) mas a <= 500 Hz da borda dela:
    um possivel 'BLC1 deslocado' que a mascara nao cobre. Devolve lista ordenada por frequencia.
    S-4 (commit 11): cada hit traz tambem a distancia ate a borda da BANDA publicada de BLC1 (a mascara e a banda +- C.FREQ_TOL_HZ,
    100 Hz): dist_from_band_Hz = dist_from_mask_Hz + C.FREQ_TOL_HZ; 'side' = 'baixo' ou 'alto' (lado da banda onde o hit esta)."""
    _, lo, hi = blc1_mask; out = []
    tol = C.FREQ_TOL_HZ * 1e-6; band_lo, band_hi = lo + tol, hi - tol
    for h in hits:
        f = h['freq_MHz']
        if lo <= f <= hi or abs(h['drift'] - drift) > C.DRIFT_TOL: continue
        dist = (lo - f if f < lo else f - hi) * 1e6
        if dist <= SHIFT_RANGE_HZ:
            dband = (band_lo - f if f < lo else f - band_hi) * 1e6
            out.append(dict(freq_MHz=f, drift=h['drift'], snr=h['snr'], dist_from_mask_Hz=dist, dist_from_band_Hz=dband,
                            side=('baixo' if f < lo else 'alto')))
    return sorted(out, key=lambda r: r['freq_MHz'])


def snr_partial(results, srange):
    """R-3 (commit 10) / S-2 (commit 11): casos com S/N efetivo fora da faixa registrada (ou indefinido). Mais de SNR_OUT_MAX (3) dos 15 =>
    qualificador '(parcial)' no veredito, com o motivo, em redacao propria ('por faixa de S/N efetivo: N/15 fora'), distinta da do 9d.8
    (completude). Descritivo: nao altera 'recovered', a completude nem classify(). Devolve (n_fora, parcial, motivo)."""
    n_out = sum(1 for r in results if not r['snr_eff_in_range'])
    if n_out > SNR_OUT_MAX:
        return n_out, True, ('(parcial) por faixa de S/N efetivo: %d/%d fora da faixa registrada min=%r max=%r (snr_eff_turbo_stats; limite: mais de %d); '
                             'descritivo, a contagem de recuperadas nao muda (R-3)' % (n_out, len(results), srange[0], srange[1], SNR_OUT_MAX))
    return n_out, False, None


def classify(nrec, n=C.N_CASES):
    """9b.2/9d.8: completude = recuperadas/n. < 50% => ausencia de BLC1 nos OFF 'nao informativa' e '(parcial)' POR COMPLETUDE (S-2: o texto
    diz o motivo, com redacao propria, distinta da do S/N efetivo)."""
    comp = nrec / n
    if comp < C.COMPLETENESS_MIN:
        return comp, 'nao_informativa', ('(parcial) por completude do CSE (9b.2, 9d.8): recuperadas %d/%d = %.3f < %.2f; ausencia de BLC1 nos OFF '
                                          '= "nao informativa"' % (nrec, n, comp, C.COMPLETENESS_MIN))
    return comp, 'informativa', 'completude >= 50%: o CSE nao torna a ausencia nos OFF nao informativa (9b.2)'


def build_verdict(cls_text, cls, snr_parcial, snr_motivo):
    """S-2: texto do veredito + os motivos de '(parcial)' como lista de chaves. Motivos possiveis, independentes e cumulativos:
    'completude_9d8' (classify: completude < 50%) e 'faixa_snr_efetivo' (snr_partial: mais de 3 dos 15 fora da faixa). Sem motivo, sem '(parcial)'.
    Devolve (texto, [chaves])."""
    reasons = []
    if cls == 'nao_informativa': reasons.append('completude_9d8')
    if snr_parcial: reasons.append('faixa_snr_efetivo')
    text = cls_text if not snr_parcial else '%s; %s' % (cls_text, snr_motivo)
    return text, reasons


# ---------------------------------------------------------------- principal
def _log_options(outdir, a, mode):
    os.makedirs(outdir, exist_ok=True)
    line = '%s  %s  modo=%s  rawdir=%s  logdir=%s  phase1=%s  md5_reconcile=%s  null_offsets=%s  keep_injected=%s' % (
        datetime.datetime.now(datetime.timezone.utc).isoformat(), SCRIPT, mode, a.rawdir, a.logdir, a.phase1_report, a.md5_reconcile,
        a.null_offsets, a.keep_injected)
    with open(os.path.join(outdir, OUT_LOG), 'a', encoding='utf-8') as f:
        f.write(line + '\n')
    print('opcoes do operador:', line)


def run(a):
    root = os.path.abspath(a.root)
    rel = lambda p: os.path.relpath(os.path.abspath(p), root)
    phase1 = a.phase1_report if os.path.isabs(a.phase1_report) else os.path.join(root, a.phase1_report)
    md5rec = a.md5_reconcile if os.path.isabs(a.md5_reconcile) else os.path.join(root, a.md5_reconcile)
    nulls = a.null_offsets if os.path.isabs(a.null_offsets) else os.path.join(root, a.null_offsets)
    pub = os.path.join(root, 'data', 'blc1', 'blc1_published.tsv')
    for p in (phase1, md5rec, nulls):
        if not os.path.abspath(p).startswith(root + os.sep): raise Parar('entrada registrada tem de estar dentro do repositorio: %s' % p)
    shas = check_gate(root, (rel(phase1), rel(md5rec), rel(nulls)))
    shas['data/blc1/blc1_published.tsv'] = check_published(pub)
    versions = check_versions()
    srange = snr_range(root)                                                         # N-2: faixa do S/N efetivo
    if srange is None and not a.dry_run:
        raise Parar('faixa aceita do S/N efetivo (%s) indeterminado: a registrar no NOTES.md antes da rodada real (N-2)' % SNR_RANGE_KEY)
    offsets = load_null_offsets(nulls)
    drift, vals = C.read_drift(pub)
    info, cases = validate_inputs(root, a.rawdir, a.logdir, phase1, md5rec)
    ons, _ = plan_cases(read_tsv(os.path.join(root, 'data', 'blc1', 'blc1_fetch_plan.tsv')))
    track = blc1_track_MHz(pub, ons)
    f_injs = sorted({info[k]['fch1_win'] + info[k]['foff'] * C.CHAN_IDX for k in (1, 2, 3)})
    flagged = {}
    for fi in f_injs:
        for o, names in masked_nulls(offsets, fi, mask_intervals(fi, drift, track)): flagged[o] = names
    print('entradas validas: 3 ON (%s), 15 casos, 400 offsets nulos; deriva injetada %.7f Hz/s (media dos paineis 1-3)' % (
        ', '.join(info[k]['stem'] for k in (1, 2, 3)), drift))
    print('trilha publicada de BLC1 nos ON de cadence A: %.7f-%.7f MHz (mascarada +-%.0f Hz nos nulos, N-1)' % (track[0], track[1], C.FREQ_TOL_HZ))
    if flagged:
        print('AVISO (N-1): %d offset(s) nulo(s) caem em trilha mascarada -> "indeterminado (mascarado)", fora do denominador: %s' % (
            len(flagged), ', '.join('%+.1f Hz (m=%d, %s)' % (o, int(round(o / NULL_UNIT_HZ)), '+'.join(n)) for o, n in sorted(flagged.items()))))
    print('faixa aceita do S/N efetivo (N-2): %s' % ('min=%r max=%r' % srange if srange else 'indeterminado: a registrar antes da rodada real'))
    if a.dry_run:
        for on, k, i0, i1 in cases:
            o = info[on]
            print('  [dry-run] caso ON%d fatia %d (%d-%d): f_inj %.9f MHz (canal 48000 da janela W1, foff %+.6e MHz)' % (
                on, k, i0, i1, o['fch1_win'] + o['foff'] * C.CHAN_IDX, o['foff']))
        if srange is None: print('dry-run: a rodada real seria RECUSADA (exit 3) ate a linha %s ser registrada no NOTES.md' % SNR_RANGE_KEY)
        print('dry-run: nada foi escrito; turboSETI nao rodou')
        return 0
    _log_options(a.outdir, a, 'execucao')
    np.random.seed(C.SEED_CSE); _rng = np.random.default_rng(C.SEED_CSE)            # 9d.1 seed +24 (nao consumida no caminho real)
    work = tempfile.mkdtemp(prefix='cse_real_work_', dir=a.outdir)
    results = []
    try:
        for n, (on, k, i0, i1) in enumerate(cases, 1):
            o = info[on]
            p = os.path.join(work, 'cse_real_ON%d_slice%d.fil' % (on, k))
            meta = inject_case(p, o, i0, i1, drift)
            if meta['injected_channels_first_row'] != [C.CHAN_IDX]:
                raise Parar('injecao fora do canal 48 000 na 1a integracao: %r' % meta['injected_channels_first_row'][:5])
            dat = C.run_turbo(p, work)
            hits = C.read_hits(dat)
            ok, best = C.evaluate(hits, meta['f_inj_start_MHz'], drift)
            fa = false_alarms(hits, meta['f_inj_start_MHz'], drift, offsets, window_range_MHz(o),
                              mask_intervals(meta['f_inj_start_MHz'], drift, track))
            se = meta['snr_eff_turbo_stats']
            shifted = shifted_blc1_hits(hits, mask_intervals(meta['f_inj_start_MHz'], drift, track)[0], drift)         # R-2
            results.append(dict(case=n, on=on, slice=k, stem=o['stem'], integrations='%d-%d' % (i0, i1), recovered=bool(ok),
                                n_hits=len(hits), best_hit_within_100Hz=best,
                                blc1_shifted_hits_outside_mask=shifted, n_blc1_shifted_hits=len(shifted), snr_turbo_hit=(best['snr'] if best else None),
                                snr_eff_in_range=(None if se is None else bool(srange[0] <= se <= srange[1])), **fa, **meta))
            print('caso %2d ON%d fatia %d (%d-%d): %s; melhor hit <=100 Hz: %s; nulos %d/%d' % (
                n, on, k, i0, i1, 'recuperada' if ok else 'nao recuperada',
                ('SNR %.2f dF %.1f Hz dd %.4f Hz/s' % (best['snr'], best['df_hz'], best['dd'])) if best else 'nenhum',
                fa['null_matches'], fa['null_evaluable']))
    finally:
        if not a.keep_injected:
            shutil.rmtree(work, ignore_errors=True)
    nrec = sum(r['recovered'] for r in results)
    comp, cls, text = classify(nrec)
    n_out_snr, snr_parcial, snr_motivo = snr_partial(results, srange)
    text, parcial_reasons = build_verdict(text, cls, snr_parcial, snr_motivo)         # S-2: o veredito diz por que e (parcial)
    n_ev = sum(r['null_evaluable'] for r in results); n_fa = sum(r['null_matches'] for r in results)
    n_mask = sum(r['null_masked_indeterminado'] for r in results)
    out = dict(script=SCRIPT, script_sha256=shas[SCRIPT], cse_offcompleteness_sha256=shas['src/cse_offcompleteness.py'],
               nature=WORDING, synthetic_only=False, input_sha256=shas, versions=versions, seed=C.SEED_CSE, null_offsets_seed_declared=NULL_SEED,
               drift_injected_Hz_s=drift, drift_panels_1_3=vals, snr_panel_107=C.SNR_PANEL,
               expected_slice_snr=C.SNR_PANEL * np.sqrt(C.N_SLICE / C.N_PANEL),
               criteria=dict(snr_min=C.SNR_MIN, freq_tol_Hz=C.FREQ_TOL_HZ, drift_tol_Hz_s=C.DRIFT_TOL, completeness_min=C.COMPLETENESS_MIN),
               turbo_params=C.TURBO, slices_used=C.SLICES, window=WIN_TAG, channel_index=C.CHAN_IDX,
               phase2_logs_sha256={info[k]['stem']: info[k]['log_sha256'] for k in (1, 2, 3)},
               recovered=nrec, denominator=C.N_CASES, completeness=comp, off_absence_classification=cls, verdict=text,
               parcial=bool(parcial_reasons), parcial_reasons=parcial_reasons,
               false_alarm=dict(null_evaluable=n_ev, null_matches=n_fa, rate=(n_fa / n_ev) if n_ev else None,
                                null_masked_indeterminado=n_mask, masked_offsets_flagged_Hz=sorted(flagged),
                                blc1_track_MHz=list(track), mask_half_width_Hz=C.FREQ_TOL_HZ,
                                note='descritivo (9b.2); nao muda a classificacao; mascarados = "indeterminado (mascarado)" (N-1)'),
               snr_effective=dict(accepted_range_registered=list(srange), quantity='snr_eff_turbo_stats',
                                  n_cases_in_range=sum(1 for r in results if r['snr_eff_in_range']),
                                  n_cases_out_of_range=n_out_snr, out_of_range_max_allowed=SNR_OUT_MAX, parcial=snr_parcial, parcial_reason=snr_motivo,
                                  note='nominal 4,18 (9d.1) nao e o S/N na escala do turboSETI (N-3); descritivo, nao muda a classificacao'),
               cases=results)
    jp = os.path.join(a.outdir, OUT_JSON); tp = os.path.join(a.outdir, OUT_TSV)
    with open(jp, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(out, f, indent=1, ensure_ascii=False, sort_keys=True, default=float); f.write('\n')
    cols = ['case', 'on', 'slice', 'stem', 'integrations', 'f_inj_start_MHz', 'sigma_setigen', 'amplitude_per_integration', 'recovered',
            'n_hits', 'null_evaluable', 'null_matches', 'null_out_of_window_indeterminado', 'null_masked_indeterminado',
            'sigma_robusto_mad', 'sigma_ratio_setigen_robusto', 'snr_eff_turbo_stats', 'snr_turbo_hit', 'snr_eff_in_range',
            'n_blc1_shifted_hits']
    with open(tp, 'w', encoding='utf-8', newline='') as f:
        f.write('# CSE em dado real (%s); %s\n' % (SCRIPT, WORDING))
        w = csv.DictWriter(f, fieldnames=cols, delimiter='\t', lineterminator='\n', extrasaction='ignore'); w.writeheader()
        for r in results: w.writerow({c: (repr(r[c]) if isinstance(r[c], float) else r[c]) for c in cols})
    with open(os.path.join(a.outdir, OUT_SHA), 'w', encoding='utf-8', newline='\n') as f:
        for name in (OUT_JSON, OUT_TSV): f.write('%s  %s\n' % (sha256_file(os.path.join(a.outdir, name)), name))
    if snr_parcial: print('AVISO (R-3): %s' % snr_motivo)
    for r in results:
        for h in r['blc1_shifted_hits_outside_mask']:
            print('R-2/S-4 caso %d: hit deslocado %.7f MHz (%s da banda publicada): a %.1f Hz da borda da mascara e a %.1f Hz da borda da banda' % (
                r['case'], h['freq_MHz'], h['side'], h['dist_from_mask_Hz'], h['dist_from_band_Hz']))
    print('CSE em dado real: recuperadas %d/%d = %.3f -> %s' % (nrec, C.N_CASES, comp, text))
    print('falsos alarmes (9b.2, descritivo): %d de %d posicoes nulas avaliaveis (%d "indeterminado (mascarado)", N-1)' % (n_fa, n_ev, n_mask))
    return 0


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--rawdir', required=True, help='diretorio --rawdir da fase 2 (<stem>/W1/int_NNNN.bin)')
    ap.add_argument('--logdir', required=True, help='diretorio com os logs raw_buffers_blc1_<stem>.sha256 da fase 2')
    ap.add_argument('--null-offsets', required=True,
                    help='OBRIGATORIO, sem padrao: TSV com os 400 offsets do 6.C1-b (coluna offset_Hz; "# seed=20261240"); sha256 no NOTES.md')
    ap.add_argument('--phase1-report', default=PHASE1_DEFAULT, help='relatorio da fase 1 registrado (padrao: artefato do run 48485660934)')
    ap.add_argument('--md5-reconcile', default=MD5REC_DEFAULT, help='md5_reconcile.tsv registrado (padrao: artefato do run 48485660934)')
    ap.add_argument('--outdir', default=os.path.join(ROOT, 'runs', 'blc1', 'cse_real'))
    ap.add_argument('--root', default=ROOT, help='raiz do repositorio (testes)')
    ap.add_argument('--keep-injected', action='store_true', help='nao apagar os .fil com injecao (derivados de dado bruto: nunca publicar)')
    ap.add_argument('--dry-run', action='store_true', help='valida tudo e nao escreve nada')
    return ap


def main(argv=None):
    a = build_parser().parse_args(argv)
    try:
        with sem_rede():
            return run(a)
    except Parar as ex:
        print('PARAR: %s' % ex, file=sys.stderr)
        return 3


if __name__ == '__main__':
    sys.exit(main())

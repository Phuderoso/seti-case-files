#!/usr/bin/env python3
"""make_snr_range.py - faixa aceita do S/N efetivo do CSE em dado real (commit 10, decisao R-3 da SETI; NOTES, secao Commit 10).

Grandeza: `snr_eff_turbo_stats` do src/cse_realdata_adapter.py = 18*A / desvio de comp_stats() do turboSETI (espectro somado no tempo,
cortado nos percentis 5-95), calculado sobre a copia injetada. Com a amplitude do PREREG (9d.1: A = 10,2*sigma/sqrt(107), sigma =
Frame.noise_std) e ruido branco perfeito o valor esperado fica perto de 5,22 (NOTES, commit 9, N-3), nao no 4,18 nominal.

Este script SO USA DADO SINTETICO e nao le nenhum byte de BLC1: ele gera N = 200 fatias sinteticas de ruido branco gaussiano de banda plana
(media 10, desvio 1, float32) com a MESMA geometria das fatias reais (18 integracoes x 65 536 canais, janela W1: fch1, foff, tsamp e
tstart do ON1 lidos do relatorio REGISTRADO da fase 1, so metadados de cabecalho; canal 48 000 = f_inj; deriva da media dos paineis 1-3 de
blc1_published.tsv) e passa cada uma pelo MESMO codigo de injecao do adaptador (`cse_realdata_adapter.inject_case`, o caminho real).
O turboSETI nao e executado: so o desvio de comp_stats e o S/N efetivo.

Seed: 20261240 + 1 = 20261241 (numpy.random.default_rng, uma unica sequencia: fatia i usa as normais seguintes). 20261240 e a base do
6.C1-b (20261209+31); o offset +1 nao tem uso anterior no repositorio (conferido no NOTES, no PREREG, nos addenda e nos scripts).
Faixa aceita = percentis 2,5 e 97,5 (numpy.percentile, interpolacao linear) de `snr_eff_turbo_stats`, arredondados a 4 casas.

uso: python src/make_snr_range.py --out <tabela.tsv>   (recusa sobrescrever; ~poucos minutos; nenhuma rede)
"""
import argparse, os, shutil, sys, tempfile
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
import cse_offcompleteness as C                                          # noqa: E402
import cse_realdata_adapter as A                                         # noqa: E402
from blc1_fetch import Parar, read_tsv, stem_of                         # noqa: E402

SEED_BASE = 20261240
SEED_OFFSET = 1
SEED = SEED_BASE + SEED_OFFSET                                           # 20261241
N = 200
MEAN, STD = 10.0, 1.0
PCT = (2.5, 97.5)
COLS = ['i', 'sigma_setigen', 'amplitude_per_integration', 'std_turbo_comp_stats', 'snr_eff_turbo_stats', 'sigma_robusto_mad']


def geometry(root):
    """fch1_win, foff, tsamp, tstart do ON1 de cadence A (janela W1), do relatorio REGISTRADO da fase 1 (so metadados)."""
    plan = read_tsv(os.path.join(root, 'data', 'blc1', 'blc1_fetch_plan.tsv'))
    ons, _ = A.plan_cases(plan)
    stem = stem_of(ons[0])
    p1 = {r['stem']: r for r in read_tsv(os.path.join(root, A.PHASE1_DEFAULT))}[stem]
    lo = int(dict(x.split(':', 1) for x in p1['windows(ch_c,lo,first_offset,stride,length)'].split())['W1'].split(',')[1])
    fch1, foff = float(p1['fch1']), float(p1['foff'])
    return dict(fch1_win=fch1 + foff * lo, foff=foff, hdr=dict(tsamp=float(p1['tsamp']), tstart=float(p1['tstart'])), stem='sintetico_ON1')


def compute_range(values):
    """(p2,5, p97,5, mediana) de uma lista de S/N efetivos; a faixa registrada e (round(p2,5; 4), round(p97,5; 4))."""
    v = np.asarray(values, dtype='f8')
    lo, hi = np.percentile(v, PCT)
    return float(lo), float(hi), float(np.median(v))


def registered_range(values):
    lo, hi, _ = compute_range(values)
    return round(lo, 4), round(hi, 4)


def parse_table(path):
    """le a tabela gerada: lista de dicts com as colunas numericas (linhas '#' ignoradas)."""
    rows = read_tsv(path)
    return [{c: (int(r[c]) if c == 'i' else float(r[c])) for c in COLS} for r in rows]


def make_slices(root, n=N, seed=SEED, mean=MEAN, std=STD, drift=None):
    """gera n fatias sinteticas e devolve a lista de dicts (uma por fatia), na ordem da sequencia da seed."""
    if drift is None:
        pub = os.path.join(root, 'data', 'blc1', 'blc1_published.tsv'); A.check_published(pub); drift, _ = C.read_drift(pub)
    geo = geometry(root); rng = np.random.default_rng(seed); out = []
    work = tempfile.mkdtemp(prefix='make_snr_range_')
    try:
        for i in range(n):
            ints = {}
            for k in range(C.N_SLICE):
                p = os.path.join(work, 'int_%04d.bin' % k)
                rng.normal(mean, std, A.NWIN).astype('<f4').tofile(p); ints[k] = p
            on = dict(geo, ints=ints)
            meta = A.inject_case(os.path.join(work, 'slice.fil'), on, 0, C.N_SLICE - 1, drift)
            out.append(dict(i=i, sigma_setigen=meta['sigma_setigen'], amplitude_per_integration=meta['amplitude_per_integration'],
                            std_turbo_comp_stats=meta['std_turbo_comp_stats'], snr_eff_turbo_stats=meta['snr_eff_turbo_stats'],
                            sigma_robusto_mad=meta['sigma_robusto_mad']))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return out


def render(rows, seed=SEED):
    v = [r['snr_eff_turbo_stats'] for r in rows]
    lo, hi, med = compute_range(v); rlo, rhi = registered_range(v)
    head = ['# faixa aceita do S/N efetivo do CSE em dado real (commit 10, R-3); gerado por src/make_snr_range.py; SO sintetico, nenhum dado de BLC1',
            '# grandeza=snr_eff_turbo_stats (escala do turboSETI, comp_stats); amplitude do PREREG 9d.1 (Frame.noise_std); ruido branco plano N(%g,%g)' % (MEAN, STD),
            '# seed=%d (base %d + offset %d); n=%d fatias de %d integracoes x %d canais; geometria do ON1 (relatorio registrado da fase 1)' % (
                seed, SEED_BASE, seed - SEED_BASE, len(rows), C.N_SLICE, A.NWIN),
            '# percentis %s (numpy.percentile, interpolacao linear): p2.5=%r p97.5=%r mediana=%r media=%r desvio=%r min=%r max=%r' % (
                '2.5-97.5', lo, hi, med, float(np.mean(v)), float(np.std(v, ddof=1)), float(np.min(v)), float(np.max(v))),
            '# FAIXA REGISTRADA (4 casas): min=%.4f max=%.4f' % (rlo, rhi),
            '\t'.join(COLS)]
    return '\n'.join(head + ['\t'.join(repr(r[c]) if c != 'i' else str(r[c]) for c in COLS) for r in rows]) + '\n'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--out', required=True, help='tabela TSV de saida (nao sobrescreve)')
    ap.add_argument('--root', default=ROOT)
    ap.add_argument('--n', type=int, default=N, help='somente teste/diagnostico: numero de fatias (o registro usa 200)')
    a = ap.parse_args(argv)
    if os.path.exists(a.out):
        print('PARAR: %s ja existe (nao sobrescrevo)' % a.out, file=sys.stderr); return 3
    try:
        A.check_versions()
        rows = make_slices(a.root, a.n)
    except Parar as ex:
        print('PARAR: %s' % ex, file=sys.stderr); return 3
    with open(a.out, 'w', encoding='utf-8', newline='') as f:
        f.write(render(rows))
    v = [r['snr_eff_turbo_stats'] for r in rows]
    lo, hi, med = compute_range(v)
    print('%d fatias sinteticas (seed %d): mediana %.4f, p2.5 %.4f, p97.5 %.4f -> FAIXA_SNR_EFETIVO_CSE: min=%.4f max=%.4f' % (
        len(rows), SEED, med, lo, hi, *registered_range(v)))
    return 0


if __name__ == '__main__':
    sys.exit(main())

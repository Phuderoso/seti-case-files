#!/usr/bin/env python3
"""make_null_offsets.py - gera, de forma deterministica, o arquivo dos 400 offsets nulos do 6.C1-b (Adendo 9 item 6.C1-b; 9b.2) (commit 9, N-5).

Regra (PREREG 6.C1-b e 9b.2; o sorteio em si nao esta escrito no PREREG, esta e a leitura registrada no NOTES, commit 9):
  - offsets = m * 80,1 Hz com m inteiro, nos DOIS sinais;
  - 2 kHz <= |m * 80,1 Hz| <= 80 kHz  =>  25 <= |m| <= 998  (24*80,1 = 1922,4 < 2000; 999*80,1 = 80019,9 > 80000);
  - 400 valores SEM repeticao, sorteados com numpy.random.default_rng(20261209 + 31).choice(pool, 400, replace=False), onde
    pool = [25, 26, ..., 998] seguido de [-25, -26, ..., -998] (nessa ordem), mantida a ordem do sorteio;
  - saida: linhas '# ...' (uma delas '# seed=20261240'), cabecalho 'm<TAB>offset_Hz', valores com 1 casa decimal (exatos).
O arquivo e o formato aceito por src/cse_realdata_adapter.py --null-offsets (load_null_offsets). Este script NAO registra nada:
o sha256 do arquivo gerado tem de ir para o NOTES.md antes da rodada real. Nao usa rede nem le dado de BLC1.

uso: python src/make_null_offsets.py --out <arquivo.tsv>   (recusa sobrescrever arquivo existente)
"""
import argparse, os, sys
import numpy as np

SEED_MASTER = 20261209
SEED = SEED_MASTER + 31                          # 20261240 (PREREG item 8 (e): pente/OFF-estatistica +31)
UNIT_HZ = 80.1
M_MIN, M_MAX = 25, 998
N = 400


def pool():
    pos = np.arange(M_MIN, M_MAX + 1, dtype=np.int64)
    return np.concatenate([pos, -pos])


def draw(seed=SEED):
    ms = np.random.default_rng(seed).choice(pool(), size=N, replace=False)
    return [int(m) for m in ms]


def render(ms, seed=SEED):
    lines = ['# offsets nulos do 6.C1-b (9b.2): m*80,1 Hz, 2-80 kHz, 400 sem repeticao; gerado por src/make_null_offsets.py',
             '# seed=%d' % seed,
             '# sorteio: numpy.random.default_rng(seed).choice([25..998] + [-25..-998], 400, replace=False), ordem do sorteio',
             'm\toffset_Hz']
    lines += ['%d\t%.1f' % (m, m * UNIT_HZ) for m in ms]
    return '\n'.join(lines) + '\n'


def check(ms):
    assert len(ms) == N and len(set(ms)) == N
    for m in ms:
        assert M_MIN <= abs(m) <= M_MAX and 2000.0 <= abs(m * UNIT_HZ) <= 80000.0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--out', required=True, help='arquivo TSV de saida (nao sobrescreve)')
    a = ap.parse_args(argv)
    if os.path.exists(a.out):
        print('PARAR: %s ja existe (nao sobrescrevo)' % a.out, file=sys.stderr); return 3
    ms = draw(); check(ms)
    with open(a.out, 'w', encoding='utf-8', newline='') as f:
        f.write(render(ms))
    print('%d offsets escritos em %s (seed %d); registre o sha256 no NOTES.md antes da rodada real' % (len(ms), a.out, SEED))
    return 0


if __name__ == '__main__':
    sys.exit(main())

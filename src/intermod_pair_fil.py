#!/usr/bin/env python3
"""intermod_pair_fil.py - checagem de intermodulacao do Adendo 9 item 7d (+ 9b/9d) sobre .fil de UMA integracao (espectro completo, 2^25 canais).
Arquivos previstos: PROXCEN_S 2019-04-29 12:58:19 e J1644-4559_S 14:31:11 (134 MB cada; os unicos downloads inteiros permitidos), ja conferidos pelo canario (blc1_fetch.py).

Metodo (fixado antes dos dados; ver PREREG.md, Adendos 9 7d, 9b, 9d):
  1. linha de base do espectro = mediana por blocos de 512 canais (interpolada); z = (r - mediana(r))/(1,4826*MAD(r)), r = espectro/linha de base.
  2. portadoras fortes = maximos locais com z > 20, as 300 de maior z.
  3. alvos = f_BLC1 (982,0026 MHz) e os companheiros de Sheikh f_BLC1 + n*2,000004 MHz, n = -135 (~712), -63 (~856), +40 (~1062).
  4. casamentos: a*f1 + b*f2 = alvo, |a|+|b| <= 3, a,b != 0, portadoras DISTINTAS (A=B: i<j), mais k*f = alvo (k = 2, 3); tolerancia
     (|a|+|b|)/2 + 1/2 canais (limite de quantizacao do pico de cada portadora e do alvo).
  5. linha de base: 500 frequencias-controle por alvo, c = alvo + U(-5,5) MHz com |c-alvo| > 0,05 MHz (seed 20261209+23); para pares casados com
     DF = |f1-f2| < 1 MHz, 500 controles de DF uniformes em [0,5DF; 1,5DF] (licao MLc2). So conta como RFI se a fracao de controles com casamentos >= os do alvo for < 5%.
  6. pente de N MHz (N = 2,000004 e 1): membros f_BLC1 + k*N, k = -2,-1,+1,+2 dentro da banda; membro = portadora (z>20) a <= 2 kHz da previsao
     (espectro de 1 integracao: SEM deriva; tolerancias de deriva 0,027 (primaria) e 0,01 Hz/s (sensibilidade) valem para os arquivos de varias integracoes e so sao registradas aqui).
     9d.5: o veto so conta se a taxa do mesmo teste em 400 previsoes deslocadas (m*80,1 Hz inteiros, 2-80 kHz da previsao, seed 20261209+25) for < 5%.
  7. teste descritivo da hipotese de Sheikh: pares de portadoras com |f1-f2| = j*N (j=1..3), com 500 controles de N' uniformes em [0,5N; 1,5N].
Biblioteca: numpy (scipy nao e necessario). Saida: JSON por arquivo em --outdir (nunca dados brutos). O espectro e lido da memoria; o .fil e apagado so se --delete-input.
Uso: python3 src/intermod_pair_fil.py ARQ1.fil [ARQ2.fil] [--outdir runs/blc1/intermod]
"""
import argparse, hashlib, json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from blc1_fetch import parse_sigproc   # leitor SIGPROC (biblioteca padrao)

F_BLC1 = 982.0026
NU = 2.000004
COMPANIONS = {'n=-135': -135, 'n=-63': -63, 'n=+40': 40}
SEED = 20261209
SEED_INTERMOD = SEED + 23
SEED_VETO = SEED + 25
Z_MIN = 20.0
N_CARRIERS = 300
N_CONTROLS = 500
N_SHIFTS = 400
COMB_TOL_MHZ = 0.002            # +-2 kHz (Adendo 9 item 7c)
COMB_KS = (-2, -1, 1, 2)
PAIR_ABS_SUM_MAX = 3
DRIFT_TOL = dict(primaria_Hz_s=0.027, sensibilidade_Hz_s=0.01, nota='espectro de 1 integracao nao mede deriva; registradas para os arquivos multi-integracao (9b.1)')

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()

def read_fil_single(path):
    with open(path, 'rb') as f:
        head = f.read(4096)
    h, hlen = parse_sigproc(head)
    if h.get('nbits') != 32 or h.get('nifs') != 1: raise SystemExit('esperado nbits=32 e nifs=1')
    n = h['nchans']; size = os.path.getsize(path)
    if size != hlen + 4 * n: raise SystemExit('o arquivo nao e de 1 integracao (tamanho %d != %d)' % (size, hlen + 4 * n))
    spec = np.fromfile(path, dtype='<f4', count=n, offset=hlen)
    return h, spec

def strong_carriers(spec, block=512, zmin=Z_MIN, ncar=N_CARRIERS):
    n = spec.size; nb = n // block
    meds = np.median(spec[:nb * block].reshape(nb, block), axis=1).astype('f8')
    centers = (np.arange(nb) + 0.5) * block - 0.5
    base = np.interp(np.arange(n), centers, meds)
    base[base <= 0] = np.median(base[base > 0]) if np.any(base > 0) else 1.0
    r = (spec / base).astype('f4')
    med = np.median(r); mad = np.median(np.abs(r - med)) * 1.4826
    z = (r - med) / mad
    loc = (z > zmin) & (z >= np.roll(z, 1)) & (z >= np.roll(z, -1))
    idx = np.flatnonzero(loc)
    idx = idx[np.argsort(-z[idx])][:ncar]
    return idx, z[idx]

def freq_of(h, idx):
    return h['fch1'] + h['foff'] * np.asarray(idx, dtype='f8')

def pair_combos():
    out = []
    for A in range(-PAIR_ABS_SUM_MAX, PAIR_ABS_SUM_MAX + 1):
        for B in range(-PAIR_ABS_SUM_MAX, PAIR_ABS_SUM_MAX + 1):
            if A == 0 or B == 0 or abs(A) + abs(B) > PAIR_ABS_SUM_MAX: continue
            out.append((A, B))
    return out
COMBOS = pair_combos()

def matches(car, ft, dchan, list_pairs=False):
    """numero de casamentos a*f1+b*f2 = ft (e k*f = ft) com tolerancia por combinacao em canais*dchan (MHz)."""
    c1 = car[:, None]; c2 = car[None, :]; tri = np.triu(np.ones((car.size, car.size), bool), 1)
    n = 0; hits = []
    for A, B in COMBOS:
        tol = (0.5 * (abs(A) + abs(B)) + 0.5) * dchan
        ok = np.abs(A * c1 + B * c2 - ft) <= tol
        ok &= tri if A == B else ~np.eye(car.size, dtype=bool)
        n += int(ok.sum())
        if list_pairs:
            for i, j in zip(*np.nonzero(ok)): hits.append((A, float(car[i]), B, float(car[j])))
    for k in (2, 3):
        ok = np.abs(k * car - ft) <= (0.5 * k + 0.5) * dchan
        n += int(ok.sum())
        if list_pairs:
            for i in np.flatnonzero(ok): hits.append((k, float(car[i]), 0, 0.0))
    return (n, hits) if list_pairs else n

def ndiff(car, df, tol):
    d = np.abs(car[:, None] - car[None, :]); return int(np.sum(np.abs(d - df) <= tol)) // 2

def controls_around(rng, t, n=N_CONTROLS, half=5.0, excl=0.05):
    out = []
    while len(out) < n:
        c = t + rng.uniform(-half, half, n)
        out.extend(c[np.abs(c - t) > excl].tolist())
    return np.array(out[:n])

def intermod_target(car, t, dchan, rng):
    n, hits = matches(car, t, dchan, list_pairs=True)
    cn = np.array([matches(car, c, dchan) for c in controls_around(rng, t)])
    res = dict(target_MHz=t, matches=n, ctrl_mean=float(cn.mean()), frac_ctrl_ge=float(np.mean(cn >= n)),
               nearest_carrier_kHz=float(np.min(np.abs(car - t)) * 1e3) if car.size else None,
               rfi_counts=bool(n > 0 and np.mean(cn >= n) < 0.05))
    dfs = []
    for (A, f1, B, f2) in hits:
        if B == 0: continue
        DF = abs(f1 - f2)
        if DF < 1.0 and DF > 0:
            nd = ndiff(car, DF, dchan)
            cd = np.array([ndiff(car, x, dchan) for x in rng.uniform(0.5 * DF, 1.5 * DF, N_CONTROLS)])
            dfs.append(dict(A=A, f1=f1, B=B, f2=f2, DF_MHz=DF, pairs_at_DF=nd, ctrl_mean=float(cd.mean()), frac_ctrl_ge=float(np.mean(cd >= nd))))
        if len(dfs) >= 20: break
    res['pairs_deltaF_lt_1MHz'] = dfs
    res['rfi_counts_deltaF_baseline'] = bool(dfs and all(x['frac_ctrl_ge'] < 0.05 for x in dfs)) if n > 0 else False
    res['pairs_listed'] = hits[:20]
    return res

def shift_offsets_MHz(rng, n=N_SHIFTS, unit=80.1e-6, lo=2e-3, hi=80e-3):
    ms = np.arange(int(np.ceil(lo / unit)), int(hi / unit) + 1)
    ms = np.concatenate([ms, -ms]); pick = rng.choice(ms, size=n, replace=False)
    return pick * unit

def comb_test(car, N, f0, band, rng, tol=COMB_TOL_MHZ):
    preds = [f0 + k * N for k in COMB_KS if band[0] <= f0 + k * N <= band[1]]
    def fires(shift):
        ps = [p + shift for p in preds if band[0] <= p + shift <= band[1]]
        return [p for p in ps if car.size and np.min(np.abs(car - p)) <= tol]
    real = fires(0.0); sh = shift_offsets_MHz(rng)
    rate = float(np.mean([bool(fires(s)) for s in sh]))
    return dict(N_MHz=N, members_predicted=[round(p, 6) for p in preds], members_with_carrier=[round(p, 6) for p in real],
                shifted_match_rate=rate, n_shifts=int(len(sh)), veto_counts=bool(real and rate < 0.05), indeterminate=bool(real and rate >= 0.05))

def sheikh_pairs(car, N, dchan, rng):
    tol = dchan
    def cnt(n): return sum(ndiff(car, j * n, tol * j) for j in (1, 2, 3))
    obs = cnt(N); ctrl = np.array([cnt(x) for x in rng.uniform(0.5 * N, 1.5 * N, N_CONTROLS) if abs(x - N) > 0.01][:N_CONTROLS])
    return dict(N_MHz=N, pairs=obs, ctrl_mean=float(ctrl.mean()), frac_ctrl_ge=float(np.mean(ctrl >= obs)), descritivo=True)

def analyse(h, spec, label, seed=SEED, targets=None):
    idx, z = strong_carriers(spec)
    car = np.sort(freq_of(h, idx)); dchan = abs(h['foff'])
    fmin = min(h['fch1'], h['fch1'] + h['foff'] * (h['nchans'] - 1)); fmax = max(h['fch1'], h['fch1'] + h['foff'] * (h['nchans'] - 1))
    rng = np.random.default_rng(seed + 23); rng_v = np.random.default_rng(seed + 25)
    tg = targets or dict([('f_BLC1', F_BLC1)] + [(k, F_BLC1 + n * NU) for k, n in COMPANIONS.items()])
    out = dict(label=label, nchans=h['nchans'], fch1=h['fch1'], foff=h['foff'], band_MHz=[fmin, fmax], n_carriers=int(car.size), z_min=Z_MIN,
               carriers_top20=[(float(freq_of(h, i)), float(zz)) for i, zz in list(zip(idx, z))[:20]], seeds=dict(intermod=seed + 23, veto=seed + 25),
               drift_tolerances=DRIFT_TOL, targets={}, comb={}, sheikh_hypothesis=None)
    for k, t in tg.items():
        r = intermod_target(car, t, dchan, rng); r['in_band'] = bool(fmin <= t <= fmax); out['targets'][k] = r
    for N in (NU, 1.0):
        out['comb']['N=%.6f' % N] = comb_test(car, N, F_BLC1, (fmin, fmax), rng_v)
    out['sheikh_hypothesis'] = sheikh_pairs(car, NU, dchan, rng)
    return out

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('files', nargs='+'); ap.add_argument('--outdir', default='runs/blc1/intermod'); ap.add_argument('--seed', type=int, default=SEED)
    ap.add_argument('--delete-input', action='store_true')
    a = ap.parse_args(argv)
    os.makedirs(a.outdir, exist_ok=True)
    for p in a.files:
        h, spec = read_fil_single(p)
        sha = sha256_file(p)
        if a.seed != SEED: raise SystemExit('PARAR 9e (Q5): --seed tem de ser a semente mestre pre-registrada %d (recebido %d)' % (SEED, a.seed))
        print('seed usada: %d (intermod +23 = %d; veto +25 = %d)' % (a.seed, a.seed + 23, a.seed + 25))
        res = analyse(h, spec, os.path.basename(p), a.seed); res['sha256'] = sha; res['bytes'] = os.path.getsize(p)
        out = os.path.join(a.outdir, os.path.basename(p) + '.json')
        with open(out, 'w') as fo: json.dump(res, fo, indent=1)
        print(os.path.basename(p), 'sha256', sha[:16], 'carriers', res['n_carriers'], {k: (v['matches'], round(v['frac_ctrl_ge'], 3)) for k, v in res['targets'].items()},
              {k: (len(v['members_with_carrier']), round(v['shifted_match_rate'], 3)) for k, v in res['comb'].items()})
        if a.delete_input: os.remove(p)
    return 0

if __name__ == '__main__':
    sys.exit(main())

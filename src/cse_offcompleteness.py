#!/usr/bin/env python3
"""cse_offcompleteness.py - controle de sensibilidade equivalente (CSE) do Adendo 9d.1 (P1 da Kryptos), sobre dados SINTETICOS.

Regra (PREREG.md, 9d.1):
  - amplitude injetada POR INTEGRACAO = a que da S/N 10,2 no painel inteiro de 107 integracoes:
        A = 10,2 * sigma_ruido / sqrt(107)
    a MESMA amplitude A e injetada em cada fatia de 18 integracoes => S/N esperado por fatia = 10,2*sqrt(18/107) = 4,18.
  - 15 casos = ON1, ON2, ON3 de cadence A x 5 fatias (0-17, 18-35, 36-53, 54-71, 72-89); denominador fixo = 15.
  - canal-indice 48 000 da janela de 65 536 canais (indice de armazenamento do .fil).
  - deriva = media das derivas dos paineis 1-3, LIDA de data/blc1/blc1_published.tsv (o numero nao fica no codigo).
  - seed 20261209+24.
  - "recuperada" = hit do turboSETI com SNR >= 5, a <= 100 Hz da trilha injetada, com |d - d_inj| <= max(0,01; 0,01263) = 0,01263 Hz/s.
  - completude = recuperadas/15. Completude < 50% => ausencia de BLC1 nos OFF "nao informativa" e qualificador "(parcial)" (9d.8).

Leituras de implementacao escolhidas (declaradas no Adendo 9e):
  (a) ruido: gaussiano N(0,1) por pixel, gerado pelo numpy (default_rng(seed)); so sintetico. O script RECUSA qualquer .fil de entrada
      que nao tenha sido gerado por ele (nao ha opcao para ler dados reais).
  (b) perfil do sinal: retangular de 1 canal (largura = |foff|), constante no tempo (setigen box_f_profile + constant_t_profile).
  (c) sigma_ruido = estimativa de ruido do setigen (Frame.noise_std) do quadro de CADA fatia; A = 10,2*sigma/sqrt(107) e calculada por fatia.
  (d) canal 48 000 = indice de armazenamento no .fil (nao o indice crescente em frequencia do setigen). O sinal de foff do cabecalho real
      nao e conhecido antes da leitura: o teste sintetico roda as duas convencoes (--foff-sign neg|pos).
  (e) inicio da trilha injetada: canal 48 000 na PRIMEIRA integracao de cada fatia (cada fatia e um caso independente).
  (f) frequencia do hit do turboSETI = "Uncorrected_Frequency" (frequencia do canal no inicio da observacao); trilha injetada no
      inicio da fatia = f do canal 48 000. A deriva ao longo da fatia desloca <= ~9 Hz, muito abaixo de 100 Hz.
  (g) hits considerados = TODOS os hits do .dat do turboSETI (turboSETI grava um "top hit" por regiao).

Uso: python src/cse_offcompleteness.py [--outdir runs/blc1/cse] [--foff-sign neg|pos] [--keep-synthetic]
Requer setigen 2.7.0 e turbo-seti 2.3.2 (venv da casa). Nao acessa a rede.
"""
import argparse, csv, hashlib, json, logging, os, sys
import numpy as np

SEED_MASTER = 20261209
SEED_CSE = SEED_MASTER + 24
SNR_PANEL = 10.2
N_PANEL = 107
N_SLICE = 18
N_ON = 3
SLICES = [(0, 17), (18, 35), (36, 53), (54, 71), (72, 89)]
N_CASES = 15
NCH = 65536
CHAN_IDX = 48000
DF_HZ = 3.814697265625
TSAMP = 16.777216
SNR_MIN = 5.0
FREQ_TOL_HZ = 100.0
DRIFT_TOL = max(0.01, 0.01263)
COMPLETENESS_MIN = 0.50
TURBO = dict(max_drift=3.0, min_drift=1e-5, snr=5.0, n_coarse_chan=1)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from blc1_fetch import build_sigproc, parse_sigproc   # noqa: E402


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()


def read_drift(pub_tsv):
    """media das derivas DR_Hz_s dos paineis 1, 2 e 3 de data/blc1/blc1_published.tsv."""
    dr = {}
    with open(pub_tsv, encoding='utf-8') as f:
        rows = [l for l in f if not l.startswith('#')]
    for r in csv.DictReader(rows, delimiter='\t'):
        dr[int(r['panel'])] = float(r['DR_Hz_s'])
    vals = [dr[k] for k in (1, 2, 3)]
    return sum(vals) / 3.0, vals


def fil_header(fch1, foff):
    return build_sigproc(dict(telescope_id=4, machine_id=0, data_type=1, fch1=fch1, foff=foff, nchans=NCH, nbits=32,
                              tstart=58602.54346065, tsamp=TSAMP, nifs=1, source_name='CSE_SYNTH', src_raj=0.0, src_dej=0.0))


def make_case(path, rng, drift, foff_sign):
    """gera uma fatia sintetica de 18 integracoes com o sinal injetado (amplitude do painel de 107). Devolve metadados."""
    import setigen as stg
    from astropy import units as u
    df_mhz = DF_HZ * 1e-6
    foff = -df_mhz if foff_sign == 'neg' else df_mhz
    # fch1 = frequencia do canal 0 de armazenamento; janela centrada perto de 982,0026 MHz com o canal 48 000 dentro
    fch1 = 982.0026 - foff * CHAN_IDX
    noise = rng.normal(0.0, 1.0, (N_SLICE, NCH)).astype('f4')
    with open(path, 'wb') as f:
        f.write(fil_header(fch1, foff)); noise.tofile(f)
    fr = stg.Frame(waterfall=path)
    sigma = float(fr.noise_std)
    amp = SNR_PANEL * sigma / np.sqrt(N_PANEL)                  # amplitude por integracao do painel de 107
    f_inj = (fch1 + foff * CHAN_IDX) * u.MHz                     # canal-indice 48 000 de armazenamento
    fr.add_signal(stg.constant_path(f_start=f_inj, drift_rate=drift * u.Hz / u.s),
                  stg.constant_t_profile(level=amp),
                  stg.box_f_profile(width=DF_HZ * u.Hz),
                  stg.constant_bp_profile(level=1))
    d = np.asarray(fr.data).reshape(N_SLICE, NCH)
    if not fr.ascending:                                        # setigen guarda em ordem crescente de frequencia
        d = d[:, ::-1]
    with open(path, 'wb') as f:
        f.write(fil_header(fch1, foff)); d.astype('<f4').tofile(f)
    injected = d - noise
    rows_hit = [np.where(injected[i] > 0.05 * amp)[0] for i in (0, N_SLICE - 1)]
    return dict(fch1_MHz=fch1, foff_MHz=foff, sigma_setigen=sigma, amplitude_per_integration=float(amp),
                expected_slice_snr=SNR_PANEL * np.sqrt(N_SLICE / N_PANEL), f_inj_start_MHz=float(f_inj.value),
                injected_channels_first_row=[int(x) for x in rows_hit[0]], injected_channels_last_row=[int(x) for x in rows_hit[1]])


def run_turbo(path, outdir):
    from turbo_seti.find_doppler.find_doppler import FindDoppler
    FindDoppler(path, out_dir=outdir, log_level_int=logging.ERROR, **TURBO).search()
    return os.path.join(outdir, os.path.splitext(os.path.basename(path))[0] + '.dat')


def read_hits(dat):
    hits = []
    with open(dat, encoding='utf-8', errors='replace') as f:
        for l in f:
            if l.startswith('#') or not l.strip(): continue
            t = l.split('\t')
            if len(t) < 6: continue
            try:
                hits.append(dict(drift=float(t[1]), snr=float(t[2]), freq_MHz=float(t[3]), index=int(t[5])))
            except ValueError:
                continue
    return hits


def evaluate(hits, f_inj_MHz, drift_inj):
    best = None
    for h in hits:
        df_hz = abs(h['freq_MHz'] - f_inj_MHz) * 1e6
        dd = abs(h['drift'] - drift_inj)
        ok = h['snr'] >= SNR_MIN and df_hz <= FREQ_TOL_HZ and dd <= DRIFT_TOL
        if df_hz <= FREQ_TOL_HZ and (best is None or h['snr'] > best['snr']):
            best = dict(h, df_hz=df_hz, dd=dd)
    recovered = any(h['snr'] >= SNR_MIN and abs(h['freq_MHz'] - f_inj_MHz) * 1e6 <= FREQ_TOL_HZ and abs(h['drift'] - drift_inj) <= DRIFT_TOL for h in hits)
    return recovered, best


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--outdir', default=os.path.join(ROOT, 'runs', 'blc1', 'cse'))
    ap.add_argument('--foff-sign', choices=('neg', 'pos'), default='neg')
    ap.add_argument('--published', default=os.path.join(ROOT, 'data', 'blc1', 'blc1_published.tsv'))
    ap.add_argument('--keep-synthetic', action='store_true', help='nao apagar os .fil sinteticos')
    ap.add_argument('--cases', type=int, default=N_CASES, help='somente teste: limita casos; resultado marcado TESTE')
    a = ap.parse_args(argv)
    if not (1 <= a.cases <= N_CASES): raise SystemExit('PARAR: --cases fora de 1..15')
    os.makedirs(a.outdir, exist_ok=True)
    drift, vals = read_drift(a.published)
    rng = np.random.default_rng(SEED_CSE); np.random.seed(SEED_CSE)
    plan = [(on + 1, k + 1, s) for on in range(N_ON) for k, s in enumerate(SLICES)]
    results = []
    for n, (on, k, (i0, i1)) in enumerate(plan[:a.cases]):
        p = os.path.join(a.outdir, 'cse_ON%d_slice%d.fil' % (on, k))
        meta = make_case(p, rng, drift, a.foff_sign)
        dat = run_turbo(p, a.outdir)
        hits = read_hits(dat)
        rec, best = evaluate(hits, meta['f_inj_start_MHz'], drift)
        r = dict(case=n + 1, on=on, slice=k, integrations='%d-%d' % (i0, i1), recovered=rec, n_hits=len(hits),
                 best_hit_within_100Hz=best, **meta)
        results.append(r)
        print('caso %2d ON%d fatia %d (%s): %s  melhor hit <=100 Hz: %s' % (n + 1, on, k, r['integrations'], 'RECUPERADA' if rec else 'nao recuperada',
              ('SNR %.2f dF %.1f Hz dd %.4f Hz/s' % (best['snr'], best['df_hz'], best['dd'])) if best else 'nenhum'))
        if not a.keep_synthetic:
            for ext in ('.fil', '.h5'):
                q = os.path.splitext(p)[0] + ext
                if os.path.exists(q): os.remove(q)
    nrec = sum(r['recovered'] for r in results)
    comp = nrec / N_CASES
    teste = a.cases != N_CASES
    if teste:
        verdict = 'TESTE (menos de 15 casos): sem conclusao'
    elif comp < COMPLETENESS_MIN:
        verdict = 'completude < 50%: ausencia de BLC1 nos OFF = "nao informativa"; qualificador "(parcial)" anexado ao veredito (9b.2, 9d.8)'
    else:
        verdict = 'completude >= 50%: o CSE nao torna a ausencia nos OFF nao informativa'
    out = dict(script='src/cse_offcompleteness.py', script_sha256=sha256_file(os.path.abspath(__file__)), synthetic_only=True,
               seed=SEED_CSE, foff_sign=a.foff_sign, drift_injected_Hz_s=drift, drift_panels_1_3=vals,
               snr_panel_107=SNR_PANEL, expected_slice_snr=SNR_PANEL * np.sqrt(N_SLICE / N_PANEL),
               criteria=dict(snr_min=SNR_MIN, freq_tol_Hz=FREQ_TOL_HZ, drift_tol_Hz_s=DRIFT_TOL), turbo_params=TURBO,
               recovered=nrec, denominator=N_CASES, completeness=comp, verdict=verdict, cases=results)
    jp = os.path.join(a.outdir, 'cse_results_%s.json' % a.foff_sign)
    with open(jp, 'w', encoding='utf-8') as f: json.dump(out, f, indent=1, ensure_ascii=False, default=float)
    print('CSE sintetico (foff %s): recuperadas %d/%d = %.3f -> %s' % (a.foff_sign, nrec, N_CASES, comp, verdict))
    print('resultado:', os.path.relpath(jp, ROOT))
    return 0


if __name__ == '__main__':
    sys.exit(main())

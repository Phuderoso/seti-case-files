#!/usr/bin/env python3
"""Testes de src/cse_realdata_adapter.py SOMENTE com dados sinteticos: fatias no formato da fase 2 (int_NNNN.bin de 262 144 B + log
raw_buffers_blc1_<stem>.sha256) geradas aqui com setigen (ruido gaussiano, seed 20261209), num repositorio temporario. Nenhum dado de BLC1,
nenhuma rede. Os cabecalhos sao os do relatorio REAL da fase 1 (run 48485660934), que so tem metadados de cabecalho."""
import contextlib, hashlib, io, json, os, shutil, socket, sys, tempfile, unittest
from unittest import mock
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, os.path.join(ROOT, 'src'))
import cse_realdata_adapter as A
import cse_offcompleteness as C
import blc1_fetch as B
import make_null_offsets as M
import make_snr_range as S

SEED = 20261209
P1 = A.PHASE1_DEFAULT; MR = A.MD5REC_DEFAULT
NULLS = os.path.join('data', 'blc1', 'test_null_offsets_6C1b.tsv')
COPY = ['PREREG.md', 'prereg_addenda/ADENDO_9f_BLC1.md', 'src/cse_offcompleteness.py', 'src/blc1_fetch.py', 'data/blc1/blc1_fetch_plan.tsv', 'data/blc1/header_reference.tsv',
        'data/blc1/blc1_published.tsv', P1, MR]


def sha(p):
    with open(p, 'rb') as f: return hashlib.sha256(f.read()).hexdigest()


def rd(p, mode='r'):
    with open(p, mode, **({} if 'b' in mode else dict(encoding='utf-8'))) as f: return f.read()


def wr(p, data):
    with open(p, 'wb' if isinstance(data, bytes) else 'w', **({} if isinstance(data, bytes) else dict(encoding='utf-8'))) as f: f.write(data)


F_INJ = 982.0607070922852          # canal 48 000 da W1 nos 3 ON (fch1/foff/lo do relatorio real da fase 1; o mesmo da auditoria)
F_BLC1_P2 = 982.00247              # inicio publicado do painel 2 de BLC1 (so metadado, blc1_published.tsv)
RANGE_LINE = 'FAIXA_SNR_EFETIVO_CSE: min=0.1 max=100'   # so nos NOTES TEMPORARIOS dos testes (dado sintetico); a real e "indeterminado"


def write_nulls(path, n=400, seed_line=True, bad=None, force=None):
    rng = np.random.default_rng(SEED + 31)
    ms = np.arange(25, 999); ms = np.concatenate([ms, -ms]); pick = rng.choice(ms, size=n, replace=False)
    if force is not None and force not in pick: pick[0] = force
    offs = ['%r' % (int(m) * 80.1) for m in pick]
    if bad: offs[0] = bad
    with open(path, 'w', encoding='utf-8') as f:
        f.write('# offsets de teste (sinteticos)\n')
        if seed_line: f.write('# seed=20261240\n')
        f.write('offset_Hz\n' + '\n'.join(offs) + '\n')


def register(root, extra=()):
    pre = sha(os.path.join(root, 'PREREG.md'))
    add = sha(os.path.join(root, 'prereg_addenda/ADENDO_9f_BLC1.md')); fetch = sha(os.path.join(root, 'src/blc1_fetch.py'))
    # commit 14: o portao AUDITADO do adaptador (importado do blc1_fetch) e o estrito; commit 15 (W-17/K14-1): a linha cita o conjunto auditado INTEIRO, inclusive o sha
    # DESTE adaptador, do plano e da header_reference, no formato exato B.AUDITADO_FORMAT (sem '- ', sem 'Elyra ', com segundos)
    plan = sha(os.path.join(root, 'data/blc1/blc1_fetch_plan.tsv')); ref = sha(os.path.join(root, 'data/blc1/header_reference.tsv'))
    lines = ['AUDITADO: %s, 2026-12-10T09:3%d:00Z, PREREG.md sha256 %s, ADENDO_9f_BLC1.md sha256 %s, src/blc1_fetch.py sha256 %s, src/cse_realdata_adapter.py sha256 %s, '
             'data/blc1/blc1_fetch_plan.tsv sha256 %s, data/blc1/header_reference.tsv sha256 %s' % (who, i, pre, add, fetch, sha(A.__file__), plan, ref)
             for i, who in enumerate(('Kryptos', 'Voynich'))]
    for rel in COPY[2:] + [NULLS] + list(extra):
        lines.append('%s %s' % (rel, sha(os.path.join(root, rel))))
    lines.append('ADAPTADOR_ATUAL: sha256=%s' % sha(A.__file__))                  # S-1 (commit 11): so o sha ATUAL passa o portao
    lines.append('BLC1_FETCH_ATUAL: sha256=%s' % sha(os.path.join(root, 'src/blc1_fetch.py')))   # commit 13: o portao do adaptador tambem exige o blc1_fetch.py ATUAL e nao revogado
    lines.append('PLANO_ATUAL: sha256=%s' % sha(os.path.join(root, 'data/blc1/blc1_fetch_plan.tsv')))       # commit 14 (W-4): plano e referencia ATUAIS, nao "sha em qualquer lugar"
    lines.append('HEADER_REF_ATUAL: sha256=%s' % sha(os.path.join(root, 'data/blc1/header_reference.tsv')))
    lines.append(RANGE_LINE)
    wr(os.path.join(root, 'NOTES.md'), '\n'.join(lines) + '\n')


@contextlib.contextmanager
def registered_turbo():
    """o venv local pode ter outra versao do patch de log; o teste ponta a ponta aceita o find_doppler.py instalado.
    A recusa de sha nao registrado e testada a parte (test_turbo_patch_sha_refused)."""
    import turbo_seti.find_doppler.find_doppler as fd
    saved = A.FIND_DOPPLER_SHA256
    A.FIND_DOPPLER_SHA256 = set(saved) | {sha(fd.__file__)}
    try: yield
    finally: A.FIND_DOPPLER_SHA256 = saved


class TAdapter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import setigen as stg
        from astropy import units as u
        cls.tmp = tempfile.mkdtemp(prefix='cse_real_test_')
        cls.root = os.path.join(cls.tmp, 'repo'); cls.raw = os.path.join(cls.tmp, 'raw'); cls.logs = os.path.join(cls.tmp, 'logs')
        for rel in COPY:
            os.makedirs(os.path.dirname(os.path.join(cls.root, rel)), exist_ok=True); shutil.copyfile(os.path.join(ROOT, rel), os.path.join(cls.root, rel))
        write_nulls(os.path.join(cls.root, NULLS))
        register(cls.root)
        plan = B.read_tsv(os.path.join(cls.root, 'data', 'blc1', 'blc1_fetch_plan.tsv'))
        p1 = {r['stem']: r for r in B.read_tsv(os.path.join(cls.root, P1))}
        ons, _ = A.plan_cases(plan)
        cls.stems = [B.stem_of(r) for r in ons]
        for n, stem in enumerate(cls.stems):
            ch_c, lo, first, stride, length = [int(x) for x in dict(x.split(':', 1) for x in p1[stem]['windows(ch_c,lo,first_offset,stride,length)'].split())['W1'].split(',')]
            fr = stg.Frame(fchans=A.NWIN, tchans=90, df=C.DF_HZ * u.Hz, dt=C.TSAMP * u.s, fch1=float(p1[stem]['fch1']) * u.MHz, seed=SEED + n)
            fr.add_noise(x_mean=10.0, x_std=1.0, noise_type='gaussian')
            data = np.asarray(fr.data, dtype='<f4')
            os.makedirs(os.path.join(cls.raw, stem, 'W1'), exist_ok=True)
            os.makedirs(cls.logs, exist_ok=True)
            with open(os.path.join(cls.logs, 'raw_buffers_blc1_%s.sha256' % stem), 'w', encoding='utf-8') as lf:
                for i in range(90):
                    b = data[i].tobytes(); rel = '%s/W1/int_%04d.bin' % (stem, i)
                    wr(os.path.join(cls.raw, rel), b)
                    lf.write('%s  %s  offset=%d length=%d\n' % (hashlib.sha256(b).hexdigest(), rel, first + i * stride, length))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def args(self, out, *extra):
        return ['--root', self.root, '--rawdir', self.raw, '--logdir', self.logs, '--null-offsets', NULLS, '--outdir', out] + list(extra)

    def quiet(self, argv, want_stdout=False):
        e = io.StringIO(); o = io.StringIO()
        with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e):
            rc = A.main(argv)
        return (rc, e.getvalue(), o.getvalue()) if want_stdout else (rc, e.getvalue())

    def _raw_with(self, tag, value, stem_idx=0, i=5, ch=1000, whole=False):
        """copia das fatias com um valor (NaN/Inf) plantado e o log da fase 2 coerente (sha recalculado): so a N-4 pode parar.
        whole=True: a integracao inteira vira `value` (R-5: integracao zerada/constante); ndarray: substitui a integracao."""
        raw = os.path.join(self.tmp, 'raw_' + tag); logs = os.path.join(self.tmp, 'logs_' + tag)
        shutil.copytree(self.raw, raw); shutil.copytree(self.logs, logs)
        stem = self.stems[stem_idx]; rel = '%s/W1/int_%04d.bin' % (stem, i)
        a = np.fromfile(os.path.join(raw, rel), dtype='<f4')
        if whole: a[:] = value
        else: a[ch] = value
        b = a.astype('<f4').tobytes(); wr(os.path.join(raw, rel), b)
        lp = os.path.join(logs, 'raw_buffers_blc1_%s.sha256' % stem)
        wr(lp, ''.join(('%s  %s%s' % (hashlib.sha256(b).hexdigest(), rel, l.split(rel, 1)[1])) if (' %s ' % rel) in l else l
                       for l in rd(lp).splitlines(True)))
        return raw, logs

    # --- constantes e reuso do CSE sintetico
    def test_reuses_cse_constants_unchanged(self):
        self.assertEqual(sha(os.path.join(ROOT, 'src', 'cse_offcompleteness.py')), 'aba788dae55225be8bbc8464390daceb8c5fa918df7cc4be8ce978c3d8b654c2')
        self.assertEqual((C.SEED_CSE, C.N_CASES, C.CHAN_IDX, A.NWIN, A.NULL_SEED), (20261209 + 24, 15, 48000, 65536, 20261209 + 31))
        _, cases = A.plan_cases(B.read_tsv(os.path.join(ROOT, 'data', 'blc1', 'blc1_fetch_plan.tsv')))
        self.assertEqual([(c[2], c[3]) for c in cases], [tuple(s) for s in C.SLICES] * 3)

    # --- validacao de cabecalho / fatias
    def test_header_validation_accepts_registered(self):
        info, cases = A.validate_inputs(self.root, self.raw, self.logs, os.path.join(self.root, P1), os.path.join(self.root, MR))
        self.assertEqual(len(cases), 15); self.assertEqual([info[k]['stem'] for k in (1, 2, 3)], self.stems)
        self.assertGreater(info[1]['foff'], 0)                                           # sinal de foff lido do cabecalho (fase 1)
        self.assertEqual(len(info[1]['ints']), 90)

    def _p1_variant(self, edit):
        txt = edit(rd(os.path.join(self.root, P1)).split('\n'))
        p = os.path.join(self.tmp, 'p1_variant.tsv'); wr(p, '\n'.join(txt)); return p

    def _reject(self, p1=None, raw=None, logs=None):
        with self.assertRaises(B.Parar):
            A.validate_inputs(self.root, raw or self.raw, logs or self.logs, p1 or os.path.join(self.root, P1), os.path.join(self.root, MR))

    def test_header_validation_rejects(self):
        s = self.stems[1]
        self._reject(self._p1_variant(lambda t: [l.replace('\t33554432\t', '\t33554431\t') if s in l else l for l in t]))     # nchans
        self._reject(self._p1_variant(lambda t: [l.replace('\t960.0\t', '\t960.5\t') if s in l else l for l in t]))           # fch1 na sessao/centro
        self._reject(self._p1_variant(lambda t: [l.replace('\t16.777216\t', '\t16.9\t') if s in l else l for l in t]))        # tsamp
        self._reject(self._p1_variant(lambda t: [l.replace('\t14361297202\t', '\t14361297201\t') if s in l else l for l in t]))  # tamanho
        self._reject(self._p1_variant(lambda t: [t[0].replace('parada: nao', 'parada: PARAR')] + t[1:]))                      # fase 1 PARAR

    def test_slice_integrity_rejects(self):
        bad = os.path.join(self.tmp, 'raw_bad'); shutil.copytree(self.raw, bad)
        p = os.path.join(bad, self.stems[0], 'W1', 'int_0005.bin'); b = bytearray(rd(p, 'rb')); b[0] ^= 1; wr(p, bytes(b))
        self._reject(raw=bad)                                                             # sha diverge do log
        os.remove(p); self._reject(raw=bad)                                               # fatia ausente
        shutil.rmtree(bad)
        lg = os.path.join(self.tmp, 'logs_bad'); shutil.copytree(self.logs, lg)
        f = os.path.join(lg, 'raw_buffers_blc1_%s.sha256' % self.stems[2])
        wr(f, ''.join(l for l in rd(os.path.join(self.logs, os.path.basename(f))).splitlines(True) if 'int_0089' not in l))
        self._reject(logs=lg); shutil.rmtree(lg)                                          # integracao 89 fora do log

    # --- recusas
    def test_refuses_without_required_args(self):
        for argv in ([], ['--rawdir', 'x', '--logdir', 'y'], ['--rawdir', 'x', '--null-offsets', 'z'], ['--logdir', 'y', '--null-offsets', 'z']):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as cm:
                A.main(argv)
            self.assertEqual(cm.exception.code, 2)

    def test_refuses_unregistered_or_unaudited(self):
        out = os.path.join(self.tmp, 'out_unreg')
        notes = os.path.join(self.root, 'NOTES.md'); keep = rd(notes)
        try:
            wr(notes, '\n'.join(l for l in keep.splitlines() if 'Voynich' not in l))
            rc, err = self.quiet(self.args(out, '--dry-run')); self.assertEqual(rc, 3); self.assertIn('AUDITADO', err)
            wr(notes, '\n'.join(l for l in keep.splitlines() if not l.startswith(NULLS)))
            rc, err = self.quiet(self.args(out, '--dry-run')); self.assertEqual(rc, 3); self.assertIn('nao registrado', err)
            wr(notes, '\n'.join(l for l in keep.splitlines() if not l.startswith(A.CURRENT_KEY)))
            rc, err = self.quiet(self.args(out, '--dry-run')); self.assertEqual(rc, 3); self.assertIn('cse_realdata_adapter', err)
        finally:
            wr(notes, keep)
        self.assertFalse(os.path.exists(out))

    def test_turbo_patch_sha_refused(self):
        saved = A.FIND_DOPPLER_SHA256; A.FIND_DOPPLER_SHA256 = {'0' * 64}
        try:
            with self.assertRaises(B.Parar): A.check_versions()
        finally: A.FIND_DOPPLER_SHA256 = saved

    def test_null_offsets_validation(self):
        p = os.path.join(self.tmp, 'nulls.tsv')
        write_nulls(p); self.assertEqual(len(A.load_null_offsets(p)), 400)
        for kw in (dict(n=399), dict(seed_line=False), dict(bad='2050.0'), dict(bad='%r' % (1000 * 80.1))):
            write_nulls(p, **kw)
            with self.assertRaises(B.Parar): A.load_null_offsets(p)

    # --- completude, classificacao, falsos alarmes
    def test_recovery_fraction_and_threshold(self):
        self.assertEqual(A.classify(7)[1], 'nao_informativa'); self.assertAlmostEqual(A.classify(7)[0], 7 / 15)
        self.assertEqual(A.classify(8)[1], 'informativa'); self.assertAlmostEqual(A.classify(8)[0], 8 / 15)
        self.assertEqual(A.classify(0)[1], 'nao_informativa'); self.assertEqual(A.classify(15)[1], 'informativa')
        for n in range(16):
            v = A.classify(n)[2].lower(); self.assertNotIn('detec', v); self.assertNotIn('sinal de interesse', v)

    def test_false_alarm_count(self):
        f0, d = 982.06, 0.0307
        hits = [dict(drift=d, snr=6.0, freq_MHz=f0 + 8010e-6, index=0), dict(drift=d, snr=4.0, freq_MHz=f0 + 16020e-6, index=0)]
        r = A.false_alarms(hits, f0, d, [8010.0, 16020.0, -2002.5, 79939.8], (f0 - 0.2, f0 + 0.07), [])
        self.assertEqual(r, dict(null_evaluable=3, null_matches=1, null_out_of_window_indeterminado=1, null_masked_indeterminado=0))

    # --- commit 9, N-1: trilha de BLC1 e da injecao mascaradas nos nulos
    def test_n1_blc1_track_and_mask(self):
        ons, _ = A.plan_cases(B.read_tsv(os.path.join(ROOT, 'data', 'blc1', 'blc1_fetch_plan.tsv')))
        lo, hi = A.blc1_track_MHz(os.path.join(ROOT, 'data', 'blc1', 'blc1_published.tsv'), ons)
        # numeros fixos, feitos a mao dos paineis 1-3: 982.00241 - 0.0312*900 Hz; 982.00257 + 0.0305*107*16.777216 Hz
        self.assertAlmostEqual(lo, 982.00241 - 28.08e-6, places=9); self.assertAlmostEqual(hi, 982.00257 + 54.7488e-6, places=8)
        d = 0.0306666667
        masks = A.mask_intervals(F_INJ, d, (lo, hi))
        flagged = sorted(int(round(o / 80.1)) for o, _ in A.masked_nulls([m * 80.1 for m in range(-998, 999) if abs(m) >= 25], F_INJ, masks))
        self.assertEqual(flagged, [-729, -728, -727, -726, -725, -724])                 # o candidato fica em m ~ -727 (auditoria N-1)
        self.assertEqual(A._masked_by(F_INJ + 50e-6, masks), ['injecao'])                # a propria trilha injetada (+-100 Hz)
        self.assertEqual(A._masked_by(F_INJ + 120e-6, masks), [])

    def test_n1_blc1_only_hit_gives_zero_false_alarms(self):
        """controle da auditoria (plant_c): BLC1 plantado como UNICO hit, offsets com m = -727; antes do commit 9 dava 2 falsos alarmes."""
        p = os.path.join(self.tmp, 'nulls_727.tsv'); write_nulls(p, force=-727)
        offs = A.load_null_offsets(p); self.assertIn(-727 * 80.1, offs)
        ons, _ = A.plan_cases(B.read_tsv(os.path.join(ROOT, 'data', 'blc1', 'blc1_fetch_plan.tsv')))
        track = A.blc1_track_MHz(os.path.join(ROOT, 'data', 'blc1', 'blc1_published.tsv'), ons)
        d, _ = C.read_drift(os.path.join(ROOT, 'data', 'blc1', 'blc1_published.tsv'))
        hits = [dict(drift=0.0303, snr=7.0, freq_MHz=F_BLC1_P2, index=0)]
        r = A.false_alarms(hits, F_INJ, d, offs, (F_INJ - 0.183, F_INJ + 0.06689), A.mask_intervals(F_INJ, d, track))
        self.assertEqual(r['null_matches'], 0)
        self.assertGreaterEqual(r['null_masked_indeterminado'], 1)
        self.assertEqual(r['null_evaluable'] + r['null_masked_indeterminado'] + r['null_out_of_window_indeterminado'], 400)

    def test_n1_validation_flags_masked_offset(self):
        p = os.path.join(self.root, 'data', 'blc1', 'nulls_727.tsv'); write_nulls(p, force=-727)
        notes = os.path.join(self.root, 'NOTES.md'); keep = rd(notes)
        try:
            wr(notes, keep + 'data/blc1/nulls_727.tsv %s\n' % sha(p))
            argv = ['--root', self.root, '--rawdir', self.raw, '--logdir', self.logs, '--null-offsets', 'data/blc1/nulls_727.tsv',
                    '--outdir', os.path.join(self.tmp, 'out_flag'), '--dry-run']
            with registered_turbo(): rc, err, out = self.quiet(argv, want_stdout=True)
        finally:
            wr(notes, keep); os.remove(p)
        self.assertEqual(rc, 0, err)
        self.assertIn('AVISO (N-1)', out); self.assertIn('m=-727, blc1_publicado', out)

    # --- commit 9, N-2: faixa do S/N efetivo registrada antes da rodada real; sigma robusto
    def test_n2_real_run_refused_without_range(self):
        notes = os.path.join(self.root, 'NOTES.md'); keep = rd(notes)
        out = os.path.join(self.tmp, 'out_norange')
        try:
            wr(notes, keep.replace(RANGE_LINE + '\n', ''))
            with registered_turbo(): rc, err = self.quiet(self.args(out))
            self.assertEqual(rc, 3); self.assertIn('FAIXA_SNR_EFETIVO_CSE', err); self.assertIn('indeterminado', err)
            self.assertFalse(os.path.exists(out))
            with registered_turbo(): rc, err, so = self.quiet(self.args(out, '--dry-run'), want_stdout=True)
            self.assertEqual(rc, 0, err); self.assertIn('seria RECUSADA', so)
            for bad in ('FAIXA_SNR_EFETIVO_CSE: min=5 max=4', 'FAIXA_SNR_EFETIVO_CSE: entre 4 e 5'):
                wr(notes, keep + bad + '\n')
                with self.assertRaises(B.Parar): A.snr_range(self.root)
            wr(notes, keep + RANGE_LINE + '\n')                                           # duas linhas = ambiguo
            with self.assertRaises(B.Parar): A.snr_range(self.root)
            wr(notes, keep.replace(RANGE_LINE + '\n', '') + '- texto citando `FAIXA_SNR_EFETIVO_CSE: min=1 max=2` no meio da linha\n')
            self.assertIsNone(A.snr_range(self.root))                                     # so vale no inicio da linha
        finally:
            wr(notes, keep)
        self.assertEqual(A.snr_range(self.root), (0.1, 100.0))

    def test_n2_robust_sigma_fixed_numbers(self):
        rng = np.random.default_rng(SEED + 900)
        x = np.arange(A.NWIN) / A.NWIN
        d = rng.normal(10.0, 1.0, (C.N_SLICE, A.NWIN))
        self.assertAlmostEqual(A.robust_sigma(d), 1.0, delta=0.02)                       # ruido branco de desvio 1
        shape = 0.5 * np.sin(2 * np.pi * 1.5 * x) + 0.3 * (x - 0.5) * 2                   # forma de banda da auditoria (plant_b)
        self.assertAlmostEqual(A.robust_sigma(d + shape[None, :]), 1.0, delta=0.02)       # a forma nao entra no sigma robusto
        self.assertAlmostEqual(A.robust_sigma(3.0 * d), 3.0, delta=0.06)

    # --- commit 9, N-4: NaN/Inf => PARAR, nunca "nao recuperada"
    def test_n4_nan_inf_stop(self):
        for tag, v in (('nan', np.nan), ('inf', np.inf)):
            raw, logs = self._raw_with(tag, v)
            with self.assertRaises(B.Parar) as cm:
                A.validate_inputs(self.root, raw, logs, os.path.join(self.root, P1), os.path.join(self.root, MR))
            self.assertIn('NaN/Inf', str(cm.exception))
            out = os.path.join(self.tmp, 'out_' + tag)
            argv = ['--root', self.root, '--rawdir', raw, '--logdir', logs, '--null-offsets', NULLS, '--outdir', out]
            with registered_turbo(): rc, err = self.quiet(argv)
            self.assertEqual(rc, 3); self.assertIn('N-4', err); self.assertFalse(os.path.exists(os.path.join(out, A.OUT_JSON)))
            shutil.rmtree(raw); shutil.rmtree(logs)
        # inject_case direto (sem passar pela validacao): a fatia com NaN tambem PARA
        raw, logs = self._raw_with('nan2', np.nan)
        info, _ = A.validate_inputs(self.root, self.raw, self.logs, os.path.join(self.root, P1), os.path.join(self.root, MR))
        on = dict(info[1]); on['ints'] = {i: os.path.join(raw, os.path.relpath(p, self.raw)) for i, p in info[1]['ints'].items()}
        with self.assertRaises(B.Parar):
            A.inject_case(os.path.join(self.tmp, 'nan_case.fil'), on, 0, 17, 0.0306666667)
        shutil.rmtree(raw); shutil.rmtree(logs)

    # --- commit 9, N-6: controle positivo (injecao forte tem de ser recuperada)
    def test_positive_control_strong_injection_recovered(self):
        info, cases = A.validate_inputs(self.root, self.raw, self.logs, os.path.join(self.root, P1), os.path.join(self.root, MR))
        d, _ = C.read_drift(os.path.join(self.root, 'data', 'blc1', 'blc1_published.tsv'))
        work = tempfile.mkdtemp(prefix='poscontrol_', dir=self.tmp); old = C.SNR_PANEL
        try:
            C.SNR_PANEL = 40.0                                                            # o "x40" da auditoria: S/N efetivo ~20
            for on, k, i0, i1 in cases[:3]:
                p = os.path.join(work, 'pc_%d_%d.fil' % (on, k))
                meta = A.inject_case(p, info[on], i0, i1, d)
                self.assertAlmostEqual(meta['snr_eff_turbo_stats'], 20.47, delta=1.5)    # numero da auditoria (plant_b, plano x40)
                ok, best = C.evaluate(C.read_hits(C.run_turbo(p, work)), meta['f_inj_start_MHz'], d)
                self.assertTrue(ok, 'controle positivo nao recuperado: %r' % (best,))
        finally:
            C.SNR_PANEL = old; shutil.rmtree(work, ignore_errors=True)

    # --- commit 9, N-5: gerador deterministico dos 400 offsets (o arquivo real NAO e gerado aqui)
    def test_make_null_offsets_deterministic(self):
        ms = M.draw(); M.check(ms)
        self.assertEqual(ms, M.draw()); self.assertEqual(M.SEED, 20261209 + 31)
        self.assertEqual((min(abs(m) for m in ms) >= 25, max(abs(m) for m in ms) <= 998, len(set(ms))), (True, True, 400))
        self.assertEqual(M.render(ms), M.render(M.draw()))                              # sem sha fixado aqui: o arquivo real so e registrado no NOTES antes da rodada
        p = os.path.join(self.tmp, 'gen_nulls.tsv')
        with contextlib.redirect_stdout(io.StringIO()): self.assertEqual(M.main(['--out', p]), 0)
        self.assertEqual(sorted(A.load_null_offsets(p)), sorted(m * 80.1 for m in ms))
        with contextlib.redirect_stderr(io.StringIO()): self.assertEqual(M.main(['--out', p]), 3)    # nao sobrescreve

    # --- commit 10, R-5: integracao zerada ou de variancia nula => PARAR (exit 3)
    def test_r5_zero_variance_integration_stops(self):
        rng = np.random.default_rng(SEED + 905)
        ok = rng.normal(10.0, 1.0, (C.N_SLICE, A.NWIN))
        A.check_integrations(ok, 'ok')                                                       # ruido normal passa
        for tag, fix in (('zero', lambda d: d.__setitem__(3, 0.0)), ('const', lambda d: d.__setitem__(7, 10.0)),
                         ('quase_zero', lambda d: d.__setitem__(2, 10.0 + 1e-9 * rng.normal(size=A.NWIN)))):
            d = ok.copy(); fix(d)
            with self.assertRaises(B.Parar, msg=tag) as cm: A.check_integrations(d, tag)
            self.assertIn('R-5', str(cm.exception))
        with self.assertRaises(B.Parar): A.check_integrations(np.zeros(A.NWIN), 'int_zero')   # 1-D: arquivo de integracao inteiro igual
        for tag, v in (('zero', 0.0), ('const', 10.0)):
            raw, logs = self._raw_with('r5' + tag, v, whole=True)
            with self.assertRaises(B.Parar) as cm:
                A.validate_inputs(self.root, raw, logs, os.path.join(self.root, P1), os.path.join(self.root, MR))
            self.assertIn('R-5', str(cm.exception))
            out = os.path.join(self.tmp, 'out_r5' + tag)
            argv = ['--root', self.root, '--rawdir', raw, '--logdir', logs, '--null-offsets', NULLS, '--outdir', out]
            with registered_turbo(): rc, err = self.quiet(argv)
            self.assertEqual(rc, 3); self.assertIn('R-5', err); self.assertFalse(os.path.exists(os.path.join(out, A.OUT_JSON)))
            shutil.rmtree(raw); shutil.rmtree(logs)
        # inject_case direto (sem passar pela validacao): a fatia com integracao zerada tambem PARA, e nada e escrito/injetado
        raw, logs = self._raw_with('r5inj', 0.0, whole=True, i=4)
        info, _ = A.validate_inputs(self.root, self.raw, self.logs, os.path.join(self.root, P1), os.path.join(self.root, MR))
        on = dict(info[1]); on['ints'] = {i: os.path.join(raw, os.path.relpath(p, self.raw)) for i, p in info[1]['ints'].items()}
        with self.assertRaises(B.Parar) as cm: A.inject_case(os.path.join(self.tmp, 'r5_case.fil'), on, 0, 17, 0.0306666667)
        self.assertIn('R-5', str(cm.exception)); self.assertFalse(os.path.exists(os.path.join(self.tmp, 'r5_case.fil')))
        shutil.rmtree(raw); shutil.rmtree(logs)

    # --- commit 10, R-3: faixa de S/N efetivo (so sintetico), caso fora = sinalizado, mais de 3 de 15 => "(parcial)"
    def test_r3_range_table_and_notes_line(self):
        t = os.path.join(ROOT, 'data', 'cse_snr_range', 'cse_snr_range_table.tsv')
        rows = S.parse_table(t); v = [r['snr_eff_turbo_stats'] for r in rows]
        self.assertEqual((len(rows), [r['i'] for r in rows]), (S.N, list(range(S.N)))); self.assertEqual(S.SEED, 20261240 + 1)
        lo, hi = S.registered_range(v); _, _, med = S.compute_range(v)
        self.assertTrue(5.15 < lo < med < hi < 5.30, (lo, med, hi))                          # centrada na escala do turboSETI (~5,22), nao 4,18
        self.assertIn('# FAIXA REGISTRADA (4 casas): min=%.4f max=%.4f' % (lo, hi), rd(t))
        self.assertIn('seed=%d (base 20261240 + offset 1)' % S.SEED, rd(t))
        notes = rd(os.path.join(ROOT, 'NOTES.md'))
        self.assertEqual([l for l in notes.splitlines() if l.startswith('FAIXA_SNR_EFETIVO_CSE:')], ['FAIXA_SNR_EFETIVO_CSE: min=%.4f max=%.4f' % (lo, hi)])
        self.assertEqual(A.snr_range(ROOT), (lo, hi))                                        # o portao aceita a linha do NOTES real
        for rel in ('data/cse_snr_range/cse_snr_range_table.tsv', 'src/make_snr_range.py', 'src/cse_realdata_adapter.py',
                    'src/make_null_offsets.py', 'data/blc1/null_offsets_6C1b_400.tsv'):
            self.assertIn(sha(os.path.join(ROOT, rel)), notes, rel)
        self.assertIn('antes de qualquer dado', notes)                                       # a regra "parcial" esta escrita antes dos dados

    def test_r3_generator_reproduces_table_rows(self):
        rows = S.parse_table(os.path.join(ROOT, 'data', 'cse_snr_range', 'cse_snr_range_table.tsv'))
        new = S.make_slices(ROOT, 2)
        for a, b in zip(new, rows[:2]):
            for c in S.COLS[1:]: self.assertAlmostEqual(a[c], b[c], delta=1e-6 * abs(b[c]), msg=c)
        for a in new: self.assertTrue(abs(a['snr_eff_turbo_stats'] - 5.22) < 0.1)
        p = os.path.join(self.tmp, 'range_try.tsv')
        with contextlib.redirect_stdout(io.StringIO()): self.assertEqual(S.main(['--out', p, '--n', '2']), 0)
        with contextlib.redirect_stderr(io.StringIO()): self.assertEqual(S.main(['--out', p, '--n', '2']), 3)   # nao sobrescreve

    def test_r3_partial_rule(self):
        mk = lambda flags: [dict(snr_eff_in_range=f) for f in flags]
        self.assertEqual(A.SNR_OUT_MAX, 3)
        self.assertEqual(A.snr_partial(mk([True] * 12 + [False] * 3), (5.0, 5.4)), (3, False, None))   # 3 fora: ainda nao
        n, par, why = A.snr_partial(mk([True] * 11 + [False] * 4), (5.0, 5.4))
        self.assertEqual((n, par), (4, True)); self.assertIn('(parcial) por faixa de S/N efetivo: 4/15 fora', why); self.assertNotIn('completude', why)
        self.assertEqual(A.snr_partial(mk([True] * 12 + [None] * 3), (5.0, 5.4))[:2], (3, False))       # None conta como fora
        self.assertEqual(A.snr_partial(mk([True] * 11 + [None] * 4), (5.0, 5.4))[:2], (4, True))

    def test_r3_partial_end_to_end_keeps_recovery(self):
        notes = os.path.join(self.root, 'NOTES.md'); keep = rd(notes); outs = {}
        try:
            for tag, line in (('fora', 'FAIXA_SNR_EFETIVO_CSE: min=0.1 max=0.2'), ('dentro', RANGE_LINE)):
                wr(notes, keep.replace(RANGE_LINE, line)); out = os.path.join(self.tmp, 'out_r3_' + tag)
                with registered_turbo(): rc, err = self.quiet(self.args(out))
                self.assertEqual(rc, 0, err); outs[tag] = json.loads(rd(os.path.join(out, A.OUT_JSON)))
        finally:
            wr(notes, keep)
        f, d = outs['fora'], outs['dentro']
        self.assertEqual(f['snr_effective']['n_cases_out_of_range'], 15); self.assertTrue(f['snr_effective']['parcial'])
        self.assertIn('(parcial) por faixa de S/N efetivo: 15/15 fora', f['verdict']); self.assertIn('fora da faixa registrada', f['verdict'])
        self.assertIn('faixa_snr_efetivo', f['parcial_reasons']); self.assertNotIn('faixa_snr_efetivo', d['parcial_reasons'])   # S-2
        self.assertEqual(d['snr_effective']['n_cases_out_of_range'], 0); self.assertFalse(d['snr_effective']['parcial']); self.assertNotIn('fora da faixa registrada', d['verdict'])   # (o '(parcial)' da completude < 50% e outro, do 9b.2)
        self.assertEqual((f['recovered'], f['completeness'], f['off_absence_classification']), (d['recovered'], d['completeness'], d['off_absence_classification']))
        self.assertEqual([c['recovered'] for c in f['cases']], [c['recovered'] for c in d['cases']])   # descritivo: a recuperacao conta igual

    # --- commit 10, R-2: hits de deriva de BLC1 fora da mascara, a <= 500 Hz da borda (so registro)
    def test_r2_shifted_blc1_hits(self):
        mask = ('blc1_publicado', 982.0000, 982.0010); d = 0.0307
        h = lambda f, dr, snr=6.0: dict(freq_MHz=f, drift=dr, snr=snr)
        hits = [h(982.0005, d), h(982.0010 + 300e-6, d), h(982.0000 - 499e-6, d + 0.01), h(982.0010 + 501e-6, d), h(982.0010 + 300e-6, d + 0.05), h(982.5, d)]
        got = A.shifted_blc1_hits(hits, mask, d)
        self.assertEqual([round(r['dist_from_mask_Hz']) for r in got], [499, 300])           # ordenado por frequencia
        self.assertEqual([round(r['dist_from_band_Hz']) for r in got], [599, 400])           # S-4: + 100 Hz (mascara = banda +- 100 Hz)
        self.assertEqual(sorted(r['freq_MHz'] for r in got), [r['freq_MHz'] for r in got])

    # --- commit 11, S-1: o portao aceita SO o sha atual do adaptador; os antigos (que continuam no NOTES como historico) falham
    OLD = {'7f222ded093d0a8e45ca3f9831944ee2771c7a21332a2abe1032baf9fbbc2833': 'commit 8', '5bec605e8e5c99fce145cf27c42f13e37fff3f93b530449293172de9f36bc46e': 'commit 9',
           '917afcaeba19029fcee17209dfb00b33f997c8e4f871e3272579531c54f2c33c': 'commit 10',
           'c2685921fbdea3d430fc19b900ad2bc6af1d6a142e33cf61676f9d5c07f37df3': 'commits 11 e 12 (superseded by commit 13)',
           'a25beb3484e79d171611d9d9d4472addc54c861c1d8cc967b30b4f7267dee18c': 'commit 13 (superseded by commit 14)',
           'c9d18b918a0fe83ed70f87b4d4cbe15d13257384f245299144e5defe0c58ad53': 'commit 14 (superseded by commit 15)'}

    def test_s1_gate_accepts_only_current_sha(self):
        me = sha(A.__file__); notes = os.path.join(self.root, 'NOTES.md'); keep = rd(notes)
        try:
            self.assertEqual(A.adapter_gate(self.root, me), me)                              # o atual passa
            hist = keep + ''.join('- `src/cse_realdata_adapter.py`: sha256 %s (historico, %s)\n' % (k, v) for k, v in self.OLD.items())
            wr(notes, hist)                                                                   # os antigos aparecem no NOTES como texto, como no repositorio real
            self.assertEqual(A.adapter_gate(self.root, me), me)
            for old, tag in self.OLD.items():
                self.assertIn(old, rd(notes))
                with self.assertRaises(B.Parar, msg=tag) as cm: A.adapter_gate(self.root, old)    # ... e mesmo assim falham
                self.assertIn('REVOGADO', str(cm.exception)); self.assertIn('S-1', str(cm.exception))
            with self.assertRaises(B.Parar) as cm: A.adapter_gate(self.root, '1' * 64)        # desconhecido: nao e o atual
            self.assertIn('so o adaptador atual passa', str(cm.exception))
            # sem linha ADAPTADOR_ATUAL: PARAR, mesmo com o sha do adaptador escrito em outro lugar do NOTES
            wr(notes, '\n'.join(l for l in keep.splitlines() if not l.startswith(A.CURRENT_KEY)) + '\n- src/cse_realdata_adapter.py %s\n' % me)
            with self.assertRaises(B.Parar) as cm: A.adapter_gate(self.root, me)
            self.assertIn(A.CURRENT_KEY, str(cm.exception))
            # a ULTIMA linha ADAPTADOR_ATUAL vale (o NOTES so cresce): o antigo deixa de ser o atual
            wr(notes, keep + 'ADAPTADOR_ATUAL: sha256=%s\n' % ('2' * 64))
            with self.assertRaises(B.Parar): A.adapter_gate(self.root, me)
            self.assertEqual(A.adapter_gate(self.root, '2' * 64), '2' * 64)
            # linha ADAPTADOR_REVOGADO do NOTES revoga mesmo o sha que seria o atual; linha atual revogada tambem PARA
            wr(notes, keep + 'ADAPTADOR_REVOGADO: sha256=%s\n' % me)
            with self.assertRaises(B.Parar) as cm: A.adapter_gate(self.root, me)
            self.assertIn('REVOGADO', str(cm.exception))
            wr(notes, keep + 'ADAPTADOR_ATUAL: sha256=%s\n' % list(self.OLD)[1])
            with self.assertRaises(B.Parar) as cm: A.adapter_gate(self.root, list(self.OLD)[1])
            self.assertIn('REVOGADO', str(cm.exception))
            for bad in ('ADAPTADOR_ATUAL: sha256=xyz', 'ADAPTADOR_REVOGADO: abc'):          # linha ilegivel => PARAR
                wr(notes, keep + bad + '\n')
                with self.assertRaises(B.Parar): A.adapter_gate(self.root, me)
        finally:
            wr(notes, keep)

    def test_s1_old_sha_fails_end_to_end_and_current_passes(self):
        notes = os.path.join(self.root, 'NOTES.md'); keep = rd(notes); out = os.path.join(self.tmp, 'out_s1')
        try:
            rc, err = self.quiet(self.args(out, '--dry-run')); self.assertEqual(rc, 0, err)    # o atual passa (portao completo, via main)
            old = list(self.OLD)[1]                                                           # 5bec605e: "rejeitado" so de intencao no commit 10
            wr(notes, keep.replace('ADAPTADOR_ATUAL: sha256=%s' % sha(A.__file__), 'ADAPTADOR_ATUAL: sha256=%s' % old))
            rc, err = self.quiet(self.args(out, '--dry-run')); self.assertEqual(rc, 3); self.assertIn('REVOGADO', err)
        finally:
            wr(notes, keep)
        self.assertFalse(os.path.exists(out))

    # --- commit 13: o portao do adaptador honra BLC1_FETCH_ATUAL / BLC1_FETCH_REVOGADO (antes: qualquer blc1_fetch.py com sha registrado em QUALQUER lugar do NOTES passava)
    def test_c13_gate_refuses_revoked_or_not_current_blc1_fetch(self):
        notes = os.path.join(self.root, 'NOTES.md'); keep = rd(notes); out = os.path.join(self.tmp, 'out_c13')
        fetch_sha = sha(os.path.join(self.root, 'src/blc1_fetch.py')); old_fetch = 'da65decc85d203d40ad52bdafa452bda0951213910f67c778bebea3ad0665a6e'
        c12_fetch = '82692f065f4e57711322a21272b6232bcffd8ceec1bd9eaf5e6d3fb2d9be428e'
        def gate(txt=None, revoked=None):
            if txt is not None: wr(notes, txt)
            ctx = mock.patch.dict(B.REVOKED_FETCH_SHA256, revoked or {})
            with ctx: return self.quiet(self.args(out, '--dry-run'))
        try:
            rc, err = gate(); self.assertEqual(rc, 0, err)                                                # o blc1_fetch.py atual passa (portao completo, via main)
            self.assertEqual(A.check_gate(self.root, [NULLS])['src/blc1_fetch.py'], fetch_sha)
            # (1) o sha do script esta registrado no NOTES (como sempre) mas tambem na linha REVOGADO => antes passava, agora PARA
            rc, err = gate(keep + 'BLC1_FETCH_REVOGADO: sha256=%s\n' % fetch_sha); self.assertEqual(rc, 3); self.assertIn('REVOGADO', err); self.assertIn('blc1_fetch.py', err)
            # (2) a lista do CODIGO do blc1_fetch revoga o sha da copia
            rc, err = gate(keep, {fetch_sha: 'teste'}); self.assertEqual(rc, 3); self.assertIn('REVOGADO', err)
            # (3) ATUAL aponta para o da65decc (revogado no codigo): PARAR; e para o do commit 12: PARAR
            for bad in (old_fetch, c12_fetch):
                rc, err = gate(keep + 'BLC1_FETCH_ATUAL: sha256=%s\n' % bad); self.assertEqual(rc, 3, bad); self.assertIn('REVOGADO', err)
            # (4) ATUAL e outro sha qualquer, sem linha, ou ilegivel: PARAR (so o script atual passa)
            rc, err = gate(keep + 'BLC1_FETCH_ATUAL: sha256=%s\n' % ('2' * 64)); self.assertEqual(rc, 3); self.assertIn('so o script atual passa', err)
            self.assertIn('REVOGADO', err)                                                     # commit 15: o ATUAL substituido fica revogado (nunca volta)
            rc, err = gate('\n'.join(l for l in keep.splitlines() if not l.startswith('BLC1_FETCH_ATUAL')) + '\n- src/blc1_fetch.py %s\n' % fetch_sha); self.assertEqual(rc, 3); self.assertIn('BLC1_FETCH_ATUAL', err)
            rc, err = gate(keep + 'BLC1_FETCH_ATUAL: sha256=xyz\n'); self.assertEqual(rc, 3); self.assertIn('ilegivel', err)
            # (5) o sha antigo como TEXTO no NOTES (historico) nao atrapalha o atual
            rc, err = gate(keep + '- historico: blc1_fetch.py %s e %s\n' % (old_fetch, c12_fetch)); self.assertEqual(rc, 0, err)
        finally:
            wr(notes, keep)
        self.assertFalse(os.path.exists(out))

    def test_c13_real_notes_current_fetch_and_revoked_lines(self):
        notes = rd(os.path.join(ROOT, 'NOTES.md')); me = sha(os.path.join(ROOT, 'src/blc1_fetch.py'))
        self.assertEqual(B.fetch_gate(ROOT, notes), [])                                                 # o NOTES REAL aponta para o blc1_fetch.py deste repositorio
        lines = [l.strip() for l in notes.splitlines()]
        self.assertEqual([l for l in lines if l.startswith('BLC1_FETCH_ATUAL:')][-1], 'BLC1_FETCH_ATUAL: sha256=%s' % me)
        for old in ('da65decc85d203d40ad52bdafa452bda0951213910f67c778bebea3ad0665a6e', '82692f065f4e57711322a21272b6232bcffd8ceec1bd9eaf5e6d3fb2d9be428e', 'dd59f1e37351b4db5f019e4513a1b6d9c5391b9919d00bf53da8e937c6e94c77'):
            self.assertIn('BLC1_FETCH_REVOGADO: sha256=%s' % old, lines); self.assertIn(old, B.REVOKED_FETCH_SHA256)

    def test_s1_real_notes_current_and_revoked_lines(self):
        notes = rd(os.path.join(ROOT, 'NOTES.md')); me = sha(A.__file__)
        self.assertEqual(A.adapter_gate(ROOT, me), me)                                        # o NOTES REAL aponta para o adaptador deste repositorio
        lines = [l.strip() for l in notes.splitlines()]
        cur = [l for l in lines if l.startswith(A.CURRENT_KEY + ':')]
        self.assertEqual(cur[-1], 'ADAPTADOR_ATUAL: sha256=%s' % me)
        for old in self.OLD:
            self.assertIn('ADAPTADOR_REVOGADO: sha256=%s' % old, lines); self.assertIn(old, A.REVOKED_ADAPTER_SHA256)
        self.assertEqual(set(A.REVOKED_ADAPTER_SHA256), set(self.OLD)); self.assertNotIn(me, A.REVOKED_ADAPTER_SHA256)

    # --- commit 14, W-2b: o portao AUDITADO do adaptador e o estrito; W-4: PLANO_ATUAL / HEADER_REF_ATUAL
    def test_c14_w2b_adapter_uses_strict_audit_gate(self):
        notes = os.path.join(self.root, 'NOTES.md'); keep = rd(notes); pre = sha(os.path.join(self.root, 'PREREG.md'))
        k, v = [l for l in keep.splitlines() if 'AUDITADO:' in l]
        rest = '\n'.join(l for l in keep.splitlines() if 'AUDITADO:' not in l) + '\n'
        old9e = 'AUDITADO: Elyra Kryptos, teste, PREREG.md sha256 %s\nAUDITADO: Elyra Voynich, teste, PREREG.md sha256 %s\n' % (pre, pre)
        try:
            self.assertEqual(A.check_gate(self.root, [NULLS]).get(A.SCRIPT), sha(A.__file__))
            for name, txt in (('so as linhas do 9e', rest + old9e), ('so Kryptos', rest + k + '\n'), ('Kryptos duas vezes', rest + k + '\n' + k + '\n'),
                              ('NAO AUDITADO', rest + 'NAO ' + k + '\nNAO ' + v + '\n'), ('em bloco de codigo', rest + '```\n' + k + '\n' + v + '\n```\n'),
                              ('em comentario', rest + '<!--\n' + k + '\n' + v + '\n-->\n'), ('recuadas', rest + ' ' + k + '\n ' + v + '\n'),
                              ('script antigo', rest + (k + '\n' + v + '\n').replace(sha(os.path.join(self.root, 'src/blc1_fetch.py')), 'dd59f1e37351b4db5f019e4513a1b6d9c5391b9919d00bf53da8e937c6e94c77'))):
                wr(notes, txt)
                with self.assertRaises(B.Parar, msg=name) as cm: A.check_gate(self.root, [NULLS])
                self.assertIn('portao de auditoria fechado', str(cm.exception), name)
            wr(notes, keep); ad = os.path.join(self.root, 'prereg_addenda', 'ADENDO_9G_BLC1.md'); wr(ad, 'novo\n')
            try:
                with self.assertRaises(B.Parar): A.check_gate(self.root, [NULLS])
            finally: os.remove(ad)
            self.assertFalse(hasattr(B, 'audit_gate'))                                           # o portao antigo (so PREREG) nao existe mais
        finally:
            wr(notes, keep)

    # --- commit 15 (W-17 / K14-1): a linha AUDITADO cita o sha do adaptador; ADAPTADOR_* passa pelo rastreador
    def swapped(self):
        """copia do adaptador com 1 linha de comentario a mais (o "adaptador trocado" da Kryptos), e o patch que faz o check_gate rodar como ela."""
        p = os.path.join(self.root, 'adaptador_trocado.py'); wr(p, rd(A.__file__) + '# trocado depois da auditoria\n')
        return p, mock.patch.object(A, '__file__', p)
    def test_c15_k14_1_kryptos_repro_swapped_adapter_with_new_current_line(self):
        """reproducao da Kryptos (K14-1): adaptador trocado + ADAPTADOR_ATUAL novo (visivel, ou escondido num comentario / bloco de codigo) + as MESMAS linhas AUDITADO
        => antes passava; agora o portao de auditoria fecha (a linha cita o sha do adaptador auditado)."""
        notes = os.path.join(self.root, 'NOTES.md'); keep = rd(notes); p, patch = self.swapped(); new = sha(p)
        try:
            A.check_gate(self.root, [NULLS])
            for name, add in (('visivel', 'ADAPTADOR_ATUAL: sha256=%s\n' % new), ('comentario', '<!--\nADAPTADOR_ATUAL: sha256=%s\n-->\n' % new),
                              ('codigo', '```\nADAPTADOR_ATUAL: sha256=%s\n```\n' % new), ('citacao', '> ADAPTADOR_ATUAL: sha256=%s\n' % new), ('nenhuma', '')):
                wr(notes, keep + add)
                with patch, self.assertRaises(B.Parar, msg=name) as cm: A.check_gate(self.root, [NULLS])
                self.assertIn('portao de auditoria fechado', str(cm.exception), name)
                if name in ('comentario', 'codigo', 'citacao'):
                    self.assertTrue(B.pin_tag_problems(rd(notes)), name)
                    with self.assertRaises(B.Parar, msg=name) as cm: A.adapter_gate(self.root, sha(A.__file__))
                    self.assertIn('escondida', str(cm.exception), name)
            k, v = [l for l in keep.splitlines() if l.startswith('AUDITADO:')]                # linhas que citam o adaptador novo: abrem (com o ADAPTADOR_ATUAL novo)
            wr(notes, keep + k.replace(sha(A.__file__), new) + '\n' + v.replace(sha(A.__file__), new) + '\nADAPTADOR_ATUAL: sha256=%s\n' % new)
            with patch: self.assertEqual(A.check_gate(self.root, [NULLS])[A.SCRIPT], new)
        finally:
            wr(notes, keep)
    def test_c15_w17_root_copy_of_adapter_must_match_running_one(self):
        """com uma copia em <root>/src, o sha da copia e o do modulo que roda tem de ser o MESMO (e o citado na linha)."""
        notes = os.path.join(self.root, 'NOTES.md'); keep = rd(notes); cp = os.path.join(self.root, 'src', 'cse_realdata_adapter.py')
        try:
            wr(cp, rd(A.__file__)); A.check_gate(self.root, [NULLS])
            wr(cp, rd(A.__file__) + '# outro\n')
            with self.assertRaises(B.Parar) as cm: A.check_gate(self.root, [NULLS])
            self.assertIn('portao de auditoria fechado', str(cm.exception))
        finally:
            if os.path.exists(cp): os.remove(cp)
            wr(notes, keep)
    def test_c15_w17_plan_or_reference_changed_after_audit_closes_adapter_gate(self):
        notes = os.path.join(self.root, 'NOTES.md'); keep = rd(notes)
        for rel, tag in (('data/blc1/blc1_fetch_plan.tsv', 'PLANO_ATUAL'), ('data/blc1/header_reference.tsv', 'HEADER_REF_ATUAL')):
            p = os.path.join(self.root, rel); old = rd(p, 'rb')
            try:
                wr(p, old + b'# mudado\n'); wr(notes, keep + '%s: sha256=%s\n' % (tag, sha(p)))          # ATUAL novo, mesmas AUDITADO (a W-17 da Voynich, pelo adaptador)
                with self.assertRaises(B.Parar, msg=rel) as cm: A.check_gate(self.root, [NULLS])
                self.assertIn('portao de auditoria fechado', str(cm.exception), rel)
            finally:
                wr(p, old); wr(notes, keep)
        A.check_gate(self.root, [NULLS])

    def test_c14_w4_old_plan_or_header_reference_refused(self):
        notes = os.path.join(self.root, 'NOTES.md'); keep = rd(notes); plan = os.path.join(self.root, 'data/blc1/blc1_fetch_plan.tsv'); cur = sha(plan)
        try:
            for name, txt in (('sem PLANO_ATUAL', '\n'.join(l for l in keep.splitlines() if not l.startswith('PLANO_ATUAL')) + '\n- historico plano %s\n' % cur),
                              ('PLANO_ATUAL antigo por ultimo', keep + 'PLANO_ATUAL: sha256=f6addeaf4f97a74d84eeb077eeab220ba59ef7e4a715bfef4ed338db7118ee06\n'),
                              ('PLANO_ATUAL ilegivel', keep + 'PLANO_ATUAL: %s\n' % cur), ('HEADER_REF_ATUAL antigo', keep + 'HEADER_REF_ATUAL: sha256=1a2a1f923a8ff230d5cac073479635ab34f81a633f9687232e079709853a9b75\n')):
                wr(notes, txt)
                with self.assertRaises(B.Parar, msg=name) as cm: A.check_gate(self.root, [NULLS])
                self.assertIn('W-4', str(cm.exception), name)
            wr(notes, keep); A.check_gate(self.root, [NULLS])
            for hid in ('```\nPLANO_ATUAL: sha256=%s\n```\n' % ('5' * 64), '> PLANO_ATUAL: sha256=%s\n' % ('6' * 64)):     # commit 15 (K14-1): escondida => PARAR, nao "ignorada"
                wr(notes, keep + hid)
                with self.assertRaises(B.Parar) as cm: A.check_gate(self.root, [NULLS])
                self.assertIn('escondida', str(cm.exception))
        finally:
            wr(notes, keep)

    # --- commit 11, S-2: o veredito diz por que e "(parcial)", com redacao distinta para cada motivo
    def test_s2_verdict_states_the_parcial_reason(self):
        c_low, c_ok = A.classify(7), A.classify(12)
        faixa_motivo = A.snr_partial([dict(snr_eff_in_range=False)] * 4 + [dict(snr_eff_in_range=True)] * 11, (5.0, 5.4))[2]
        t, r = A.build_verdict(c_low[2], c_low[1], False, None)                                # so completude < 50%
        self.assertEqual(r, ['completude_9d8']); self.assertIn('(parcial) por completude do CSE (9b.2, 9d.8): recuperadas 7/15', t)
        self.assertNotIn('faixa de S/N efetivo', t)
        t, r = A.build_verdict(c_ok[2], c_ok[1], True, faixa_motivo)                           # so faixa de S/N efetivo
        self.assertEqual(r, ['faixa_snr_efetivo']); self.assertIn('(parcial) por faixa de S/N efetivo: 4/15 fora', t)
        self.assertNotIn('por completude', t)
        t, r = A.build_verdict(c_low[2], c_low[1], True, faixa_motivo)                         # os dois, cumulativos, cada um com a sua redacao
        self.assertEqual(r, ['completude_9d8', 'faixa_snr_efetivo'])
        self.assertIn('(parcial) por completude do CSE', t); self.assertIn('(parcial) por faixa de S/N efetivo: 4/15 fora', t)
        t, r = A.build_verdict(c_ok[2], c_ok[1], False, None)                                  # nenhum: sem "(parcial)"
        self.assertEqual(r, []); self.assertNotIn('(parcial)', t)

    # --- commit 11, S-3: integracao quase constante PARA por arquivo em validate_inputs (exit 3)
    def test_s3_near_constant_file_stops_in_validate_inputs(self):
        rng = np.random.default_rng(SEED + 1103)
        near = (10.0 + 1e-6 * rng.choice([-1.0, 0.0, 1.0], size=A.NWIN)).astype('<f4')       # != constante em f4, desvio ~8e-7 <= 1e-6 x mediana (~1)
        self.assertTrue((near != near[0]).any()); self.assertLessEqual(float(near.astype('f8').std()), 1e-6)
        A.check_integrations(near, 'um_arquivo_1D')                                              # o R-5 (valores iguais) nao pega: o S-3 e que pega
        raw, logs = self._raw_with('s3', near, stem_idx=1, i=40, whole=True)
        with self.assertRaises(B.Parar) as cm:
            A.validate_inputs(self.root, raw, logs, os.path.join(self.root, P1), os.path.join(self.root, MR))
        self.assertIn('S-3', str(cm.exception)); self.assertIn('int_0040', str(cm.exception))
        out = os.path.join(self.tmp, 'out_s3')
        argv = ['--root', self.root, '--rawdir', raw, '--logdir', logs, '--null-offsets', NULLS, '--outdir', out]
        with registered_turbo(): rc, err = self.quiet(argv)
        self.assertEqual(rc, 3); self.assertIn('S-3', err); self.assertFalse(os.path.exists(os.path.join(out, A.OUT_JSON)))
        shutil.rmtree(raw); shutil.rmtree(logs)
        A.check_file_stds({'a': 1.0, 'b': 1.1, 'c': 0.9})                                         # ruido normal passa
        with self.assertRaises(B.Parar): A.check_file_stds({'a': 1.0, 'b': 1.1, 'c': 9e-7})
        A.check_file_stds({'unico': 0.0})                                                          # < 2 arquivos: nada a comparar

    # --- commit 10, R-6: arquivo real dos 400 offsets (sintetico), sha no NOTES e no MANIFEST; contagens
    def test_r6_real_offsets_file(self):
        p = os.path.join(ROOT, 'data', 'blc1', 'null_offsets_6C1b_400.tsv')
        self.assertEqual(rd(p, 'rb'), M.render(M.draw()).encode('utf-8'))                    # regenera byte a byte (numpy do requirements.lock)
        offs = A.load_null_offsets(p); self.assertEqual(len(offs), 400)
        h = sha(p)
        self.assertIn(h, rd(os.path.join(ROOT, 'NOTES.md')))
        self.assertIn('%s  data/blc1/null_offsets_6C1b_400.tsv' % h, rd(os.path.join(ROOT, 'data', 'MANIFEST.sha256')))
        pub = os.path.join(ROOT, 'data', 'blc1', 'blc1_published.tsv'); drift, _ = C.read_drift(pub)
        ons, _ = A.plan_cases(B.read_tsv(os.path.join(ROOT, 'data', 'blc1', 'blc1_fetch_plan.tsv')))
        g = S.geometry(ROOT); f_inj = g['fch1_win'] + g['foff'] * C.CHAN_IDX; lo, hi = A.window_range_MHz(g)
        tol = C.FREQ_TOL_HZ * 1e-6
        out = [o for o in offs if f_inj + o * 1e-6 - tol < lo or f_inj + o * 1e-6 + tol > hi]
        masks = A.mask_intervals(f_inj, drift, A.blc1_track_MHz(pub, ons))
        msk = [int(round(o / 80.1)) for o in offs if o not in out and A._masked_by(f_inj + o * 1e-6, masks)]
        self.assertEqual((len(out), all(o > 0 for o in out), msk), (30, True, [-728]))      # R-1/R-4 da Kryptos: 30 fora da janela, 1 mascarado

    def test_r4_origin_of_offsets_registered(self):
        notes = rd(os.path.join(ROOT, 'NOTES.md'))
        self.assertIn('offsets nulos são medidos a partir da trilha injetada', notes)
        self.assertIn('o PREREG não decide', notes)

    # --- rede e dry-run
    def test_no_network_guard(self):
        with A.sem_rede():
            with self.assertRaises(A.RedeProibida): socket.create_connection(('127.0.0.1', 9))
            with self.assertRaises(A.RedeProibida): socket.getaddrinfo('example.org', 80)
            s = socket.socket()
            try:
                with self.assertRaises(A.RedeProibida): s.connect(('127.0.0.1', 9))
            finally: s.close()
        self.assertIsNot(socket.create_connection, None)
        self.assertEqual(socket.create_connection.__name__, 'create_connection')

    def test_dry_run_writes_nothing(self):
        out = os.path.join(self.tmp, 'out_dry')
        def snap():
            return sorted((os.path.relpath(os.path.join(d, f), self.tmp), os.path.getsize(os.path.join(d, f))) for d, _, fs in os.walk(self.tmp) for f in fs)
        before = snap()
        with registered_turbo(): rc, err = self.quiet(self.args(out, '--dry-run'))
        self.assertEqual(rc, 0, err); self.assertFalse(os.path.exists(out)); self.assertEqual(before, snap())

    # --- ponta a ponta (turboSETI real, 15 casos), duas vezes: deterministico e sem rede
    def test_end_to_end_deterministic_no_network(self):
        calls = []
        real_connect = socket.socket.connect
        def spy(self_, *a): calls.append(a); return real_connect(self_, *a)
        socket.socket.connect = spy
        try:
            outs = []
            for tag in ('a', 'b'):
                out = os.path.join(self.tmp, 'out_' + tag)
                with registered_turbo(): rc, err = self.quiet(self.args(out))
                self.assertEqual(rc, 0, err); outs.append(out)
        finally:
            socket.socket.connect = real_connect
        self.assertEqual(calls, [])
        s = [rd(os.path.join(o, A.OUT_SHA)) for o in outs]
        self.assertEqual(s[0], s[1])                                                      # mesma seed/entrada => mesmo sha das saidas
        for o in outs:
            self.assertEqual(sorted(os.listdir(o)), sorted([A.OUT_JSON, A.OUT_TSV, A.OUT_SHA, A.OUT_LOG]))   # .fil com injecao apagados
        r = json.loads(rd(os.path.join(outs[0], A.OUT_JSON)))
        self.assertEqual((r['denominator'], len(r['cases']), r['seed'], r['synthetic_only']), (15, 15, 20261209 + 24, False))
        self.assertAlmostEqual(r['completeness'], r['recovered'] / 15)
        self.assertEqual(r['off_absence_classification'], A.classify(r['recovered'])[1])
        for c in r['cases']:
            self.assertEqual(c['injected_channels_first_row'], [48000])
            self.assertEqual(c['injected_channels_last_row'], [48002])                    # foff > 0, deriva +0,0307 Hz/s
            # N-6: numeros fixos independentes (nao a formula do codigo): 10,2/sqrt(107) = 0,98607122; ruido N(10,1) da auditoria
            self.assertAlmostEqual(c['amplitude_per_integration'] / c['sigma_setigen'], 0.98607122, places=7)
            self.assertAlmostEqual(c['sigma_setigen'], 0.985, delta=0.02)                 # plant_b, "plano": 0,985
            self.assertAlmostEqual(c['sigma_robusto_mad'], 1.0, delta=0.03)               # plant_b, "plano": 1,001
            self.assertAlmostEqual(c['snr_eff_turbo_stats'], 5.22, delta=0.35)            # plant_b, "plano": 5,22 (N-3)
            self.assertIn('snr_turbo_hit', c); self.assertIn(c['snr_eff_in_range'], (True, False))
            self.assertEqual(c['null_evaluable'] + c['null_out_of_window_indeterminado'] + c['null_masked_indeterminado'], 400)
        txt = rd(os.path.join(outs[0], A.OUT_JSON))
        self.assertNotIn(self.tmp, txt)                                                   # sem caminho absoluto
        self.assertNotIn('sinal de interesse', txt.lower())


if __name__ == '__main__':
    unittest.main(verbosity=1)

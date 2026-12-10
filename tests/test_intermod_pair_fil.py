#!/usr/bin/env python3
"""Testes de src/intermod_pair_fil.py com espectros SINTETICOS (seed 20261209; numpy e, se disponivel, setigen). Nenhum dado de BLC1."""
import gc, importlib.util, json, os, sys, tempfile, unittest, warnings
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'src'))
import intermod_pair_fil as I
import blc1_fetch as B

SEED = 20261209
NCH = 1 << 20
BAND = (960.0, 1088.0)
FOFF = -(BAND[1] - BAND[0]) / NCH
FCH1 = BAND[1]

def noise(seed=SEED):
    rng = np.random.default_rng(seed)
    return (rng.chisquare(4, NCH) / 4.0 * 1000.0).astype('f4')

def add_carrier(spec, f, level=2e5):
    i = int(round((f - FCH1) / FOFF)); spec[i] += level; return i

class _SemVazamento(unittest.TestCase):
    """commit 14 (N6 da Firefly): nenhum teste desta suite pode deixar arquivo aberto; os ResourceWarning sao gravados e conferidos no tearDown (como no _Base do test_blc1_fetch)."""
    def setUp(self):
        self._wctx = warnings.catch_warnings(record=True); self._wlog = self._wctx.__enter__(); warnings.simplefilter('always', ResourceWarning)
    def tearDown(self):
        gc.collect(); self._wctx.__exit__(None, None, None)
        rw = ['%s:%s %s' % (os.path.basename(w.filename), w.lineno, w.message) for w in self._wlog if issubclass(w.category, ResourceWarning)]
        self.assertEqual(rw, [], 'ResourceWarning (arquivo nao fechado)')

def hdr():
    return dict(fch1=FCH1, foff=FOFF, nchans=NCH, nbits=32, nifs=1, tsamp=16.777216, tstart=58602.5)

class T(_SemVazamento):
    def test_planted_intermod_detected_with_low_control_fraction(self):
        s = noise(); target = 982.0026
        i1 = add_carrier(s, 990.123456); f1 = FCH1 + FOFF * i1
        # alvo exato na grade: 2*f1 - f2 = alvo => f2 = 2*f1 - alvo
        f2 = 2 * f1 - target; i2 = add_carrier(s, f2)
        for f in (975.1, 1001.7, 1020.3, 965.9): add_carrier(s, f)
        r = I.analyse(hdr(), s, 'sint', targets={'f_BLC1': target})
        t = r['targets']['f_BLC1']
        self.assertGreaterEqual(t['matches'], 1); self.assertLess(t['frac_ctrl_ge'], 0.05); self.assertTrue(t['rfi_counts'])
    def test_no_plant_no_rfi_claim(self):
        s = noise(); [add_carrier(s, f) for f in (975.1, 1001.7, 1020.3, 965.9, 1033.3)]
        r = I.analyse(hdr(), s, 'sint', targets={'f_BLC1': 982.0026}); t = r['targets']['f_BLC1']
        self.assertEqual(t['matches'], 0); self.assertFalse(t['rfi_counts'])
    def test_comb_member_counts_only_with_low_shift_rate(self):
        s = noise(); add_carrier(s, I.F_BLC1 + I.NU); add_carrier(s, 1001.0)
        r = I.analyse(hdr(), s, 'sint'); c = r['comb']['N=2.000004']
        self.assertEqual(len(c['members_with_carrier']), 1); self.assertLess(c['shifted_match_rate'], 0.05); self.assertTrue(c['veto_counts'])
        # muitas portadoras espalhadas: taxa de acaso alta => 'indeterminado', nao veto
        s2 = noise(); rng = np.random.default_rng(SEED)
        for f in rng.uniform(961, 1087, 300): add_carrier(s2, f)
        add_carrier(s2, I.F_BLC1 + I.NU)
        c2 = I.analyse(hdr(), s2, 'sint')['comb']['N=2.000004']
        if c2['shifted_match_rate'] >= 0.05: self.assertFalse(c2['veto_counts']); self.assertTrue(c2['indeterminate'])
    def test_companions_and_band(self):
        r = I.analyse(hdr(), noise(), 'sint')
        self.assertEqual(set(r['targets']), {'f_BLC1', 'n=-135', 'n=-63', 'n=+40'})
        self.assertFalse(r['targets']['n=-135']['in_band']); self.assertFalse(r['targets']['n=-63']['in_band']); self.assertTrue(r['targets']['n=+40']['in_band'])
        self.assertAlmostEqual(r['targets']['n=-135']['target_MHz'], 712.00206, 4); self.assertAlmostEqual(r['targets']['n=+40']['target_MHz'], 1062.00276, 4)
        self.assertEqual(r['drift_tolerances']['primaria_Hz_s'], 0.027); self.assertEqual(r['drift_tolerances']['sensibilidade_Hz_s'], 0.01)
    def test_deterministic(self):
        a = I.analyse(hdr(), noise(), 'x'); b = I.analyse(hdr(), noise(), 'x')
        self.assertEqual(json.dumps(a, sort_keys=True, default=str), json.dumps(b, sort_keys=True, default=str))
    def test_shift_offsets_are_integer_multiples_and_outside_trail(self):
        sh = I.shift_offsets_MHz(np.random.default_rng(SEED + 25)); self.assertEqual(len(sh), 400); self.assertEqual(len(set(np.round(sh, 9))), 400)
        self.assertTrue(np.all(np.abs(sh) >= 2e-3 - 1e-12)); self.assertTrue(np.all(np.abs(sh) <= 80e-3 + 1e-9))
        self.assertTrue(np.allclose(sh / 80.1e-6, np.round(sh / 80.1e-6)))
    def test_fil_roundtrip_and_rejects_multi_integration(self):
        s = noise(); h = dict(telescope_id=4, source_name='SYNTH', tstart=58602.5, tsamp=16.777216, fch1=FCH1, foff=FOFF, nchans=NCH, nbits=32, nifs=1)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'a.fil')
            with open(p, 'wb') as f: f.write(B.build_sigproc(h) + s.tobytes())          # commit 14 (N6): fechado
            hh, ss = I.read_fil_single(p); self.assertTrue(np.array_equal(ss, s))
            self.assertEqual(I.main([p, '--outdir', os.path.join(d, 'o')]), 0); self.assertTrue(os.path.exists(os.path.join(d, 'o', 'a.fil.json')))
            p2 = os.path.join(d, 'b.fil')
            with open(p2, 'wb') as f: f.write(B.build_sigproc(h) + s.tobytes() + s.tobytes())
            with self.assertRaises(SystemExit): I.read_fil_single(p2)
    @unittest.skipUnless(importlib.util.find_spec('setigen'), 'setigen ausente')
    def test_setigen_planted_carriers(self):
        import setigen as stg
        fr = stg.Frame(fchans=2 ** 16, tchans=1, df=abs(FOFF) * 16 * 1e6, dt=16.777216, fch1=FCH1 * 1e6, ascending=False)
        fr.add_noise(x_mean=10, noise_type='chi2')
        data = np.array(fr.get_data(), dtype='f4').ravel()
        self.assertEqual(data.size, 2 ** 16)
        h = dict(fch1=FCH1, foff=FOFF * 16, nchans=2 ** 16, nbits=32, nifs=1)
        for f in (975.1, 1001.7): i = int(round((f - FCH1) / h['foff'])); data[i] += 5000
        idx, z = I.strong_carriers(data, block=512); self.assertGreaterEqual(len(idx), 2)

if __name__ == '__main__':
    unittest.main(verbosity=1)

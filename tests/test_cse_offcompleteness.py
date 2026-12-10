#!/usr/bin/env python3
"""Testes de src/cse_offcompleteness.py SOMENTE com dados sinteticos gerados pelo proprio script (nenhum dado de BLC1).
Rodar com o venv que tem setigen 2.7.0 e turbo-seti 2.3.2."""
import json, os, shutil, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, os.path.join(ROOT, 'src'))
import cse_offcompleteness as C

PUB = os.path.join(ROOT, 'data', 'blc1', 'blc1_published.tsv')


class TCSE(unittest.TestCase):
    def test_constants_9d1(self):
        self.assertEqual(C.SEED_CSE, 20261209 + 24)
        self.assertEqual(C.N_CASES, 15)
        self.assertAlmostEqual(C.SNR_PANEL * (C.N_SLICE / C.N_PANEL) ** 0.5, 4.18, places=2)
        self.assertEqual(C.DRIFT_TOL, 0.01263)
        self.assertEqual(C.CHAN_IDX, 48000)

    def test_drift_read_from_published(self):
        d, vals = C.read_drift(PUB)
        self.assertEqual(vals, [0.0312, 0.0303, 0.0305])
        self.assertAlmostEqual(d, 0.0306666667, places=8)

    def test_evaluate_criteria(self):
        f = 982.0; dr = 0.0307
        self.assertTrue(C.evaluate([dict(drift=0.0293, snr=6.0, freq_MHz=f, index=0)], f, dr)[0])
        self.assertFalse(C.evaluate([dict(drift=0.0293, snr=4.9, freq_MHz=f, index=0)], f, dr)[0])          # SNR < 5
        self.assertFalse(C.evaluate([dict(drift=0.0293, snr=6.0, freq_MHz=f + 101e-6, index=0)], f, dr)[0])  # > 100 Hz
        self.assertTrue(C.evaluate([dict(drift=0.0293, snr=6.0, freq_MHz=f + 99e-6, index=0)], f, dr)[0])
        self.assertFalse(C.evaluate([dict(drift=0.0307 + 0.0127, snr=6.0, freq_MHz=f, index=0)], f, dr)[0])  # deriva fora
        self.assertTrue(C.evaluate([dict(drift=0.0307 - 0.0126, snr=6.0, freq_MHz=f, index=0)], f, dr)[0])

    def _run(self, sign, cases=2):
        out = tempfile.mkdtemp()
        try:
            self.assertEqual(C.main(['--outdir', out, '--foff-sign', sign, '--cases', str(cases), '--published', PUB]), 0)
            return json.load(open(os.path.join(out, 'cse_results_%s.json' % sign)))
        finally:
            shutil.rmtree(out)

    def test_injection_amplitude_and_channel_both_foff_signs(self):
        for sign in ('neg', 'pos'):
            d = self._run(sign)
            self.assertTrue(d['synthetic_only'])
            for c in d['cases']:
                self.assertEqual(c['injected_channels_first_row'], [48000])                 # canal-indice 48 000 de armazenamento
                amp_expected = 10.2 * c['sigma_setigen'] / 107 ** 0.5
                self.assertAlmostEqual(c['amplitude_per_integration'], amp_expected, places=9)
                self.assertAlmostEqual(c['expected_slice_snr'], 4.18, places=2)
            last = [c['injected_channels_last_row'][0] for c in d['cases']]
            self.assertTrue(all(x == (47998 if sign == 'neg' else 48002) for x in last), (sign, last))   # deriva +0,0307 Hz/s

    def test_deterministic_seed(self):
        a = self._run('neg'); b = self._run('neg')
        self.assertEqual([c['recovered'] for c in a['cases']], [c['recovered'] for c in b['cases']])
        self.assertEqual(a['seed'], 20261209 + 24)

    def test_partial_run_marked_test(self):
        d = self._run('neg', 1)
        self.assertIn('TESTE', d['verdict'])


if __name__ == '__main__':
    unittest.main(verbosity=1)

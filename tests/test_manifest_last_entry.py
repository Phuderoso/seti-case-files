#!/usr/bin/env python3
"""Teste de tools/manifest_last_entry.awk (commit 11) e da verificacao "ultima entrada de cada caminho" de data/MANIFEST.sha256.
Sem rede, sem dado de BLC1; usa so awk e sha256sum (POSIX). NEUTRO PARA O CI: nao esta no .github/workflows/repro.yml (o workflow nao
foi alterado); roda a mao com `python3 tests/test_manifest_last_entry.py`. Sem awk ou sem sha256sum no PATH, os testes sao pulados."""
import gc, hashlib, os, shutil, subprocess, sys, tempfile, unittest, warnings
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
AWK = os.path.join(ROOT, 'tools', 'manifest_last_entry.awk')
HAVE = bool(shutil.which('awk') and shutil.which('sha256sum'))


def sha(b): return hashlib.sha256(b).hexdigest()


class _SemVazamento(unittest.TestCase):
    """commit 14 (N6 da Firefly): nenhum teste desta suite pode deixar arquivo aberto; os ResourceWarning sao gravados e conferidos no tearDown (como no _Base do test_blc1_fetch)."""
    def setUp(self):
        self._wctx = warnings.catch_warnings(record=True); self._wlog = self._wctx.__enter__(); warnings.simplefilter('always', ResourceWarning)
    def tearDown(self):
        gc.collect(); self._wctx.__exit__(None, None, None)
        rw = ['%s:%s %s' % (os.path.basename(w.filename), w.lineno, w.message) for w in self._wlog if issubclass(w.category, ResourceWarning)]
        self.assertEqual(rw, [], 'ResourceWarning (arquivo nao fechado)')


def _read_bytes(p):
    with open(p, 'rb') as f: return f.read()          # commit 14 (N6): fechado


def last_entries(manifest):
    r = subprocess.run(['awk', '-f', AWK, manifest], capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


@unittest.skipUnless(HAVE, 'awk/sha256sum ausentes')
class TManifestLastEntry(_SemVazamento):
    def test_synthetic_manifest_last_entry_per_path(self):
        d = tempfile.mkdtemp(prefix='manifest_test_')
        try:
            a_old, a_new, b = b'a-old', b'a-new', b'bbb'
            with open(os.path.join(d, 'a.txt'), 'wb') as f: f.write(a_new)
            with open(os.path.join(d, 'b.txt'), 'wb') as f: f.write(b)
            with open(os.path.join(d, 'sub dir.txt'), 'wb') as f: f.write(b)
            m = os.path.join(d, 'M.sha256')
            lines = ['# comentario', '', '[2026-12-09 X] %s  a.txt' % sha(a_old), '%s  rawchunk 0 buffer' % ('0' * 64),
                     '%s  %s' % (sha(b), 'b.txt  # commit 9: com comentario'), '%s  a.txt  # commit 10: versao atual' % sha(a_new),
                     '%s  sub dir.txt' % sha(b), '%s  fora_do_repo.bin' % ('1' * 64)]
            with open(m, 'w', encoding='utf-8') as f: f.write('\n'.join(lines) + '\n')
            rc, out, err = last_entries(m)
            self.assertEqual((rc, err), (0, ''))
            self.assertEqual(out.splitlines(), ['%s  a.txt' % sha(a_new), '%s  b.txt' % sha(b), '%s  sub dir.txt' % sha(b), '%s  fora_do_repo.bin' % ('1' * 64)])
            lp = os.path.join(d, 'last.txt')
            with open(lp, 'w') as f: f.write(out)
            ok = subprocess.run(['sha256sum', '-c', '--ignore-missing', lp], cwd=d, capture_output=True, text=True)
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)                 # a antiga (a_old) nao e verificada; a ausente e ignorada
            with open(os.path.join(d, 'a.txt'), 'wb') as f: f.write(b'mudou')         # sha diferente continua FAILED
            bad = subprocess.run(['sha256sum', '-c', '--ignore-missing', lp], cwd=d, capture_output=True, text=True)
            self.assertNotEqual(bad.returncode, 0); self.assertIn('a.txt: FAILED', bad.stdout)
            with open(m, 'a', encoding='utf-8') as f: f.write('lixo sem sha\n')         # linha nao reconhecida => saida diferente de 0 e aviso
            rc, out, err = last_entries(m); self.assertNotEqual(rc, 0); self.assertIn('LINHA NAO RECONHECIDA', err)
            with open(m, 'w', encoding='utf-8', newline='') as f: f.write('%s  a.txt\r\n%s  b.txt\n' % (sha(a_new), sha(b)))        # commit 13 (T-3a): CRLF => recusado em voz alta
            rc, out, err = last_entries(m); self.assertNotEqual(rc, 0); self.assertIn('LINHA COM CR 1', err); self.assertNotIn('a.txt\r', out)
            with open(m, 'w', encoding='utf-8', newline='') as f: f.write('\r\n%s  b.txt\n' % sha(b))                                       # linha so com CR tambem
            rc, out, err = last_entries(m); self.assertNotEqual(rc, 0); self.assertIn('LINHA COM CR 1', err)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_real_manifest_last_entry_has_zero_failed(self):
        m = os.path.join(ROOT, 'data', 'MANIFEST.sha256')
        rc, out, err = last_entries(m); self.assertEqual((rc, err), (0, ''))
        d = tempfile.mkdtemp(prefix='manifest_last_')
        try:
            lp = os.path.join(d, 'last.txt')
            with open(lp, 'w', encoding='utf-8') as f: f.write(out)
            r = subprocess.run(['sha256sum', '-c', '--ignore-missing', lp], cwd=ROOT, capture_output=True, text=True)
            failed = [l for l in r.stdout.splitlines() if l.endswith('FAILED')]
            self.assertEqual((failed, r.returncode), ([], 0), r.stdout[-2000:] + r.stderr[-500:])
            n_ok = sum(1 for l in r.stdout.splitlines() if l.endswith(': OK'))
            self.assertGreaterEqual(n_ok, 121)          # commit 13 (T-3b/T-4): --ignore-missing esconde caminho trocado; o minimo de OK impede que "0 FAILED" seja so porque nada foi conferido
        finally:
            shutil.rmtree(d, ignore_errors=True)
        self.assertIn('%s  rfi_sources/SOURCES.tsv' % sha(_read_bytes(os.path.join(ROOT, 'rfi_sources', 'SOURCES.tsv'))), out.splitlines())


if __name__ == '__main__':
    unittest.main(verbosity=1)

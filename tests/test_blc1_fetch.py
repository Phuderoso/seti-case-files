#!/usr/bin/env python3
"""Testes de src/blc1_fetch.py com dados SINTETICOS (arquivos .fil falsos, semente 20261209) e um servidor http local em loopback. Nenhum dado de BLC1."""
import hashlib, http.server, json, os, random, shutil, sys, tempfile, threading, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'src'))
import blc1_fetch as B

SEED = 20261209
NCH = 1 << 17                      # canais sinteticos (o real tem 2^25)
FOFF = -3.814697265625e-6          # MHz
FCH1 = B.F_BLC1 + FOFF * -(NCH // 2) * -1  # recalculado abaixo
# centro do arquivo = FCH1 + FOFF*NCH/2 deve ser center_ref; janela centrada em F_BLC1 => ch_c = NCH/2
CENTER = B.F_BLC1
FCH1 = CENTER - FOFF * NCH / 2.0

def make_fil(nint, tstart, rng):
    h = dict(telescope_id=4, machine_id=0, data_type=1, source_name='SYNTH', tstart=tstart, tsamp=16.777216, fch1=FCH1, foff=FOFF, nchans=NCH, nbits=32, nifs=1)
    hb = B.build_sigproc(h)
    data = bytes(rng.getrandbits(8) for _ in range(nint * NCH * 4))
    return hb, hb + data

class Handler(http.server.BaseHTTPRequestHandler):
    files = {}; mode = {'range': True, 'tamper_range': False, 'flaky_second': False, 'tamper_get': False}; hits = {}
    def log_message(self, *a): pass
    def do_HEAD(self):
        f = self.files.get(self.path)
        if f is None: self.send_response(404); self.end_headers(); return
        self.send_response(200); self.send_header('Content-Length', str(len(f))); self.send_header('Accept-Ranges', 'bytes'); self.end_headers()
    def do_GET(self):
        if self.path.startswith('/redir'):
            self.send_response(302); self.send_header('Location', 'http://example.invalid/x'); self.end_headers(); return
        if self.path.startswith('/md5'):
            body = json.dumps(self.files['__md5__']).encode(); self.send_response(200); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body); return
        f = self.files.get(self.path)
        if f is None: self.send_response(404); self.end_headers(); return
        r = self.headers.get('Range')
        if r and self.mode['range']:
            a, b = [int(x) for x in r.split('=')[1].split('-')]; body = bytearray(f[a:b + 1])
            key = (self.path, a); Handler.hits[key] = Handler.hits.get(key, 0) + 1
            if self.mode['tamper_range'] and a == 0 or (self.mode['flaky_second'] and Handler.hits[key] == 2 and a > 1000): body[0] ^= 1
            self.send_response(206); self.send_header('Content-Range', 'bytes %d-%d/%d' % (a, a + len(body) - 1, len(f))); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(bytes(body))
        else:
            body = f
            self.send_response(200); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)

class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler); cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
    @classmethod
    def tearDownClass(cls): cls.srv.shutdown()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(); self.root = self.tmp
        for d in ('data/blc1', 'src', 'runs/blc1'): os.makedirs(os.path.join(self.root, d))
        shutil.copy(os.path.join(HERE, '..', 'src', 'blc1_fetch.py'), os.path.join(self.root, 'src'))
        rng = random.Random(SEED); base = 'http://127.0.0.1:%d' % self.port
        Handler.files = {}; Handler.hits = {}; Handler.mode.update(range=True, tamper_range=False, flaky_second=False, tamper_get=False)
        self.plan = []; self.ref = []; md5 = []
        spec = [('canario_GET_inteiro', 1, '2019-04-29T12:58:19', 'PROXCEN_S'), ('canario_Range', 1, '2019-04-29T14:31:11', 'J1644-4559_S'),
                ('cadenceA', 2, '2019-04-29T13:02:35', 'PROXCEN_S'), ('cadenceA', 2, '2019-04-29T13:34:59', '1421-490_S')]
        for role, nint, ts, tg in spec:
            tstart = 58602 + sum(int(x) * m for x, m in zip(ts[11:].split(':'), (3600, 60, 1))) / 86400.0
            hb, data = make_fil(nint, tstart, rng); path = '/PKSUWL/blc03/PKSUWL/blc03_%s_%s.000.fil' % (tg, ts); Handler.files[path] = data
            wins = '' if role.startswith('canario') else 'W1=%sMHz/65536ch' % B.F_BLC1
            self.plan.append(dict(role=role, target=tg, on_off='ON', utc_start=ts + 'Z', url=base + path, url_status='API_salva', band='blc03', expected_size=len(data), n_int=nint, hdr_len_expected=len(hb),
                                  md5_status='pendente_https', md5_https='', windows=wins, slice_offsets='f', slice_bytes_per_pass=nint * 65536 * 4, api_id='1', notes=''))
            self.ref.append([ts + 'Z', 'blc03', tg, len(data), nint, len(hb), NCH, 32, 1, '3.8147', '16.777', '%.8f' % tstart, 'x', '%.9f' % CENTER, 'x', 's', 's', 'n', 's', '1'])
            md5.append(dict(url=base + path, md5sum=hashlib.md5(data).hexdigest(), size=len(data)))
        Handler.files['__md5__'] = dict(data=md5)
        cols = list(self.plan[0].keys())
        with open(os.path.join(self.root, 'data/blc1/blc1_fetch_plan.tsv'), 'w') as f:
            f.write('# t\n' + '\t'.join(cols) + '\n'); [f.write('\t'.join(str(p[c]) for c in cols) + '\n') for p in self.plan]
        hc = ['utc_start', 'band', 'target', 'size_bytes', 'n_int', 'hdr_len_expected', 'nchans_ref', 'nbits_ref', 'nifs_ref', 'abs_foff_Hz_ref', 'tsamp_s_ref', 'tstart_mjd_ref', 'tstart_ref_source', 'center_freq_MHz_ref', 'center_ref_source', 'fch1_ref', 'foff_sign_ref', 'tsamp_note', 'size_source', 'api_id']
        with open(os.path.join(self.root, 'data/blc1/header_reference.tsv'), 'w') as f:
            f.write('# t\n' + '\t'.join(hc) + '\n'); [f.write('\t'.join(str(x) for x in r) + '\n') for r in self.ref]
        with open(os.path.join(self.root, 'data/blc1/FILES_BLC1.tsv'), 'w') as f:
            f.write('date_utc\ttime_utc\ttarget\tsize_bytes\tn_integrations\tdur_s\tapi_id\tmd5_api\n')
            for p, m in zip(self.plan, md5): f.write('%s\t%s\t%s\t%s\t1\t1\t1\t%s\n' % (p['utc_start'][:10], p['utc_start'][11:19], p['target'], p['expected_size'], m['md5sum']))
        open(os.path.join(self.root, 'PREREG.md'), 'w').write('prereg sintetico\n')
        self.rawdir = os.path.join(self.root, 'raw'); self.logdir = os.path.join(self.root, 'data')
        B.MD5_URLS = {'blc03': base + '/md5'}
    def tearDown(self): shutil.rmtree(self.tmp)

    def notes(self, *lines):
        base = ['reg %s' % B.sha256_file(os.path.join(self.root, p)) for p in ('data/blc1/header_reference.tsv', 'data/blc1/blc1_fetch_plan.tsv', 'src/blc1_fetch.py')]
        base += ['reg ' + hashlib.sha256(open(os.path.join(self.root, 'data/blc1/md5_https/query_blc03.json'), 'rb').read()).hexdigest()] if os.path.exists(os.path.join(self.root, 'data/blc1/md5_https/query_blc03.json')) else []
        open(os.path.join(self.root, 'NOTES.md'), 'w').write('\n'.join(base + list(lines)) + '\n')
    def run_cli(self, *a):
        return B.main(['--root', self.root, '--rawdir', self.rawdir, '--logdir', self.logdir] + list(a))
    def audit_lines(self):
        pre = B.sha256_file(os.path.join(self.root, 'PREREG.md'))
        return ['- 21:30:00 AUDITADO: Elyra Kryptos, 2026-12-09 21:30 PT, PREREG.md sha256 ' + pre, '- 21:31:00 AUDITADO: Elyra Voynich, 2026-12-09 21:31 PT, PREREG.md sha256 ' + pre]

    # ----- unidades
    def test_sigproc_roundtrip(self):
        h = dict(telescope_id=4, source_name='X', tstart=58602.5, tsamp=16.77, fch1=1087.9, foff=-3.8e-6, nchans=NCH, nbits=32, nifs=1)
        b = B.build_sigproc(h); g, n = B.parse_sigproc(b + b'\x00' * 100)
        self.assertEqual(n, len(b)); self.assertEqual(g['nchans'], NCH); self.assertAlmostEqual(g['fch1'], 1087.9)
        with self.assertRaises(ValueError): B.parse_sigproc(b[:-3])
    def test_window_offsets(self):
        h = dict(nchans=NCH, nbits=32, nifs=1, fch1=FCH1, foff=FOFF)
        w = B.window_offsets(h, 306, B.F_BLC1, 65536)
        self.assertEqual(w['status'], 'ok'); self.assertEqual(w['ch_c'], NCH // 2); self.assertEqual(w['first'], 306 + (NCH // 2 - 32768) * 4); self.assertEqual(w['stride'], NCH * 4)
        self.assertEqual(B.window_offsets(h, 306, FCH1 + 10 * abs(FOFF), 65536)['status'], 'indeterminado_borda')
    def test_gate(self):
        self.notes('AUDITADO: Elyra Voynich, so 9c')
        ok, why = B.audit_gate(self.root); self.assertFalse(ok)
        self.notes(self.audit_lines()[0]); self.assertFalse(B.audit_gate(self.root)[0])
        self.notes(*self.audit_lines()); self.assertTrue(B.audit_gate(self.root)[0])
        open(os.path.join(self.root, 'PREREG.md'), 'a').write('mais texto (9e)\n')      # PREREG mudou: os registros antigos nao valem mais
        self.assertFalse(B.audit_gate(self.root)[0])
    def test_spectral_needs_flag_and_gate(self):
        self.notes(*self.audit_lines())
        self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r'), 3)          # sem --audited
        self.notes(); self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r', '--audited'), 3)   # sem AUDITADO
    def test_dry_run_no_network_no_write(self):
        before = sorted(os.listdir(self.root)); self.assertEqual(self.run_cli('--dry-run'), 0); self.assertEqual(sorted(os.listdir(self.root)), before)

    # ----- md5
    def test_md5_https_required(self):
        B.MD5_URLS = {'blc03': 'http://example.invalid/md5'}
        self.assertEqual(self.run_cli('--phase', 'md5'), 3)
    def test_md5_redirect_stops(self):
        B.MD5_URLS = {'blc03': 'http://127.0.0.1:%d/redir' % self.port}
        self.assertEqual(self.run_cli('--phase', 'md5'), 3)
        self.assertFalse(os.path.exists(os.path.join(self.root, 'data/blc1/md5_https/query_blc03.json')))
    def test_md5_ok_and_divergence(self):
        self.assertEqual(self.run_cli('--phase', 'md5'), 0)
        self.assertTrue(os.path.exists(os.path.join(self.root, 'data/blc1/md5_https/query_blc03.json.sha256')))
        Handler.files['__md5__']['data'][0]['md5sum'] = '0' * 32          # diverge do md5_api
        self.assertEqual(self.run_cli('--phase', 'md5'), 3)

    # ----- fluxo completo
    def pipeline_ready(self):
        self.assertEqual(self.run_cli('--phase', 'md5'), 0)
        self.notes(*self.audit_lines())

    def test_phase1_canary_phase2(self):
        self.pipeline_ready()
        self.assertEqual(self.run_cli('--phase', 'phase1'), 0)
        rep = open(os.path.join(self.root, 'runs/blc1/phase1_report.tsv')).read(); self.assertIn('parada: nao', rep); self.assertIn('W1:65536,32768,', rep)
        self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'rota-a', '--audited'), 3)       # sem canario
        self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'rota-a', '--audited'), 0)
        c = json.load(open(os.path.join(self.root, 'runs/blc1/canary.json'))); self.assertTrue(c['ok'])
        rr = [x for x in c['results'] if x['mode'] == 'range'][0]; self.assertEqual(rr['requests'], -(-rr['bytes'] // B.CHUNK))
        self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'outra-rota', '--audited'), 3)   # rota diferente
        self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'rota-a', '--audited'), 0)
        logs = [f for f in os.listdir(self.logdir) if f.startswith('raw_buffers_blc1_blc03_PROXCEN')]; self.assertTrue(logs)
        self.assertEqual(self.run_cli('--phase', 'verify'), 0)
        some = [os.path.join(dp, f) for dp, _, fs in os.walk(self.rawdir) for f in fs if f.startswith('int_')][0]
        open(some, 'ab').write(b'x'); self.assertEqual(self.run_cli('--phase', 'verify'), 3)               # corrupcao na transferencia
        open(some, 'wb').close()
        self.assertEqual(self.run_cli('--phase', 'purge'), 3)                                              # sem --reduction-done
        nlogs = len(os.listdir(self.logdir)); self.assertEqual(self.run_cli('--phase', 'purge', '--reduction-done'), 0)
        self.assertEqual(len(os.listdir(self.logdir)), nlogs)                                              # logs preservados
        self.assertFalse([f for dp, _, fs in os.walk(self.rawdir) for f in fs if f.startswith('int_')])
    def test_canary_stale(self):
        self.pipeline_ready(); self.assertEqual(self.run_cli('--phase', 'phase1'), 0)
        self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r', '--audited'), 0)
        p = os.path.join(self.root, 'runs/blc1/canary.json'); c = json.load(open(p)); c['utc'] = '2026-12-01T00:00:00+00:00'; json.dump(c, open(p, 'w'))
        self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited'), 3)
    def test_canary_tampered_range_stops(self):
        self.pipeline_ready(); Handler.mode['tamper_range'] = True
        self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r', '--audited'), 3)
        c = json.load(open(os.path.join(self.root, 'runs/blc1/canary.json'))); self.assertFalse(c['ok'])
    def test_no_range_support_stops(self):
        self.pipeline_ready(); Handler.mode['range'] = False
        self.assertEqual(self.run_cli('--phase', 'phase1'), 3)
        self.assertIn('parada:', open(os.path.join(self.root, 'runs/blc1/phase1_report.tsv')).readline())
    def test_phase1_header_mismatch_stops(self):
        self.pipeline_ready()
        ref = os.path.join(self.root, 'data/blc1/header_reference.tsv'); t = open(ref).read().replace('\t32\t1\t3.8147', '\t16\t1\t3.8147', 1); open(ref, 'w').write(t)
        self.notes(*self.audit_lines())
        self.assertEqual(self.run_cli('--phase', 'phase1'), 3)
    def test_unregistered_files_stop_phase1(self):
        self.assertEqual(self.run_cli('--phase', 'md5'), 0); open(os.path.join(self.root, 'NOTES.md'), 'w').write('nada registrado\n')
        self.assertEqual(self.run_cli('--phase', 'phase1'), 3)
    def test_phase2_second_read_differs_stops(self):
        self.pipeline_ready(); self.assertEqual(self.run_cli('--phase', 'phase1'), 0)
        self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r', '--audited'), 0)
        Handler.mode['flaky_second'] = True; Handler.hits = {}
        self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited'), 3)
    def test_disk_guard(self):
        self.pipeline_ready(); self.assertEqual(self.run_cli('--phase', 'phase1'), 0)
        self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r', '--audited'), 0)
        old = B.free_gb; B.free_gb = lambda p: 3.0
        try: self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited'), 3)
        finally: B.free_gb = old

if __name__ == '__main__':
    unittest.main(verbosity=1)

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
    protocol_version = 'HTTP/1.1'
    files = {}; mode = {'bad_content_range': False, 'range': True, 'tamper_range': False, 'flaky_second': False, 'tamper_get': False, 'lie_cl': 0, 'ignore_range_for': None}; hits = {}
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
        if r and self.mode['range'] and self.path != self.mode['ignore_range_for']:
            a, b = [int(x) for x in r.split('=')[1].split('-')]; body = bytearray(f[a:b + 1])
            key = (self.path, a); Handler.hits[key] = Handler.hits.get(key, 0) + 1
            if self.mode['tamper_range'] and a == 0 or (self.mode['flaky_second'] and Handler.hits[key] == 2 and a > 1000): body[0] ^= 1
            self.send_response(206); self.send_header('Content-Range', ('bytes %d-%d/%d' % (a, a + len(body), len(f))) if Handler.mode.get('bad_content_range') else ('bytes %d-%d/%d' % (a, a + len(body) - 1, len(f)))); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(bytes(body))
        else:
            body = f
            self.send_response(200); self.send_header('Content-Length', str(len(body) + self.mode['lie_cl'])); self.end_headers(); self.wfile.write(body)

class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._saved_canary = {k: dict(v) for k, v in B.CANARY_FIXED.items()}
        for role, nint in (('canario_GET_inteiro', 1), ('canario_Range', 1)):
            hb, data = make_fil(nint, 58602.5, random.Random(SEED)); B.CANARY_FIXED[role]['size'] = len(data)
        cls.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler); cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); B.CANARY_FIXED.clear(); B.CANARY_FIXED.update(cls._saved_canary)

    def setUp(self):
        self.tmp = tempfile.mkdtemp(); self.root = self.tmp
        for d in ('data/blc1', 'src', 'runs/blc1'): os.makedirs(os.path.join(self.root, d))
        shutil.copy(os.path.join(HERE, '..', 'src', 'blc1_fetch.py'), os.path.join(self.root, 'src'))
        rng = random.Random(SEED); base = 'http://127.0.0.1:%d' % self.port
        Handler.files = {}; Handler.hits = {}; Handler.mode.update(range=True, tamper_range=False, flaky_second=False, tamper_get=False, lie_cl=0, ignore_range_for=None)
        self.plan = []; self.ref = []; md5 = []
        spec = [('canario_GET_inteiro', 1, '2019-04-29T12:58:19', 'PROXCEN_S'), ('canario_Range', 1, '2019-04-29T14:31:11', 'J1644-4559_S'),
                ('cadenceA', 2, '2019-04-29T13:02:35', 'PROXCEN_S'), ('cadenceA', 2, '2019-04-29T13:34:59', '1421-490_S')]
        for role, nint, ts, tg in spec:
            tstart = 58602 + sum(int(x) * m for x, m in zip(ts[11:].split(':'), (3600, 60, 1))) / 86400.0
            hb, data = make_fil(nint, tstart, rng); path = '/PKSUWL/blc03/PKSUWL/blc03_%s_%s.000.fil' % (tg, ts); Handler.files[path] = data
            wins = '' if role.startswith('canario') else 'W1=%sMHz/65536ch' % B.F_BLC1
            self.plan.append(dict(role=role, target=tg, on_off='ON', utc_start=ts + 'Z', url=base + path, url_status='API_salva', band='blc03', expected_size=len(data), n_int=nint, hdr_len_expected=len(hb),
                                  md5_status='pendente_https', md5_https='', windows=wins, slice_offsets='f', slice_bytes_per_pass=nint * 65536 * 4, api_id={'canario_GET_inteiro': '822710', 'canario_Range': '822677'}.get(role, '1'), notes=''))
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
        self.md5s = md5
    def tearDown(self): shutil.rmtree(self.tmp)

    def notes(self, *lines):
        base = ['reg %s' % B.sha256_file(os.path.join(self.root, p)) for p in ('data/blc1/header_reference.tsv', 'data/blc1/blc1_fetch_plan.tsv', 'src/blc1_fetch.py')]
        for label in ('mac', 'box'):
            q = os.path.join(self.root, 'data/blc1/md5_9e', label, 'query_blc03.json')
            if os.path.exists(q): base.append('reg ' + hashlib.sha256(open(q, 'rb').read()).hexdigest())
        open(os.path.join(self.root, 'NOTES.md'), 'w').write('\n'.join(base + list(lines)) + '\n')
    def run_cli(self, *a):
        return B.main(['--root', self.root, '--rawdir', self.rawdir, '--logdir', self.logdir] + list(a))
    def audit_lines(self):
        pre = B.sha256_file(os.path.join(self.root, 'PREREG.md'))
        return ['- 21:30:00 AUDITADO: Elyra Kryptos, 2026-12-09 21:30 PT, PREREG.md sha256 ' + pre, '- 21:31:00 AUDITADO: Elyra Voynich, 2026-12-09 21:31 PT, PREREG.md sha256 ' + pre]

    # ----- unidades
    def write_sources(self, box_md5=None, box_drop=(), mac_drop=(), commit2=None):
        """grava respostas brutas sinteticas em mac/ e box/; box_md5: {url: md5} para adulterar; commit2: {url: md5} para o FILES_BLC1."""
        for label, drop in (('mac', mac_drop), ('box', box_drop)):
            d = os.path.join(self.root, 'data/blc1/md5_9e', label); os.makedirs(d, exist_ok=True)
            data = []
            for p_, m in zip(self.plan, self.md5s):
                if p_['url'] in drop: continue
                e = dict(url=p_['url'], md5sum=m['md5sum'], size=int(p_['expected_size']))
                if label == 'box' and box_md5 and p_['url'] in box_md5: e['md5sum'] = box_md5[p_['url']]
                data.append(e)
            json.dump(dict(data=data), open(os.path.join(d, 'query_blc03.json'), 'w'))
        if commit2 is not None:
            with open(os.path.join(self.root, 'data/blc1/FILES_BLC1.tsv'), 'w') as f:
                f.write('date_utc\ttime_utc\ttarget\tsize_bytes\tn_integrations\tdur_s\tapi_id\tmd5_api\n')
                for p_, m in zip(self.plan, self.md5s):
                    f.write('%s\t%s\t%s\t%s\t1\t1\t1\t%s\n' % (p_['utc_start'][:10], p_['utc_start'][11:19], p_['target'], p_['expected_size'], commit2.get(p_['url'], m['md5sum'])))
    def table(self):
        return {r['stem']: r for r in B.read_tsv(os.path.join(self.root, 'runs/blc1/md5_reconcile.tsv'))}

    def pipeline_ready(self):
        self.write_sources()
        self.assertEqual(self.run_cli('--phase', 'md5'), 0)
        self.notes(*self.audit_lines())

class T(_Base):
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

    # ----- md5 (Adendo 9e): reconciliacao offline
    def test_md5_three_sources_agree(self):
        self.write_sources()
        self.assertEqual(self.run_cli('--phase', 'md5'), 0)
        t = self.table(); self.assertEqual(len(t), 4)
        self.assertTrue(all(r['status'] == 'aceito_3_fontes' for r in t.values()), t)
    def test_md5_box_diverges_parar(self):
        u = self.plan[0]['url']; self.write_sources(box_md5={u: '0' * 32})
        self.assertEqual(self.run_cli('--phase', 'md5'), 3)
    def test_md5_commit2_diverges_parar(self):
        u = self.plan[0]['url']; self.write_sources(commit2={u: '1' * 32})
        self.assertEqual(self.run_cli('--phase', 'md5'), 3)
    def test_md5_missing_source_parar(self):
        u = self.plan[1]['url']; self.write_sources(box_drop=(u,))
        self.assertEqual(self.run_cli('--phase', 'md5'), 3)
        shutil.rmtree(os.path.join(self.root, 'data/blc1/md5_9e/box'))
        self.assertEqual(self.run_cli('--phase', 'md5'), 3)
    def test_md5_no_commit2_entry_flagged(self):
        u = self.plan[2]['url']; self.write_sources(commit2={u: '-'})
        self.assertEqual(self.run_cli('--phase', 'md5'), 0)
        st = [r['status'] for r in self.table().values()]
        self.assertIn('aceito_2_fontes_sem_md5_api_commit2', st)

    # ----- fluxo completo
    def test_phase1_canary_phase2(self):
        self.pipeline_ready()
        self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 0)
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
        self.pipeline_ready(); self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 0)
        self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r', '--audited'), 0)
        p = os.path.join(self.root, 'runs/blc1/canary.json'); c = json.load(open(p)); c['utc'] = '2026-12-01T00:00:00+00:00'; json.dump(c, open(p, 'w'))
        self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited'), 3)
    def test_canary_tampered_range_stops(self):
        self.pipeline_ready(); Handler.mode['tamper_range'] = True
        self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r', '--audited'), 3)
        c = json.load(open(os.path.join(self.root, 'runs/blc1/canary.json'))); self.assertFalse(c['ok'])
    def test_no_range_support_stops(self):
        self.pipeline_ready(); Handler.mode['range'] = False
        self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 3)
        self.assertIn('parada:', open(os.path.join(self.root, 'runs/blc1/phase1_report.tsv')).readline())
    def test_phase1_header_mismatch_stops(self):
        self.pipeline_ready()
        ref = os.path.join(self.root, 'data/blc1/header_reference.tsv'); t = open(ref).read().replace('\t32\t1\t3.8147', '\t16\t1\t3.8147', 1); open(ref, 'w').write(t)
        self.notes(*self.audit_lines())
        self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 3)
    def test_unregistered_files_stop_phase1(self):
        self.write_sources(); self.assertEqual(self.run_cli('--phase', 'md5'), 0); open(os.path.join(self.root, 'NOTES.md'), 'w').write('nada registrado\n')
        self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 3)
        self.assertEqual(self.run_cli('--phase', 'phase1'), 3)                                              # 9e.5: sem --audited
        self.notes(*self.audit_lines()[:1]); self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 3)   # so uma auditora
    def test_phase2_second_read_differs_stops(self):
        self.pipeline_ready(); self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 0)
        self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r', '--audited'), 0)
        Handler.mode['flaky_second'] = True; Handler.hits = {}
        self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited'), 3)
    def test_disk_guard(self):
        self.pipeline_ready(); self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 0)
        self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r', '--audited'), 0)
        old = B.free_gb; B.free_gb = lambda p: 3.0
        try: self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited'), 3)
        finally: B.free_gb = old

class TComp(_Base):
    """Companheiros blc01/blc02 (9e.2, 9e.4) e portao da fase 1 (9e.5), com plano/referencia sinteticos."""
    def setUp(self):
        T.setUp(self)
        base = 'http://127.0.0.1:%d' % self.port
        rng = random.Random(SEED + 1)
        self.comp = []
        spec = [('companheiro_blc01', 'blc01', 'API_salva', '2019-04-29T13:02:35', 'PROXCEN_S'),
                ('companheiro_blc01', 'blc01', 'NAO_CONFIRMADA_na_API(9e.4: condicional)', '2019-04-29T13:34:59', '1421-490_S')]
        for role, band, ustat, ts, tg in spec:
            tstart = 58602 + sum(int(x) * m for x, m in zip(ts[11:].split(':'), (3600, 60, 1))) / 86400.0
            hb, data = make_fil(1, tstart, rng); path = '/PKSUWL/%s/PKSUWL/%s_%s_%s.000.fil' % (band, band, tg, ts); Handler.files[path] = data
            row = dict(self.plan[0]); row.update(role=role, target=tg, utc_start=ts + 'Z', url=base + path, url_status=ustat, band=band, expected_size='' if ustat.startswith('NAO') else len(data),
                                                 n_int='' if ustat.startswith('NAO') else 1, hdr_len_expected='' if ustat.startswith('NAO') else len(hb), windows='WC=712MHz/16384ch')
            self.plan.append(row); self.comp.append(row)
            self.ref.append([ts + 'Z', band, tg, row['expected_size'], row['n_int'], row['hdr_len_expected'], NCH, 32, 1, '3.8147', '16.777', '%.8f' % tstart, 'x', '768.0', 'x', 's', 's', 'n', 's', '1'])
        cols = list(self.plan[0].keys())
        with open(os.path.join(self.root, 'data/blc1/blc1_fetch_plan.tsv'), 'w') as f:
            f.write('# t\n' + '\t'.join(cols) + '\n'); [f.write('\t'.join(str(p[c]) for c in cols) + '\n') for p in self.plan]
        hc = ['utc_start', 'band', 'target', 'size_bytes', 'n_int', 'hdr_len_expected', 'nchans_ref', 'nbits_ref', 'nifs_ref', 'abs_foff_Hz_ref', 'tsamp_s_ref', 'tstart_mjd_ref', 'tstart_ref_source', 'center_freq_MHz_ref', 'center_ref_source', 'fch1_ref', 'foff_sign_ref', 'tsamp_note', 'size_source', 'api_id']
        with open(os.path.join(self.root, 'data/blc1/header_reference.tsv'), 'w') as f:
            f.write('# t\n' + '\t'.join(hc) + '\n'); [f.write('\t'.join(str(x) for x in r) + '\n') for r in self.ref]

    def write_comp_sources(self, include_off=False, nomd5=False, diverge=False):
        for label in ('mac', 'box'):
            d = os.path.join(self.root, 'data/blc1/md5_9e', label); os.makedirs(d, exist_ok=True)
            data = []
            for c in self.comp:
                if c['url_status'].startswith('NAO') and not include_off: continue
                b = Handler.files['/' + c['url'].split('/', 3)[3]]
                e = dict(url=c['url'], md5sum=hashlib.md5(b).hexdigest(), size=len(b))
                if nomd5: e['md5sum'] = ''
                if diverge and label == 'box': e['md5sum'] = '2' * 32
                data.append(e)
            json.dump(dict(data=data), open(os.path.join(d, 'query_blc01.json'), 'w'))

    def test_companion_two_sources_ok_and_conditional_off_pending(self):
        self.write_sources(); self.write_comp_sources(include_off=False)
        self.assertEqual(self.run_cli('--phase', 'md5'), 0)
        t = self.table()
        self.assertEqual(t[B.stem_of(self.comp[0])]['status'], 'aceito_2_fontes')
        self.assertEqual(t[B.stem_of(self.comp[0])]['integrity_label'], 'integridade em 2 fontes')
        self.assertEqual(t[B.stem_of(self.comp[1])]['status'], 'retirado_do_plano_9e4')
    def test_companion_conditional_off_included_when_listed_with_md5(self):
        self.write_sources(); self.write_comp_sources(include_off=True)
        self.assertEqual(self.run_cli('--phase', 'md5'), 0)
        self.assertEqual(self.table()[B.stem_of(self.comp[1])]['status'], 'incluido_apos_consulta_9e4')
    def test_companion_no_md5_is_indeterminate(self):
        self.write_sources(); self.write_comp_sources(nomd5=True)
        self.assertEqual(self.run_cli('--phase', 'md5'), 0)
        self.assertEqual(self.table()[B.stem_of(self.comp[0])]['status'], 'indeterminado_7c_prime')
    def test_companion_divergence_parar(self):
        self.write_sources(); self.write_comp_sources(diverge=True)
        self.assertEqual(self.run_cli('--phase', 'md5'), 3)
    def test_phase1_locked_without_audited(self):
        self.write_sources(); self.assertEqual(self.run_cli('--phase', 'md5'), 0)
        self.notes(*self.audit_lines())
        self.assertEqual(self.run_cli('--phase', 'phase1'), 3)
        self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 0)


class T9e(_Base):
    """Testes do Adendo 9e: excecao B (canario GET responde 200), Q3 (verify), Q5 (opcoes), Q1 (header_reference x respostas brutas)."""
    def _canary_url(self, role):
        return [p for p in self.plan if p['role'] == role][0]['url']

    def test_get_canary_200_allowed(self):
        self.pipeline_ready()
        self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r', '--audited'), 0)

    def test_get_canary_content_length_mismatch_stops(self):
        self.pipeline_ready(); Handler.mode['lie_cl'] = 5
        self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r', '--audited'), 3)

    def test_q4_range_200_body_not_read(self):
        """Q4: servidor que ignora Range e responde 200 com o arquivo inteiro: PARAR antes de ler o corpo."""
        import socket
        url = [p for p in self.plan if p['role'] == 'cadenceA'][0]['url']
        path = url.split('127.0.0.1:%d' % self.port)[1]
        Handler.mode['ignore_range_for'] = path
        full = len(Handler.files[path]); self.assertGreater(full, 4096)
        net = B.Net(pause=0)
        with self.assertRaises(B.Parar) as cm:
            net.range_get(url, 0, 4095)
        self.assertIn('corpo NAO lido', str(cm.exception))
        # o cliente fechou sem drenar o corpo: o servidor ve a conexao cair (nao ha leitura completa do arquivo)

    def test_q4_range_body_longer_than_requested_stops(self):
        url = [p for p in self.plan if p['role'] == 'cadenceA'][0]['url']
        net = B.Net(pause=0)
        body, total = net.range_get(url, 0, 4095)               # 206 correto
        self.assertEqual(len(body), 4096)
        Handler.mode['bad_content_range'] = True
        try:
            with self.assertRaises(B.Parar) as cm:
                net.range_get(url, 0, 4095)
            self.assertIn('corpo NAO lido', str(cm.exception))
        finally:
            Handler.mode['bad_content_range'] = False

    def test_range_canary_returning_200_stops(self):
        self.pipeline_ready()
        Handler.mode['ignore_range_for'] = self._canary_url('canario_Range').split('127.0.0.1:%d' % self.port)[1]
        self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r', '--audited'), 3)

    def test_canary_ids_fixed(self):
        plan = B.load_plan(self.root)
        B.check_canaries_fixed(plan)
        p = os.path.join(self.root, 'data/blc1/blc1_fetch_plan.tsv')
        txt = open(p).read().replace('\t822710\t', '\t999999\t'); open(p, 'w').write(txt)
        with self.assertRaises(B.Parar): B.check_canaries_fixed(B.load_plan(self.root))

    def test_verify_missing_listed_file_stops(self):
        self.pipeline_ready(); self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 0)
        self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r', '--audited'), 0)
        self.assertEqual(self.run_cli('--phase', 'verify'), 0)
        can = [os.path.join(dp, f) for dp, _, fs in os.walk(self.rawdir) for f in fs if f.endswith('.fil') and 'J1644' in f]
        self.assertTrue(can); os.remove(can[0])
        self.assertEqual(self.run_cli('--phase', 'verify'), 3)                       # Q3: ausencia = PARAR

    def test_verify_chunk_sha_checked(self):
        self.pipeline_ready(); self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r', '--audited'), 0)
        self.assertEqual(self.run_cli('--phase', 'verify'), 0)
        logs = [os.path.join(self.logdir, f) for f in os.listdir(self.logdir) if 'canary' in f and 'J1644' in f]
        self.assertTrue(logs)
        lines = open(logs[0]).read().splitlines()
        idx = [i for i, l in enumerate(lines) if 'chunk_' in l][0]
        t_ = lines[idx].split(); t_[0] = '0' * 64; lines[idx] = '  '.join(t_); open(logs[0], 'w').write('\n'.join(lines) + '\n')
        self.assertEqual(self.run_cli('--phase', 'verify'), 3)                       # sha por requisicao diverge

    def test_operator_options_q5(self):
        self.assertEqual(self.run_cli('--dry-run', '--only', 'nao_existe'), 3)
        self.assertEqual(self.run_cli('--dry-run', '--only', 'cadenceA'), 0)
        self.assertEqual(self.run_cli('--dry-run', '--route-label', 'rota com espaco'), 3)

    def _register_raw(self):
        extra = []
        for label in ('mac', 'box'):
            q = os.path.join(self.root, 'data/blc1/md5_9e', label, 'query_blc03.json')
            extra.append('raw ' + hashlib.sha256(open(q, 'rb').read()).hexdigest())
        self.notes(*self.audit_lines(), *extra)

    def test_q1_header_reference_agrees(self):
        self.pipeline_ready(); self._register_raw()
        self.assertEqual(B.recheck_header_reference(self.root), set())

    def test_q1_header_reference_size_diverges_stops(self):
        self.pipeline_ready()
        for label in ('mac', 'box'):
            q = os.path.join(self.root, 'data/blc1/md5_9e', label, 'query_blc03.json'); js = json.load(open(q))
            for e in js['data']: e['size'] = int(e['size']) + 4
            json.dump(js, open(q, 'w'))
        self._register_raw()
        with self.assertRaises(B.Parar): B.recheck_header_reference(self.root)

    def test_q1_raw_sha_not_registered_stops(self):
        self.pipeline_ready()
        open(os.path.join(self.root, 'NOTES.md'), 'w').write('\n'.join(self.audit_lines()) + '\n')   # sem os shas das respostas brutas
        with self.assertRaises(B.Parar): B.recheck_header_reference(self.root)

    def test_q1_missing_row_unverifiable(self):
        self.pipeline_ready()
        for label in ('mac', 'box'):
            q = os.path.join(self.root, 'data/blc1/md5_9e', label, 'query_blc03.json'); js = json.load(open(q))
            js['data'] = js['data'][1:]; json.dump(js, open(q, 'w'))
        self._register_raw()
        un = B.recheck_header_reference(self.root)
        self.assertEqual(len(un), 1)

    def test_operator_flags_reach_integrity_log(self):
        """Decisoes pos-auditoria do commit 4 (f): a linha 'opcoes do operador' (phase, --only, --limit-files, --route-label, marca EXPLORATORIA)
        vai tambem para o log de integridade so de acrescimo <logdir>/blc1_operator_options.log; --dry-run nao escreve."""
        logp = os.path.join(self.logdir, B.OPERATOR_LOG)
        self.assertFalse(B.OPERATOR_LOG.startswith('raw_buffers_blc1_'))          # verify/purge nao leem este log
        self.assertEqual(self.run_cli('--dry-run', '--only', 'cadenceA'), 0)
        self.assertFalse(os.path.exists(logp))                                   # dry-run: nenhum arquivo escrito
        self.run_cli('--phase', 'md5')                                           # offline; resultado (PARAR ou nao) nao importa aqui
        self.assertTrue(os.path.exists(logp))
        l1 = open(logp, encoding='utf-8').read().splitlines(); self.assertEqual(len(l1), 1)
        self.assertIn('opcoes do operador: phase=md5 only=todos limit_files=sem limite route_label=', l1[0])
        self.assertNotIn('EXPLORATORIA', l1[0])
        self.run_cli('--phase', 'md5', '--only', 'cadenceA', '--limit-files', '1', '--route-label', 'rota-teste')
        l2 = open(logp, encoding='utf-8').read().splitlines()
        self.assertEqual(len(l2), 2); self.assertEqual(l2[0], l1[0])               # so acrescimo: a linha anterior fica intacta
        self.assertIn("phase=md5 only=cadenceA limit_files=1 route_label='rota-teste'", l2[1])
        self.assertIn('EXECUCAO EXPLORATORIA', l2[1])
        self.assertRegex(l2[1], r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z  opcoes do operador: ')
        self.assertEqual(self.run_cli('--phase', 'md5', '--only', 'nao_existe'), 3)   # opcao invalida: PARAR antes, nada acrescentado
        self.assertEqual(len(open(logp, encoding='utf-8').read().splitlines()), 2)

if __name__ == '__main__':
    unittest.main(verbosity=1)

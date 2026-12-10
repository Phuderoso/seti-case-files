#!/usr/bin/env python3
"""Testes de src/blc1_fetch.py com dados SINTETICOS (arquivos .fil falsos, semente 20261209) e um servidor http local em loopback. Nenhum dado de BLC1."""
import datetime, hashlib, http.server, json, os, random, re, shutil, ssl, sys, tempfile, threading, unittest
from unittest import mock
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
        base.append('%s: sha256=%s' % (B.FETCH_CURRENT_TAG, B.sha256_file(B.__file__)))      # commit 12: o portao so aceita o sha ATUAL do script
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

    def test_canary_reassembled_by_range_md5_ok(self):
        """commit 12 (Adendo 9f): os dois canarios sao remontados INTEIROS por Range e o md5 confere; canary.json com method=range e o id do adendo."""
        self.pipeline_ready()
        self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r', '--audited'), 0)
        c = json.load(open(os.path.join(self.root, 'runs/blc1/canary.json')))
        self.assertTrue(c['ok']); self.assertEqual((c['method'], c['deviation_id']), ('range', B.DEVIATION_ID))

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

# ---------------------------------------------------------------- commit 12: camada HTTP SIMULADA (nenhum socket), canario so por Range, falha fechada
class FakeResp(object):
    def __init__(self, server, status, headers, body):
        self.server = server; self.status = status; self._h = headers; self._body = memoryview(body); self._pos = 0
    def getheaders(self): return list(self._h.items())
    def read(self, n=None):
        n = len(self._body) - self._pos if n is None else min(n, len(self._body) - self._pos)
        out = bytes(self._body[self._pos:self._pos + n]); self._pos += n; self.server.body_bytes_read += len(out); return out

class FakeConn(object):
    def __init__(self, server): self.server = server; self.req = None
    def request(self, method, path, headers=None): self.req = (method, path, dict(headers or {})); self.server.calls.append(self.req)
    def getresponse(self): return self.server.respond(*self.req)
    def close(self): pass

class FakeServer(object):
    """serve os arquivos sinteticos de Handler.files em memoria. ignore_range: caminhos que respondem 200 com o arquivo inteiro (ignore_after=(caminho, n): so a partir do
    n-esimo bloco); second_differs: a 2a leitura da mesma faixa vem com 1 byte trocado; overlong: 206 correto no cabecalho mas corpo bem maior (sem Content-Length);
    tamper: caminhos cujo byte 5 vem trocado em TODA leitura (leituras consistentes, so o md5 pega); bad_cr: 'end' | 'total' | 'start' (Content-Range errado);
    lie_cl: soma ao Content-Length do 206."""
    def __init__(self, ignore_range=(), second_differs=(), overlong=False, tamper=(), bad_cr=None, ignore_after=None, lie_cl=0):
        self.calls = []; self.body_bytes_read = 0; self.ignore_range = set(ignore_range); self.second_differs = set(second_differs); self.overlong = overlong; self.seen = {}
        self.tamper = set(tamper); self.bad_cr = bad_cr; self.ignore_after = ignore_after; self.lie_cl = lie_cl; self.nrange = {}
    def conn(self, url):
        import urllib.parse
        pr = urllib.parse.urlsplit(url); return FakeConn(self), pr.path
    def respond(self, method, path, headers):
        f = Handler.files.get(path)
        if f is None: return FakeResp(self, 404, {}, b'')
        if method == 'HEAD': return FakeResp(self, 200, {'Content-Length': str(len(f)), 'Accept-Ranges': 'bytes'}, b'')
        rng = headers.get('Range'); self.nrange[path] = self.nrange.get(path, 0) + (1 if rng else 0)
        late = self.ignore_after is not None and path == self.ignore_after[0] and self.nrange[path] > self.ignore_after[1]
        if not rng or path in self.ignore_range or late: return FakeResp(self, 200, {'Content-Length': str(len(f))}, f)
        a, b = [int(x) for x in rng.split('=')[1].split('-')]; body = bytearray(f[a:b + 1]); key = (path, a, b); self.seen[key] = self.seen.get(key, 0) + 1
        if path in self.second_differs and self.seen[key] == 2: body[0] ^= 1
        if path in self.tamper and a <= 5 <= b: body[5 - a] ^= 1
        ea, eb, tot = a, a + len(body) - 1, len(f)
        if self.bad_cr == 'end': eb += 1
        elif self.bad_cr == 'total': tot += 1
        elif self.bad_cr == 'start': ea += 1
        h = {'Content-Range': 'bytes %d-%d/%d' % (ea, eb, tot)}
        if self.overlong: return FakeResp(self, 206, h, bytes(body) + b'\0' * (1 << 20))
        h['Content-Length'] = str(len(body) + self.lie_cl); return FakeResp(self, 206, h, bytes(body))

class T12(_Base):
    """Commit 12: canario so por Range, nenhum GET sem Range, check_disk nos dois discos, portao do sha atual do script. Camada HTTP simulada: nenhum socket."""
    def patched(self, srv):
        return mock.patch.object(B.Net, '_conn', lambda net, u: srv.conn(u))
    def raw_bytes(self):
        return sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(self.rawdir) for f in fs) if os.path.isdir(self.rawdir) else 0
    def ready_fake(self, srv):
        self.pipeline_ready()
        with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 0)
    def url_path(self, role): return self._canary_url(role).split('127.0.0.1:%d' % self.port)[1]
    def _canary_url(self, role): return [p for p in self.plan if p['role'] == role][0]['url']

    def test_no_get_without_range_and_head_only(self):
        url = self.plan[2]['url']; net = B.Net(pause=0)
        self.assertFalse(hasattr(B.Net, 'stream_get'))
        def boom(*a, **k): raise AssertionError('abriu conexao')
        with mock.patch.object(B.Net, '_conn', boom):
            for args in (('GET', url), ('GET', url, (0, 9)), ('POST', url), ('PUT', url), ('HEAD', url, (0, 9))):
                with self.assertRaises(B.Parar, msg=str(args)): net.request(*args)
            for a, b in ((0, B.MAX_RANGE_BYTES), (5, 4), (-1, 10)):
                with self.assertRaises(B.Parar, msg=str((a, b))): net.range_get(url, a, b)       # faixa grande demais ou invalida: PARAR antes de conectar
        src = open(B.__file__, encoding='utf-8').read()
        for bad in ('urlopen', 'stream_get', 'urlretrieve'): self.assertNotIn(bad, src)
        gets = [l for l in src.splitlines() if ".request('GET'" in l]                              # o unico GET do script leva Range no proprio cabecalho
        self.assertEqual(len(gets), 1); self.assertIn("'Range'", gets[0])

    def md5_of(self, role): return hashlib.md5(Handler.files[self.url_path(role)]).hexdigest()
    def canary_leftovers(self):
        return [f for dp, _, fs in os.walk(self.rawdir) for f in fs if f.endswith('.fil') or f.endswith('.partial')]
    def canary_logs(self): return [f for f in os.listdir(self.logdir) if f.startswith('raw_buffers_blc1_canary')]

    def test_pipeline_every_get_has_range_and_is_small(self):
        srv = FakeServer(); self.ready_fake(srv)
        with self.patched(srv):
            self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r', '--audited'), 0)
            self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited'), 0)
        self.assertEqual(Handler.hits, {})                                                      # o servidor loopback nem foi tocado: nenhum socket
        gets = [c for c in srv.calls if c[0] == 'GET']; self.assertTrue(gets); self.assertTrue(all(c[0] in ('GET', 'HEAD') for c in srv.calls))
        for m, path, h in gets:
            self.assertIn('Range', h, path); a, b = [int(x) for x in h['Range'].split('=')[1].split('-')]
            self.assertLessEqual(b - a + 1, B.CHUNK); self.assertLess(b - a + 1, len(Handler.files[path]))     # nenhuma leitura e o arquivo inteiro

    def test_canary_reassembly_ok_md5_and_json_fields(self):
        """Adendo 9f: os DOIS canarios remontados INTEIROS so por Range (blocos contiguos de 262144 B, todos 206); md5 do remontado = md5 esperado; canary.json completo."""
        srv = FakeServer(); self.pipeline_ready()
        with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'rota-x', '--audited'), 0)
        c = json.load(open(os.path.join(self.root, 'runs/blc1/canary.json')))
        self.assertEqual((c['ok'], c['method'], c['deviation_id'], c['route_label']), (True, 'range', B.DEVIATION_ID, 'rota-x')); self.assertIn('utc', c); self.assertEqual(len(c['results']), 2)
        for role in ('canario_GET_inteiro', 'canario_Range'):
            path = self.url_path(role); data = Handler.files[path]; e = [x for x in c['results'] if x['stem'] in path][0]
            self.assertEqual((e['mode'], e['result'], e['full_get'], e['md5_ok'], e['all_206']), ('range', 'ok', False, True, True))
            self.assertEqual((e['md5_expected'], e['md5_obtained']), (hashlib.md5(data).hexdigest(),) * 2)
            self.assertEqual(e['bytes'], len(data)); self.assertEqual(e['blocks'], -(-len(data) // B.CHUNK)); self.assertEqual(e['blocks'], e['blocks_expected'])
            reqs = [tuple(int(x) for x in h['Range'].split('=')[1].split('-')) for m, p_, h in srv.calls if m == 'GET' and p_ == path]
            self.assertEqual(reqs[0][0], 0); self.assertEqual(reqs[-1][1], len(data) - 1); self.assertEqual(len(reqs), e['blocks'])
            self.assertTrue(all(reqs[i + 1][0] == reqs[i][1] + 1 and reqs[i][1] - reqs[i][0] + 1 == B.CHUNK for i in range(len(reqs) - 1)))      # contiguos, ascendentes, 262144 B
            fil = os.path.join(self.rawdir, 'canary', path.rsplit('/', 1)[1][:-4] + '.fil'); self.assertEqual(hashlib.md5(open(fil, 'rb').read()).hexdigest(), e['md5_expected'])
        self.assertFalse([f for f in self.canary_leftovers() if f.endswith('.partial')])
        self.assertEqual(self.run_cli('--phase', 'verify'), 0)

    def test_canary_md5_mismatch_fails_closed(self):
        self.pipeline_ready(); path = self.url_path('canario_GET_inteiro'); srv = FakeServer(tamper=[path])       # bytes trocados de forma consistente: so o md5 pega
        with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r', '--audited'), 3)
        c = json.load(open(os.path.join(self.root, 'runs/blc1/canary.json'))); e = c['results'][0]
        self.assertFalse(c['ok']); self.assertEqual((e['result'], e['md5_ok'], e['full_get']), ('falha', False, False)); self.assertEqual(e['md5_expected'], self.md5_of('canario_GET_inteiro'))
        self.assertNotEqual(e['md5_obtained'], e['md5_expected']); self.assertIn('md5', e['reason']); self.assertEqual(len(c['results']), 1)    # o 2o arquivo nem e lido
        self.assertEqual(self.canary_leftovers(), []); self.assertEqual(self.canary_logs(), [])                    # nada de .fil, nem parcial, nem linha de log
        with self.patched(FakeServer()): self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited'), 3)     # canary.json ok=false: fase 2 trava

    def test_canary_block_returning_200_stops_without_writing(self):
        """200 (servidor que ignora o Range) no 1o bloco ou no meio: PARAR com 0 byte de corpo lido e nenhum arquivo (nem parcial) em disco."""
        self.pipeline_ready(); path = self.url_path('canario_GET_inteiro'); self.assertGreater(len(Handler.files[path]), 2 * B.CHUNK)
        for kw in (dict(ignore_range=[path]), dict(ignore_after=(path, 1))):
            srv = FakeServer(**kw)
            with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r', '--audited'), 3)
            self.assertEqual(srv.body_bytes_read, sum(B.CHUNK for _ in range(1)) if 'ignore_after' in kw else 0)      # so os blocos 206 anteriores; o 200 tem 0 byte lido
            self.assertEqual(self.canary_leftovers(), []); self.assertEqual(self.raw_bytes(), 0); self.assertEqual(self.canary_logs(), [])
            c = json.load(open(os.path.join(self.root, 'runs/blc1/canary.json'))); self.assertFalse(c['ok']); self.assertEqual(c['results'][0]['result'], 'falha')
            self.assertIn('status 200', c['results'][0]['reason'])
        srv = FakeServer(ignore_range=[self.url_path('canario_Range')])                                              # 200 so no 2o arquivo: o 1o ficou, o 2o nao
        with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r', '--audited'), 3)
        self.assertEqual(len(self.canary_leftovers()), 1); self.assertFalse([f for f in self.canary_leftovers() if 'J1644' in f])
        self.assertFalse(json.load(open(os.path.join(self.root, 'runs/blc1/canary.json')))['ok'])

    def test_canary_wrong_content_range_or_size_stops(self):
        self.pipeline_ready()
        for kw, frag in ((dict(bad_cr='end'), 'Content-Range'), (dict(bad_cr='start'), 'Content-Range'), (dict(bad_cr='total'), 'Content-Range total'),
                         (dict(lie_cl=5), 'Content-Length'), (dict(overlong=True), 'mais de')):
            srv = FakeServer(**kw)
            with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r', '--audited'), 3, kw)
            c = json.load(open(os.path.join(self.root, 'runs/blc1/canary.json'))); self.assertFalse(c['ok']); self.assertIn(frag, c['results'][0]['reason'], kw)
            self.assertEqual(self.canary_leftovers(), [], kw); self.assertEqual(self.raw_bytes(), 0, kw); self.assertLessEqual(srv.body_bytes_read, B.CHUNK + 1, kw)

    def test_canary_json_is_required_valid_by_phase2(self):
        srv = FakeServer(); self.ready_fake(srv)
        with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r', '--audited'), 0)
        p = os.path.join(self.root, 'runs/blc1/canary.json'); good = json.load(open(p))
        muts = (lambda c: c.pop('method'), lambda c: c.update(deviation_id='outro'), lambda c: c['results'][0].update(mode='get'), lambda c: c['results'][0].update(full_get=True),
                lambda c: c['results'][0].update(md5_ok=False), lambda c: c['results'][1].update(md5_obtained='0' * 32), lambda c: c['results'][1].update(blocks=1), lambda c: c['results'].pop(),
                lambda c: c['results'][0].update(result='falha'))
        for mut in muts:
            c = json.loads(json.dumps(good)); mut(c); json.dump(c, open(p, 'w'))
            with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited'), 3)
        json.dump(good, open(p, 'w'))
        with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited'), 0)

    def test_body_longer_than_requested_is_bounded(self):
        srv = FakeServer(overlong=True); url = self.plan[2]['url']
        with self.patched(srv):
            with self.assertRaises(B.Parar) as cm: B.Net(pause=0).range_get(url, 0, 4095)
        self.assertIn('mais de', str(cm.exception)); self.assertLessEqual(srv.body_bytes_read, 4096 + 1)

    def test_check_disk_floor_on_both_paths(self):
        free = {'/a': 20.0, '/b': 3.0}
        with mock.patch.object(B, 'free_gb', lambda p: free[p]):
            with self.assertRaises(B.Parar) as cm: B.check_disk('/a', '/b')
            self.assertIn('b', str(cm.exception))
            with self.assertRaises(B.Parar): B.check_disk('/b', '/a')
            free['/b'] = 15.0; B.check_disk('/a', '/b')                                              # exatamente 15 GB passa
            free['/b'] = 14.99
            with self.assertRaises(B.Parar): B.check_disk('/a', '/b')
            with self.assertRaises(B.Parar): B.check_disk()

    def test_cli_stops_if_either_disk_is_below_floor(self):
        srv = FakeServer(); self.ready_fake(srv); red = os.path.join(self.tmp, 'reduced_out'); raw = os.path.abspath(self.rawdir)
        for low in (red, raw):
            fn = lambda p, low=low: 3.0 if os.path.abspath(p) == os.path.abspath(low) else 100.0
            with mock.patch.object(B, 'free_gb', fn), self.patched(srv):
                n = len(srv.calls)
                self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r', '--audited', '--reduced-dir', red), 3)
                self.assertEqual(len(srv.calls), n)                                                  # parou antes de qualquer leitura
        with mock.patch.object(B, 'free_gb', lambda p: 100.0), self.patched(srv):
            self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r', '--audited', '--reduced-dir', red), 0)
            fn = lambda p: 3.0 if os.path.abspath(p) == os.path.abspath(red) else 100.0
        with mock.patch.object(B, 'free_gb', fn), self.patched(srv):
            self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited', '--reduced-dir', red), 3)
        self.assertFalse([f for dp, _, fs in os.walk(self.rawdir) for f in fs if f.startswith('int_')])

    def test_fetch_gate_accepts_only_current_script_sha(self):
        self.pipeline_ready(); me = B.sha256_file(B.__file__); old = 'da65decc85d203d40ad52bdafa452bda0951213910f67c778bebea3ad0665a6e'
        self.assertEqual(B.check_registered(self.root), []); self.assertIn(old, B.REVOKED_FETCH_SHA256)
        nt = os.path.join(self.root, 'NOTES.md'); keep = open(nt).read()
        def probs(txt): open(nt, 'w').write(txt); return B.check_registered(self.root)
        self.assertEqual(probs(keep + 'historico: %s\n' % old), [])                                  # o sha antigo como TEXTO no NOTES nao atrapalha o atual
        self.assertTrue(any('so o script atual passa' in x for x in probs(keep + '%s: sha256=%s\n' % (B.FETCH_CURRENT_TAG, '2' * 64))))   # a ultima linha vale
        self.assertTrue(any('REVOGADO' in x for x in probs(keep.replace('%s: sha256=%s' % (B.FETCH_CURRENT_TAG, me), '%s: sha256=%s' % (B.FETCH_CURRENT_TAG, old)))))
        self.assertTrue(any(B.FETCH_CURRENT_TAG in x for x in probs('\n'.join(l for l in keep.splitlines() if not l.startswith(B.FETCH_CURRENT_TAG)) + '\n')))
        self.assertTrue(any('REVOGADO' in x for x in probs(keep + '%s: sha256=%s\n' % (B.FETCH_REVOKED_TAG, me))))
        self.assertTrue(any('ilegivel' in x for x in probs(keep + '%s: sha256=xyz\n' % B.FETCH_CURRENT_TAG)))
        with mock.patch.dict(B.REVOKED_FETCH_SHA256, {me: 'teste'}):                                  # simula "este arquivo e o antigo": o portao recusa
            open(nt, 'w').write(keep); self.assertTrue(any('REVOGADO' in x for x in B.check_registered(self.root)))
        open(nt, 'w').write(keep + '%s: sha256=%s\n' % (B.FETCH_CURRENT_TAG, old))
        for ph in ('canary', 'phase1', 'phase2'):                                                    # toda fase atras do portao para
            self.assertEqual(self.run_cli('--phase', ph, '--route-label', 'r', '--audited'), 3, ph)

    def test_tls_on_no_proxy_no_alternate_host(self):
        src = open(B.__file__, encoding='utf-8').read()
        for bad in ('CERT_NONE', 'check_hostname = False', '_create_unverified_context', 'set_tunnel', 'ProxyHandler', 'HTTPS_PROXY', 'proxies', 'verify=False', 'ssl._create'):
            self.assertNotIn(bad, src, bad)
        c, path = B.Net()._conn('https://example.invalid/a?b=1')
        self.assertEqual((c.host, c.port, path), ('example.invalid', 443, '/a?b=1')); self.assertEqual(c._context.verify_mode, ssl.CERT_REQUIRED); self.assertTrue(c._context.check_hostname)
        self.assertIsNone(getattr(c, '_tunnel_host', None))
        with mock.patch.dict(os.environ, {'HTTPS_PROXY': 'http://proxy.invalid:3128', 'https_proxy': 'http://proxy.invalid:3128'}):
            c, _ = B.Net()._conn('https://example.invalid/a'); self.assertEqual(c.host, 'example.invalid'); self.assertIsNone(getattr(c, '_tunnel_host', None))
        with self.assertRaises(B.Parar): B.Net()._conn('ftp://example.invalid/x')

    def test_real_notes_name_this_script_as_current(self):
        """o NOTES REAL do repositorio aponta para este script e revoga o da65decc... (o gate real passa; o antigo nao)."""
        notes = open(os.path.join(B.ROOT, 'NOTES.md'), encoding='utf-8').read(); me = B.sha256_file(B.__file__)
        cur = [l.strip() for l in notes.splitlines() if l.startswith(B.FETCH_CURRENT_TAG + ':')]
        self.assertEqual(cur[-1], '%s: sha256=%s' % (B.FETCH_CURRENT_TAG, me)); self.assertEqual(B.fetch_gate(B.ROOT, notes), [])
        old = 'da65decc85d203d40ad52bdafa452bda0951213910f67c778bebea3ad0665a6e'
        self.assertIn('%s: sha256=%s' % (B.FETCH_REVOKED_TAG, old), [l.strip() for l in notes.splitlines()]); self.assertIn(old, B.REVOKED_FETCH_SHA256)
        self.assertNotIn(me, B.REVOKED_FETCH_SHA256)

    def test_adendo_9f_present_prereg_untouched_no_auditado_written(self):
        ad = open(os.path.join(B.ROOT, 'prereg_addenda', 'ADENDO_9f_BLC1.md'), encoding='utf-8').read(); me = B.sha256_file(B.__file__)
        for need in ('ADENDO-9f-CANARIO-RANGE', 'da65decc85d203d40ad52bdafa452bda0951213910f67c778bebea3ad0665a6e', me, 'md5', 'Range', 'NÃO foi acrescentado ao `PREREG.md`'):
            self.assertIn(need, ad)
        self.assertEqual(B.DEVIATION_ID, 'ADENDO-9f-CANARIO-RANGE')
        self.assertFalse([l for l in ad.splitlines() if l.lstrip('-* ').startswith('AUDITADO')])                       # a linha AUDITADO e da Kryptos/Voynich, depois
        self.assertEqual(B.sha256_file(os.path.join(B.ROOT, 'PREREG.md')), '40d316565af59945480599b0a8eaf90d76ae77dfa00f9ce5d1cddb1e2096aea7')   # PREREG byte-identico
        notes = open(os.path.join(B.ROOT, 'NOTES.md'), encoding='utf-8').read(); self.assertIn(B.sha256_file(os.path.join(B.ROOT, 'prereg_addenda', 'ADENDO_9f_BLC1.md')), notes)

    def test_dry_run_describes_canary_as_range_only(self):
        import contextlib, io
        o = io.StringIO()
        with contextlib.redirect_stdout(o): self.assertEqual(self.run_cli('--dry-run'), 0)
        out = o.getvalue(); self.assertIn('remontado so por Range', out); self.assertIn('sem GET inteiro', out); self.assertNotIn('GET inteiro)', out.replace('sem GET inteiro', ''))
        self.assertIn('DOIS discos', out)

    def test_timestamps_are_utc_z_even_with_mac_clock_in_mst(self):
        """O Mac do operador esta em MST: tudo que o script grava (canary.json, log do operador) leva UTC ISO-8601 com 'Z'; canario com 'Z' e aceito pela fase 2."""
        import re as _re, time as _t
        old = os.environ.get('TZ')
        try:
            os.environ['TZ'] = 'America/Phoenix'; _t.tzset()          # MST o ano todo
            z = _re.compile(r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$')
            self.assertRegex(B.utc_z(), z)
            self.assertEqual(B.utc_z(datetime.datetime(2026, 12, 10, 1, 30, tzinfo=datetime.timezone(datetime.timedelta(hours=-7)))), '2026-12-10T08:30:00Z')
            srv = FakeServer(); self.pipeline_ready()
            with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'rota-x', '--audited'), 0)
            c = json.load(open(os.path.join(self.root, 'runs/blc1/canary.json'))); self.assertRegex(c['utc'], z)
            self.assertEqual(B.canary_valid(self.root, 'rota-x')['utc'], c['utc'])
            for l in [l for l in open(os.path.join(self.logdir, B.OPERATOR_LOG), encoding='utf-8').read().splitlines() if l.strip()]:
                self.assertRegex(l.split()[0], z)
        finally:
            if old is None: os.environ.pop('TZ', None)
            else: os.environ['TZ'] = old
            _t.tzset()
        with self.assertRaises(B.Parar): B.parse_utc('2026-12-10T01:30:00')                                              # sem fuso: nao se adivinha
        self.assertEqual(B.parse_utc('2026-12-10T08:30:00Z'), B.parse_utc('2026-12-10T01:30:00-07:00'))

    def test_no_external_timeout_binary_and_python_socket_timeouts(self):
        """O Mac nao tem o binario `timeout`: o script nao chama programa externo nenhum; os prazos sao do proprio Python (socket)."""
        src = open(B.__file__, encoding='utf-8').read()
        for bad in ('subprocess', 'os.system', 'os.popen', 'os.exec', 'timeout 3', "'timeout'", '"timeout"'):
            self.assertNotIn(bad, src)
        self.assertGreater(B.Net().timeout, 0); self.assertEqual(src.count('timeout=self.timeout'), 2)                 # HTTPS e HTTP

    def test_operator_log_records_script_sha(self):
        self.run_cli('--phase', 'md5')
        self.assertIn('script_sha256=%s' % B.sha256_file(B.__file__), open(os.path.join(self.logdir, B.OPERATOR_LOG), encoding='utf-8').read())


if __name__ == '__main__':
    unittest.main(verbosity=1)

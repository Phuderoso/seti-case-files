#!/usr/bin/env python3
"""Testes de src/blc1_fetch.py com dados SINTETICOS (arquivos .fil falsos, semente 20261209) e um servidor http local em loopback. Nenhum dado de BLC1."""
import datetime, errno, gc, hashlib, http.client, http.server, json, os, random, re, shutil, ssl, subprocess, sys, tempfile, threading, unittest, warnings
from unittest import mock
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'src'))
import blc1_fetch as B

def rd(p, mode='r'):
    with open(p, mode, **({} if 'b' in mode else dict(encoding='utf-8'))) as f: return f.read()
def wr(p, data, mode=None):
    mode = mode or ('wb' if isinstance(data, bytes) else 'w')
    with open(p, mode, **({} if 'b' in mode else dict(encoding='utf-8'))) as f: f.write(data)
def jl(p):
    with open(p, encoding='utf-8') as f: return json.load(f)
def jd(obj, p):
    with open(p, 'w', encoding='utf-8') as f: json.dump(obj, f)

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
        if self.path.startswith('/redir'):
            self.send_response(302); self.send_header('Location', ('http://%s/x' % self.headers['Host']) if self.path.startswith('/redir_same') else 'http://example.invalid/x'); self.end_headers(); return
        f = self.files.get(self.path)
        if f is None: self.send_response(404); self.end_headers(); return
        self.send_response(200); self.send_header('Content-Length', str(len(f))); self.send_header('Accept-Ranges', 'bytes'); self.end_headers()
    def do_GET(self):
        if self.path.startswith('/redir'):
            self.send_response(302); self.send_header('Location', ('http://%s/x' % self.headers['Host']) if self.path.startswith('/redir_same') else 'http://example.invalid/x'); self.end_headers(); return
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
        cls.srv.shutdown(); cls.srv.server_close(); B.CANARY_FIXED.clear(); B.CANARY_FIXED.update(cls._saved_canary)

    def setUp(self):
        # commit 13 (B5): nenhum teste (nem o script) pode deixar arquivo/socket aberto: os ResourceWarning sao gravados e conferidos no tearDown
        self._wctx = warnings.catch_warnings(record=True); self._wlog = self._wctx.__enter__(); warnings.simplefilter('always', ResourceWarning)
        self.tmp = tempfile.mkdtemp(); self.root = self.tmp
        for d in ('data/blc1', 'src', 'runs/blc1', 'prereg_addenda'): os.makedirs(os.path.join(self.root, d))
        shutil.copy(os.path.join(HERE, '..', 'src', 'blc1_fetch.py'), os.path.join(self.root, 'src'))
        shutil.copy(os.path.join(HERE, '..', B.ADAPTER_SCRIPT), os.path.join(self.root, 'src'))          # commit 15 (W-17): o adaptador faz parte do conjunto auditado
        shutil.copy(os.path.join(HERE, '..', B.ADDENDUM_IN_FORCE), os.path.join(self.root, 'prereg_addenda'))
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
        wr(os.path.join(self.root, 'PREREG.md'), 'prereg sintetico\n')
        self.rawdir = os.path.join(self.root, 'raw'); self.logdir = os.path.join(self.root, 'data')
        self.md5s = md5
    def tearDown(self):
        gc.collect(); self._wctx.__exit__(None, None, None); shutil.rmtree(self.tmp)
        rw = ['%s:%s %s' % (os.path.basename(w.filename), w.lineno, w.message) for w in self._wlog if issubclass(w.category, ResourceWarning)]
        self.assertEqual(rw, [], 'ResourceWarning (arquivo/socket nao fechado)')
    def net(self, **kw):
        """cliente com a lista de hosts permitidos do plano sintetico (commit 13: sem lista, nenhuma conexao)."""
        kw.setdefault('pause', 0); kw.setdefault('allowed_hosts', B.plan_hosts(self.plan)); return B.Net(**kw)

    def notes(self, *lines):
        base = ['reg %s' % B.sha256_file(os.path.join(self.root, p)) for p in ('data/blc1/header_reference.tsv', 'data/blc1/blc1_fetch_plan.tsv', 'src/blc1_fetch.py')]
        for label in ('mac', 'box'):
            q = os.path.join(self.root, 'data/blc1/md5_9e', label, 'query_blc03.json')
            if os.path.exists(q): base.append('reg ' + hashlib.sha256(rd(q, 'rb')).hexdigest())
        base.append('%s: sha256=%s' % (B.FETCH_CURRENT_TAG, B.sha256_file(B.__file__)))      # commit 12: o portao so aceita o sha ATUAL do script
        for rel, tag in B.PINNED_TAGS.items(): base.append('%s: sha256=%s' % (tag, B.sha256_file(os.path.join(self.root, rel))))   # commit 14 (W-4)
        wr(os.path.join(self.root, 'NOTES.md'), '\n'.join(base + list(lines)) + '\n')
    def run_cli(self, *a):
        return B.main(['--root', self.root, '--rawdir', self.rawdir, '--logdir', self.logdir] + list(a))
    def audit_line(self, who, script=None, addendum=None, prereg=None, utc='2026-12-10T09:30:00Z', adapter=None, plan=None, ref=None):
        """commit 15: UMA linha AUDITADO no formato EXATO (B.AUDITADO_RE / B.AUDITADO_FORMAT): PREREG, adendo em vigor, este script, o adaptador, o plano e a header_reference."""
        f = lambda rel: B.sha256_file(os.path.join(self.root, rel))
        pre = prereg or f('PREREG.md'); add = addendum or f(B.ADDENDUM_IN_FORCE); me = script or B.sha256_file(B.__file__)
        ad = adapter or f(B.ADAPTER_SCRIPT); pl = plan or f(B.PLAN_REL); rf = ref or f(B.REF_REL)
        return ('AUDITADO: %s, %s, PREREG.md sha256 %s, ADENDO_9f_BLC1.md sha256 %s, src/blc1_fetch.py sha256 %s, src/cse_realdata_adapter.py sha256 %s, '
                'data/blc1/blc1_fetch_plan.tsv sha256 %s, data/blc1/header_reference.tsv sha256 %s' % (who, utc, pre, add, me, ad, pl, rf))
    def audit_lines(self, script=None, addendum=None, prereg=None, **kw):
        """as duas linhas (Kryptos e Voynich) no formato exato do commit 15."""
        return [self.audit_line('Kryptos', script, addendum, prereg, **kw), self.audit_line('Voynich', script, addendum, prereg, utc='2026-12-10T09:31:00Z', **kw)]
    def audit_lines_9e(self):
        """o formato antigo (so o sha do PREREG.md, como as linhas do 9e): abre o portao do 9d.7 mas NAO o estrito."""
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
            jd(dict(data=data), os.path.join(d, 'query_blc03.json'))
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
        ok, why = B.audit_gate_strict(self.root); self.assertFalse(ok)
        self.notes(self.audit_lines()[0]); self.assertFalse(B.audit_gate_strict(self.root)[0])
        self.notes(*self.audit_lines()); self.assertTrue(B.audit_gate_strict(self.root)[0])
        wr(os.path.join(self.root, 'PREREG.md'), 'mais texto (9e)\n', 'a')      # PREREG mudou: os registros antigos nao valem mais
        self.assertFalse(B.audit_gate_strict(self.root)[0])
    def test_spectral_needs_flag_and_gate(self):
        self.notes(*self.audit_lines())
        self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r'), 3)          # sem --audited
        self.notes(); self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r', '--audited'), 3)   # sem AUDITADO
    def test_dry_run_no_network_no_write(self):
        self.notes()                                                          # commit 13: o --dry-run so passa com o portao do script em ordem (NOTES com BLC1_FETCH_ATUAL)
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
        rep = rd(os.path.join(self.root, 'runs/blc1/phase1_report.tsv')); self.assertIn('parada: nao', rep); self.assertIn('W1:65536,32768,', rep)
        self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'rota-a', '--audited'), 3)       # sem canario
        self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'rota-a', '--audited'), 0)
        c = jl(os.path.join(self.root, 'runs/blc1/canary.json')); self.assertTrue(c['ok'])
        rr = [x for x in c['results'] if x['mode'] == 'range'][0]; self.assertEqual(rr['requests'], -(-rr['bytes'] // B.CHUNK))
        self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'outra-rota', '--audited'), 3)   # rota diferente
        self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'rota-a', '--audited'), 0)
        logs = [f for f in os.listdir(self.logdir) if f.startswith('raw_buffers_blc1_blc03_PROXCEN')]; self.assertTrue(logs)
        self.assertEqual(self.run_cli('--phase', 'verify'), 0)
        some = [os.path.join(dp, f) for dp, _, fs in os.walk(self.rawdir) for f in fs if f.startswith('int_')][0]
        wr(some, b'x', 'ab'); self.assertEqual(self.run_cli('--phase', 'verify'), 3)               # corrupcao na transferencia
        wr(some, b'')
        self.assertEqual(self.run_cli('--phase', 'purge'), 3)                                              # sem --reduction-done
        nlogs = len(os.listdir(self.logdir)); self.assertEqual(self.run_cli('--phase', 'purge', '--reduction-done'), 0)
        self.assertEqual(len(os.listdir(self.logdir)), nlogs)                                              # logs preservados
        self.assertFalse([f for dp, _, fs in os.walk(self.rawdir) for f in fs if f.startswith('int_')])
    def test_canary_stale(self):
        self.pipeline_ready(); self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 0)
        self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r', '--audited'), 0)
        p = os.path.join(self.root, 'runs/blc1/canary.json'); c = jl(p); c['utc'] = '2026-12-01T00:00:00+00:00'; jd(c, p)
        self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited'), 3)
    def test_canary_tampered_range_stops(self):
        self.pipeline_ready(); Handler.mode['tamper_range'] = True
        self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r', '--audited'), 3)
        c = jl(os.path.join(self.root, 'runs/blc1/canary.json')); self.assertFalse(c['ok'])
    def test_no_range_support_stops(self):
        self.pipeline_ready(); Handler.mode['range'] = False
        self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 3)
        self.assertIn('parada:', rd(os.path.join(self.root, 'runs/blc1/phase1_report.tsv')).splitlines()[0])
    def test_phase1_header_mismatch_stops(self):
        self.pipeline_ready()
        ref = os.path.join(self.root, 'data/blc1/header_reference.tsv'); t = rd(ref).replace('\t32\t1\t3.8147', '\t16\t1\t3.8147', 1); wr(ref, t)
        self.notes(*self.audit_lines())
        self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 3)
    def test_unregistered_files_stop_phase1(self):
        self.write_sources(); self.assertEqual(self.run_cli('--phase', 'md5'), 0); wr(os.path.join(self.root, 'NOTES.md'), 'nada registrado\n')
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
            jd(dict(data=data), os.path.join(d, 'query_blc01.json'))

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
        c = jl(os.path.join(self.root, 'runs/blc1/canary.json'))
        self.assertTrue(c['ok']); self.assertEqual((c['method'], c['deviation_id']), ('range', B.DEVIATION_ID))

    def test_q4_range_200_body_not_read(self):
        """Q4: servidor que ignora Range e responde 200 com o arquivo inteiro: PARAR antes de ler o corpo."""
        import socket
        url = [p for p in self.plan if p['role'] == 'cadenceA'][0]['url']
        path = url.split('127.0.0.1:%d' % self.port)[1]
        Handler.mode['ignore_range_for'] = path
        full = len(Handler.files[path]); self.assertGreater(full, 4096)
        net = self.net()
        with self.assertRaises(B.Parar) as cm:
            net.range_get(url, 0, 4095)
        self.assertIn('corpo NAO lido', str(cm.exception))
        # o cliente fechou sem drenar o corpo: o servidor ve a conexao cair (nao ha leitura completa do arquivo)

    def test_q4_range_body_longer_than_requested_stops(self):
        url = [p for p in self.plan if p['role'] == 'cadenceA'][0]['url']
        net = self.net()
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
        txt = rd(p).replace('\t822710\t', '\t999999\t'); wr(p, txt)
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
        lines = rd(logs[0]).splitlines()
        idx = [i for i, l in enumerate(lines) if 'chunk_' in l][0]
        t_ = lines[idx].split(); t_[0] = '0' * 64; lines[idx] = '  '.join(t_); wr(logs[0], '\n'.join(lines) + '\n')
        self.assertEqual(self.run_cli('--phase', 'verify'), 3)                       # sha por requisicao diverge

    def test_operator_options_q5(self):
        self.notes()
        self.assertEqual(self.run_cli('--dry-run', '--only', 'nao_existe'), 3)
        self.assertEqual(self.run_cli('--dry-run', '--only', 'cadenceA'), 0)
        self.assertEqual(self.run_cli('--dry-run', '--route-label', 'rota com espaco'), 3)

    def _register_raw(self):
        extra = []
        for label in ('mac', 'box'):
            q = os.path.join(self.root, 'data/blc1/md5_9e', label, 'query_blc03.json')
            extra.append('raw ' + hashlib.sha256(rd(q, 'rb')).hexdigest())
        self.notes(*self.audit_lines(), *extra)

    def test_q1_header_reference_agrees(self):
        self.pipeline_ready(); self._register_raw()
        self.assertEqual(B.recheck_header_reference(self.root), set())

    def test_q1_header_reference_size_diverges_stops(self):
        self.pipeline_ready()
        for label in ('mac', 'box'):
            q = os.path.join(self.root, 'data/blc1/md5_9e', label, 'query_blc03.json'); js = jl(q)
            for e in js['data']: e['size'] = int(e['size']) + 4
            jd(js, q)
        self._register_raw()
        with self.assertRaises(B.Parar): B.recheck_header_reference(self.root)

    def test_q1_raw_sha_not_registered_stops(self):
        self.pipeline_ready()
        wr(os.path.join(self.root, 'NOTES.md'), '\n'.join(self.audit_lines()) + '\n')   # sem os shas das respostas brutas
        with self.assertRaises(B.Parar): B.recheck_header_reference(self.root)

    def test_q1_missing_row_unverifiable(self):
        self.pipeline_ready()
        for label in ('mac', 'box'):
            q = os.path.join(self.root, 'data/blc1/md5_9e', label, 'query_blc03.json'); js = jl(q)
            js['data'] = js['data'][1:]; jd(js, q)
        self._register_raw()
        un = B.recheck_header_reference(self.root)
        self.assertEqual(len(un), 1)

    def test_operator_flags_reach_integrity_log(self):
        """Decisoes pos-auditoria do commit 4 (f): a linha 'opcoes do operador' (phase, --only, --limit-files, --route-label, marca EXPLORATORIA)
        vai tambem para o log de integridade so de acrescimo <logdir>/blc1_operator_options.log; --dry-run nao escreve."""
        self.notes(); logp = os.path.join(self.logdir, B.OPERATOR_LOG)
        self.assertFalse(B.OPERATOR_LOG.startswith('raw_buffers_blc1_'))          # verify/purge nao leem este log
        self.assertEqual(self.run_cli('--dry-run', '--only', 'cadenceA'), 0)
        self.assertFalse(os.path.exists(logp))                                   # dry-run: nenhum arquivo escrito
        self.run_cli('--phase', 'md5')                                           # offline; resultado (PARAR ou nao) nao importa aqui
        self.assertTrue(os.path.exists(logp))
        l1 = rd(logp).splitlines(); self.assertEqual(len(l1), 1)
        self.assertIn('opcoes do operador: phase=md5 only=todos limit_files=sem limite route_label=', l1[0])
        self.assertNotIn('EXPLORATORIA', l1[0])
        self.run_cli('--phase', 'md5', '--only', 'cadenceA', '--limit-files', '1', '--route-label', 'rota-teste')
        l2 = rd(logp).splitlines()
        self.assertEqual(len(l2), 2); self.assertEqual(l2[0], l1[0])               # so acrescimo: a linha anterior fica intacta
        self.assertIn("phase=md5 only=cadenceA limit_files=1 route_label='rota-teste'", l2[1])
        self.assertIn('EXECUCAO EXPLORATORIA', l2[1])
        self.assertRegex(l2[1], r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z  opcoes do operador: ')
        self.assertEqual(self.run_cli('--phase', 'md5', '--only', 'nao_existe'), 3)   # opcao invalida: PARAR antes, nada acrescentado
        self.assertEqual(len(rd(logp).splitlines()), 2)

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
        h = {'Content-Range': ('bytes %d-%d/*' % (ea, eb)) if self.bad_cr == 'star' else 'bytes %d-%d/%d' % (ea, eb, tot)}      # 'star': total desconhecido (U-1)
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
        url = self.plan[2]['url']; net = self.net()
        self.assertFalse(hasattr(B.Net, 'stream_get'))
        def boom(*a, **k): raise AssertionError('abriu conexao')
        with mock.patch.object(B.Net, '_conn', boom):
            for args in (('GET', url), ('GET', url, (0, 9)), ('POST', url), ('PUT', url), ('HEAD', url, (0, 9))):
                with self.assertRaises(B.Parar, msg=str(args)): net.request(*args)
            for a, b in ((0, B.MAX_RANGE_BYTES), (5, 4), (-1, 10)):
                with self.assertRaises(B.Parar, msg=str((a, b))): net.range_get(url, a, b)       # faixa grande demais ou invalida: PARAR antes de conectar
        src = rd(B.__file__)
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
        c = jl(os.path.join(self.root, 'runs/blc1/canary.json'))
        self.assertEqual((c['ok'], c['method'], c['deviation_id'], c['route_label']), (True, 'range', B.DEVIATION_ID, 'rota-x')); self.assertIn('utc', c); self.assertEqual(len(c['results']), 2)
        for role in ('canario_GET_inteiro', 'canario_Range'):
            path = self.url_path(role); data = Handler.files[path]; e = [x for x in c['results'] if x['stem'] in path][0]
            self.assertEqual((e['mode'], e['result'], e['full_get'], e['md5_ok'], e['all_206']), ('range', 'ok', False, True, True))
            self.assertEqual((e['md5_expected'], e['md5_obtained']), (hashlib.md5(data).hexdigest(),) * 2)
            self.assertEqual(e['bytes'], len(data)); self.assertEqual(e['blocks'], -(-len(data) // B.CHUNK)); self.assertEqual(e['blocks'], e['blocks_expected'])
            reqs = [tuple(int(x) for x in h['Range'].split('=')[1].split('-')) for m, p_, h in srv.calls if m == 'GET' and p_ == path]
            self.assertEqual(reqs[0][0], 0); self.assertEqual(reqs[-1][1], len(data) - 1); self.assertEqual(len(reqs), e['blocks'])
            self.assertTrue(all(reqs[i + 1][0] == reqs[i][1] + 1 and reqs[i][1] - reqs[i][0] + 1 == B.CHUNK for i in range(len(reqs) - 1)))      # contiguos, ascendentes, 262144 B
            fil = os.path.join(self.rawdir, 'canary', path.rsplit('/', 1)[1][:-4] + '.fil'); self.assertEqual(hashlib.md5(rd(fil, 'rb')).hexdigest(), e['md5_expected'])
        self.assertFalse([f for f in self.canary_leftovers() if f.endswith('.partial')])
        self.assertEqual(self.run_cli('--phase', 'verify'), 0)

    def test_canary_md5_mismatch_fails_closed(self):
        self.pipeline_ready(); path = self.url_path('canario_GET_inteiro'); srv = FakeServer(tamper=[path])       # bytes trocados de forma consistente: so o md5 pega
        with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r', '--audited'), 3)
        c = jl(os.path.join(self.root, 'runs/blc1/canary.json')); e = c['results'][0]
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
            c = jl(os.path.join(self.root, 'runs/blc1/canary.json')); self.assertFalse(c['ok']); self.assertEqual(c['results'][0]['result'], 'falha')
            self.assertIn('status 200', c['results'][0]['reason'])
        srv = FakeServer(ignore_range=[self.url_path('canario_Range')])                                              # 200 so no 2o arquivo: o 1o ficou, o 2o nao
        with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r', '--audited'), 3)
        self.assertEqual(len(self.canary_leftovers()), 1); self.assertFalse([f for f in self.canary_leftovers() if 'J1644' in f])
        self.assertFalse(jl(os.path.join(self.root, 'runs/blc1/canary.json'))['ok'])

    def test_canary_wrong_content_range_or_size_stops(self):
        self.pipeline_ready()
        for kw, frag in ((dict(bad_cr='end'), 'Content-Range'), (dict(bad_cr='start'), 'Content-Range'), (dict(bad_cr='total'), 'Content-Range total'),
                         (dict(lie_cl=5), 'Content-Length'), (dict(overlong=True), 'mais de')):
            srv = FakeServer(**kw)
            with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r', '--audited'), 3, kw)
            c = jl(os.path.join(self.root, 'runs/blc1/canary.json')); self.assertFalse(c['ok']); self.assertIn(frag, c['results'][0]['reason'], kw)
            self.assertEqual(self.canary_leftovers(), [], kw); self.assertEqual(self.raw_bytes(), 0, kw); self.assertLessEqual(srv.body_bytes_read, B.CHUNK + 1, kw)

    def test_canary_json_is_required_valid_by_phase2(self):
        srv = FakeServer(); self.ready_fake(srv)
        with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r', '--audited'), 0)
        p = os.path.join(self.root, 'runs/blc1/canary.json'); good = jl(p)
        muts = (lambda c: c.pop('method'), lambda c: c.update(deviation_id='outro'), lambda c: c['results'][0].update(mode='get'), lambda c: c['results'][0].update(full_get=True),
                lambda c: c['results'][0].update(md5_ok=False), lambda c: c['results'][1].update(md5_obtained='0' * 32), lambda c: c['results'][1].update(blocks=1), lambda c: c['results'].pop(),
                lambda c: c['results'][0].update(result='falha'))
        for mut in muts:
            c = json.loads(json.dumps(good)); mut(c); jd(c, p)
            with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited'), 3)
        jd(good, p)
        with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited'), 0)

    def test_body_longer_than_requested_is_bounded(self):
        srv = FakeServer(overlong=True); url = self.plan[2]['url']
        with self.patched(srv):
            with self.assertRaises(B.Parar) as cm: self.net().range_get(url, 0, 4095)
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
        nt = os.path.join(self.root, 'NOTES.md'); keep = rd(nt)
        def probs(txt): wr(nt, txt); return B.check_registered(self.root)
        self.assertEqual(probs(keep + 'historico: %s\n' % old), [])                                  # o sha antigo como TEXTO no NOTES nao atrapalha o atual
        self.assertTrue(any('so o script atual passa' in x or 'REVOGADO' in x for x in probs(keep + '%s: sha256=%s\n' % (B.FETCH_CURRENT_TAG, '2' * 64))))   # a ultima linha vale (commit 15: e o ATUAL substituido fica revogado)
        self.assertTrue(any('REVOGADO' in x for x in probs(keep.replace('%s: sha256=%s' % (B.FETCH_CURRENT_TAG, me), '%s: sha256=%s' % (B.FETCH_CURRENT_TAG, old)))))
        self.assertTrue(any(B.FETCH_CURRENT_TAG in x for x in probs('\n'.join(l for l in keep.splitlines() if not l.startswith(B.FETCH_CURRENT_TAG)) + '\n')))
        self.assertTrue(any('REVOGADO' in x for x in probs(keep + '%s: sha256=%s\n' % (B.FETCH_REVOKED_TAG, me))))
        self.assertTrue(any('ilegivel' in x for x in probs(keep + '%s: sha256=xyz\n' % B.FETCH_CURRENT_TAG)))
        with mock.patch.dict(B.REVOKED_FETCH_SHA256, {me: 'teste'}):                                  # simula "este arquivo e o antigo": o portao recusa
            wr(nt, keep); self.assertTrue(any('REVOGADO' in x for x in B.check_registered(self.root)))
        wr(nt, keep + '%s: sha256=%s\n' % (B.FETCH_CURRENT_TAG, old))
        for ph in ('canary', 'phase1', 'phase2'):                                                    # toda fase atras do portao para
            self.assertEqual(self.run_cli('--phase', ph, '--route-label', 'r', '--audited'), 3, ph)

    def test_tls_on_no_proxy_no_alternate_host(self):
        src = rd(B.__file__)
        for bad in ('CERT_NONE', 'check_hostname = False', '_create_unverified_context', 'set_tunnel', 'ProxyHandler', 'HTTPS_PROXY', 'proxies', 'verify=False', 'ssl._create'):
            self.assertNotIn(bad, src, bad)
        hosts = {('https', 'example.invalid', 443), ('http', 'example.invalid', 80)}
        c, path = B.Net(allowed_hosts=hosts)._conn('https://example.invalid/a?b=1')
        self.assertEqual((c.host, c.port, path), ('example.invalid', 443, '/a?b=1')); self.assertEqual(c._context.verify_mode, ssl.CERT_REQUIRED); self.assertTrue(c._context.check_hostname)
        self.assertIsNone(getattr(c, '_tunnel_host', None))
        with mock.patch.dict(os.environ, {'HTTPS_PROXY': 'http://proxy.invalid:3128', 'https_proxy': 'http://proxy.invalid:3128'}):
            c, _ = B.Net(allowed_hosts=hosts)._conn('https://example.invalid/a'); self.assertEqual(c.host, 'example.invalid'); self.assertIsNone(getattr(c, '_tunnel_host', None))
        with self.assertRaises(B.Parar): B.Net(allowed_hosts=hosts)._conn('ftp://example.invalid/x')

    def test_real_notes_name_this_script_as_current(self):
        """o NOTES REAL do repositorio aponta para este script e revoga o da65decc... (o gate real passa; o antigo nao)."""
        notes = rd(os.path.join(B.ROOT, 'NOTES.md')); me = B.sha256_file(B.__file__)
        cur = [l.strip() for l in notes.splitlines() if l.startswith(B.FETCH_CURRENT_TAG + ':')]
        self.assertEqual(cur[-1], '%s: sha256=%s' % (B.FETCH_CURRENT_TAG, me)); self.assertEqual(B.fetch_gate(B.ROOT, notes), [])
        lines = [l.strip() for l in notes.splitlines()]
        for old in ('da65decc85d203d40ad52bdafa452bda0951213910f67c778bebea3ad0665a6e', '82692f065f4e57711322a21272b6232bcffd8ceec1bd9eaf5e6d3fb2d9be428e', 'dd59f1e37351b4db5f019e4513a1b6d9c5391b9919d00bf53da8e937c6e94c77'):   # commit 5-11, 12 e 13
            self.assertIn('%s: sha256=%s' % (B.FETCH_REVOKED_TAG, old), lines); self.assertIn(old, B.REVOKED_FETCH_SHA256)
        self.assertNotIn(me, B.REVOKED_FETCH_SHA256)
        for old in ('da65decc85d203d40ad52bdafa452bda0951213910f67c778bebea3ad0665a6e', '82692f065f4e57711322a21272b6232bcffd8ceec1bd9eaf5e6d3fb2d9be428e', 'dd59f1e37351b4db5f019e4513a1b6d9c5391b9919d00bf53da8e937c6e94c77'):   # nenhum revogado e o ATUAL
            self.assertNotEqual(cur[-1], '%s: sha256=%s' % (B.FETCH_CURRENT_TAG, old))

    def test_adendo_9f_present_prereg_untouched_no_auditado_written(self):
        ad = rd(os.path.join(B.ROOT, 'prereg_addenda', 'ADENDO_9f_BLC1.md')); me = B.sha256_file(B.__file__)
        c12 = '82692f065f4e57711322a21272b6232bcffd8ceec1bd9eaf5e6d3fb2d9be428e'     # script do commit 12, citado pelo 9f.5 (publicado; o adendo nao muda no commit 13)
        for need in ('ADENDO-9f-CANARIO-RANGE', 'da65decc85d203d40ad52bdafa452bda0951213910f67c778bebea3ad0665a6e', c12, 'md5', 'Range', 'NÃO foi acrescentado ao `PREREG.md`'):
            self.assertIn(need, ad)
        self.assertNotEqual(me, c12)                                              # commit 13: o script mudou; o 82692f06 esta revogado no NOTES (ver test_real_notes...)
        self.assertEqual(B.DEVIATION_ID, 'ADENDO-9f-CANARIO-RANGE')
        self.assertFalse([l for l in ad.splitlines() if l.lstrip('-* ').startswith('AUDITADO')])                       # a linha AUDITADO e da Kryptos/Voynich, depois
        self.assertEqual(B.sha256_file(os.path.join(B.ROOT, 'PREREG.md')), '40d316565af59945480599b0a8eaf90d76ae77dfa00f9ce5d1cddb1e2096aea7')   # PREREG byte-identico
        notes = rd(os.path.join(B.ROOT, 'NOTES.md')); self.assertIn(B.sha256_file(os.path.join(B.ROOT, 'prereg_addenda', 'ADENDO_9f_BLC1.md')), notes)

    def test_dry_run_describes_canary_as_range_only(self):
        import contextlib, io
        o = io.StringIO(); self.notes()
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
            c = jl(os.path.join(self.root, 'runs/blc1/canary.json')); self.assertRegex(c['utc'], z)
            self.assertEqual(B.canary_valid(self.root, 'rota-x')['utc'], c['utc'])
            for l in [l for l in rd(os.path.join(self.logdir, B.OPERATOR_LOG)).splitlines() if l.strip()]:
                self.assertRegex(l.split()[0], z)
        finally:
            if old is None: os.environ.pop('TZ', None)
            else: os.environ['TZ'] = old
            _t.tzset()
        with self.assertRaises(B.Parar): B.parse_utc('2026-12-10T01:30:00')                                              # sem fuso: nao se adivinha
        self.assertEqual(B.parse_utc('2026-12-10T08:30:00Z'), B.parse_utc('2026-12-10T01:30:00-07:00'))

    def test_no_external_timeout_binary_and_python_socket_timeouts(self):
        """O Mac nao tem o binario `timeout`: o script nao chama programa externo nenhum; os prazos sao do proprio Python (socket)."""
        src = rd(B.__file__)
        for bad in ('subprocess', 'os.system', 'os.popen', 'os.exec', 'timeout 3', "'timeout'", '"timeout"'):
            self.assertNotIn(bad, src)
        self.assertGreater(B.Net().timeout, 0); self.assertEqual(src.count('timeout=self.timeout'), 2)                 # HTTPS e HTTP

    def test_operator_log_records_script_sha(self):
        self.run_cli('--phase', 'md5')
        self.assertIn('script_sha256=%s' % B.sha256_file(B.__file__), rd(os.path.join(self.logdir, B.OPERATOR_LOG)))

class T13(_Base):
    """Commit 13 (endurecimento, sem mudanca de metodo): lista de hosts permitidos; canary.json invalidado no inicio e ok=false em qualquer excecao + script_sha256;
    --dry-run falha fechado com script revogado; sem ResourceWarning (a guarda esta no tearDown do _Base). Camada HTTP simulada ou loopback; nenhum dado de BLC1."""
    def patched(self, srv): return mock.patch.object(B.Net, '_conn', lambda net, u: srv.conn(u))
    def canary_p(self): return os.path.join(self.root, 'runs/blc1/canary.json')
    def run_canary(self, srv, route='r'):
        with self.patched(srv): return self.run_cli('--phase', 'canary', '--route-label', route, '--audited')
    def ready(self):
        self.pipeline_ready(); srv = FakeServer()
        with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 0)
        return srv
    def asides(self): return sorted(f for f in os.listdir(os.path.join(self.root, 'runs/blc1')) if f.startswith('canary.json.invalidado-'))

    # ---- item 2: lista de hosts permitidos
    def test_plan_hosts_are_host_port_pairs_of_the_plan(self):
        self.assertEqual(B.plan_hosts(self.plan), frozenset({('http', '127.0.0.1', self.port)}))
        self.assertEqual(B.endpoint_of('HTTP://BLPD2.SSL.Berkeley.EDU/a/b.fil'), ('blpd2.ssl.berkeley.edu', 80))
        self.assertEqual(B.endpoint_of('https://x.example:8443/a'), ('x.example', 8443)); self.assertEqual(B.endpoint_of('https://x.example/a'), ('x.example', 443))
        for bad in ('ftp://x.example/a', 'file:///etc/passwd', 'http://user:pw@x.example/a', 'http:///a', 'http://x.example:notaport/a', 'x.example/a'):
            with self.assertRaises(B.Parar, msg=bad): B.endpoint_of(bad)
        self.assertEqual(B.plan_hosts([dict(url=''), dict(url='http://a.example/x'), dict(url='http://A.example:80/y')]), frozenset({('http', 'a.example', 80)}))

    def test_other_host_or_port_refused_before_any_connection(self):
        net = self.net(); url = self.plan[2]['url']; path = url.split('127.0.0.1:%d' % self.port)[1]
        def boom(*a, **k): raise AssertionError('abriu conexao com host fora da lista')
        others = ['http://example.invalid%s' % path, 'http://localhost:%d%s' % (self.port, path), 'http://127.0.0.1:%d%s' % (self.port + 1, path), 'https://127.0.0.1%s' % path,
                  'http://127.0.0.2:%d%s' % (self.port, path), 'http://blpd2.ssl.berkeley.edu%s' % path]
        with mock.patch.object(http.client, 'HTTPConnection', boom), mock.patch.object(http.client, 'HTTPSConnection', boom):
            for u in others:
                with self.assertRaises(B.Parar, msg=u) as cm: net.request('HEAD', u)
                self.assertIn('fora da lista de hosts permitidos', str(cm.exception))
                with self.assertRaises(B.Parar, msg=u) as cm: net.range_get(u, 0, 4095)
                self.assertIn('fora da lista de hosts permitidos', str(cm.exception))
            for no_list in (None, (), []):                                        # sem lista configurada: nenhuma conexao (falha fechada)
                with self.assertRaises(B.Parar, msg=repr(no_list)) as cm: B.Net(pause=0, allowed_hosts=no_list).request('HEAD', url)
                self.assertIn('sem lista de hosts permitidos', str(cm.exception))
            with self.assertRaises(B.Parar): net.request('HEAD', 'http://user:pw@127.0.0.1:%d%s' % (self.port, path))
        self.assertEqual(net.requests, 0)
        st, h, body = net.request('HEAD', url); self.assertEqual(st, 200); self.assertGreater(int(h['content-length']), 0)         # o host do plano passa (loopback real)
        self.assertEqual(len(net.range_get(url, 0, 4095)[0]), 4096)

    def test_redirects_never_followed_and_outside_host_named(self):
        net = self.net(); base = 'http://127.0.0.1:%d' % self.port
        with self.assertRaises(B.Parar) as cm: net.request('HEAD', base + '/redir')
        self.assertIn('redirecionamento 302 para host fora da lista de hosts permitidos (example.invalid:80)', str(cm.exception)); self.assertNotIn('/x', str(cm.exception))
        with self.assertRaises(B.Parar) as cm: net.range_get(base + '/redir', 0, 4095)
        self.assertIn('fora da lista de hosts permitidos (example.invalid:80)', str(cm.exception))
        with self.assertRaises(B.Parar) as cm: net.request('HEAD', base + '/redir_same')            # mesmo host permitido: ainda assim nunca seguido
        self.assertIn('nunca e seguido', str(cm.exception)); self.assertNotIn('fora da lista', str(cm.exception))
        with self.assertRaises(B.Parar) as cm: net.range_get(base + '/redir_same', 0, 4095)
        self.assertIn('nunca e seguido', str(cm.exception))
        for loc in ('http://evil.example/x', '//evil.example/x', '/rel', ''):                       # Location arbitrario (relativo, sem host, vazio): sempre PARAR
            with self.assertRaises(B.Parar, msg=loc): net.refuse_redirect(base + '/a', 301, {'location': loc})
        net.refuse_redirect(base + '/a', 206, {}); net.refuse_redirect(base + '/a', 200, {'location': 'http://evil.example/x'})   # so 3xx e tratado aqui

    def test_cli_net_gets_only_the_plan_hosts(self):
        self.pipeline_ready(); seen = []; RealNet = B.Net
        class Spy(RealNet):
            def __init__(self, *a, **k): seen.append(k.get('allowed_hosts')); RealNet.__init__(self, *a, **k)
        with mock.patch.object(B, 'Net', Spy):
            self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 0)           # loopback REAL: o host do plano passa pela lista
        self.assertEqual(seen, [B.plan_hosts(B.load_plan(self.root))]); self.assertEqual(set(seen[0]), {('http', '127.0.0.1', self.port)})

    def test_phase1_stops_on_redirect_outside_plan_host(self):
        self.pipeline_ready(); plan_p = os.path.join(self.root, 'data/blc1/blc1_fetch_plan.tsv')
        with mock.patch.object(B.Net, 'request', lambda net, m, u, rng=None: net.refuse_redirect(u, 302, {'location': 'http://evil.example/x'})):
            self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 3)

    # ---- item 3: canario invalidado no inicio, ok=false em qualquer excecao, script_sha256
    def test_canary_json_records_script_sha_and_state(self):
        srv = self.ready(); self.assertEqual(self.run_canary(srv), 0)
        c = jl(self.canary_p()); me = B.sha256_file(B.__file__)
        self.assertTrue(c['ok']); self.assertEqual((c['script_sha256'], c['state']), (me, 'completo')); self.assertEqual(B.canary_valid(self.root, 'r')['script_sha256'], me)
        self.assertEqual(self.asides(), [])                                                       # nao havia canario anterior para por de lado
        self.assertFalse(os.path.exists(self.canary_p() + '.tmp'))

    def test_new_canary_run_sets_old_canary_aside_atomically(self):
        srv = self.ready(); self.assertEqual(self.run_canary(srv), 0); old = rd(self.canary_p(), 'rb')
        seen = {}
        orig = B.reassemble_canary
        def spy(*a, **k):
            seen['mid'] = jl(self.canary_p()); return orig(*a, **k)                              # durante o canario o arquivo e o 'in_progress' ok=false
        with mock.patch.object(B, 'reassemble_canary', spy): self.assertEqual(self.run_canary(srv), 0)
        self.assertFalse(seen['mid']['ok']); self.assertEqual(seen['mid']['state'], 'in_progress'); self.assertEqual(seen['mid']['script_sha256'], B.sha256_file(B.__file__))
        a = self.asides(); self.assertEqual(len(a), 1); self.assertEqual(rd(os.path.join(self.root, 'runs/blc1', a[0]), 'rb'), old)    # o antigo ficou la, intacto
        self.assertEqual(self.run_canary(srv), 0); self.assertEqual(len(self.asides()), 2)        # outra rodada: nome novo, nada sobrescrito

    def test_canary_non_parar_exceptions_leave_ok_false_and_phase2_refuses(self):
        srv = self.ready(); self.assertEqual(self.run_canary(srv), 0)
        with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited', '--limit-files', '1'), 0)   # o canario antigo vale
        for exc in (OSError(errno.ENOSPC, 'No space left on device'), PermissionError(errno.EACCES, 'x'), MemoryError(), RuntimeError('bug'), KeyboardInterrupt()):
            self.assertEqual(self.run_canary(srv), 0)                                             # canario valido de novo (ok=true)
            self.assertTrue(jl(self.canary_p())['ok'])
            with mock.patch.object(B, 'reassemble_canary', side_effect=exc):
                with self.assertRaises(type(exc), msg=repr(exc)): self.run_canary(srv)            # nao e Parar: sai com a excecao (traceback), como antes
            c = jl(self.canary_p()); self.assertIs(c['ok'], False, repr(exc)); self.assertEqual(c['state'], 'abortado')
            self.assertIn(exc.__class__.__name__, c['reason']); self.assertNotIn('No space', c['reason'])        # so o nome da classe, nunca a mensagem
            with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited'), 3, repr(exc))
            with self.assertRaises(B.Parar): B.canary_valid(self.root, 'r')

    def test_canary_disk_full_while_saving_keeps_in_progress_invalid(self):
        srv = self.ready(); self.assertEqual(self.run_canary(srv), 0)
        real = B.write_json_atomic; calls = []
        def flaky(path, obj, *a):
            calls.append(obj.get('state'))
            if len(calls) > 1: raise OSError(errno.ENOSPC, 'No space left on device')           # o 1o save (in_progress) passa; todo o resto falha (disco cheio)
            return real(path, obj, *a)
        with mock.patch.object(B, 'write_json_atomic', flaky), self.assertRaises(OSError): self.run_canary(srv)
        c = jl(self.canary_p()); self.assertIs(c['ok'], False); self.assertEqual(c['state'], 'in_progress')    # o ultimo canary.json gravado e o do inicio: ok=false
        with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited'), 3)

    def test_canary_cannot_write_at_all_leaves_no_valid_canary(self):
        srv = self.ready(); self.assertEqual(self.run_canary(srv), 0); before = sorted(os.listdir(self.rawdir)); nreq = len(srv.calls)
        with mock.patch.object(B, 'write_json_atomic', side_effect=OSError(errno.ENOSPC, 'x')), self.assertRaises(OSError): self.run_canary(srv)
        self.assertFalse(os.path.exists(self.canary_p()))                                         # o antigo foi por de lado ANTES; nao existe canario valido
        self.assertEqual(len(self.asides()), 1)
        with self.patched(srv):
            self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited'), 3)
        self.assertEqual(sorted(os.listdir(self.rawdir)), before); self.assertEqual(len(srv.calls), nreq)   # nenhuma requisicao: a falha foi ANTES de ler

    def test_old_canary_invalidated_even_if_rename_fails_or_everything_fails(self):
        srv = self.ready(); self.assertEqual(self.run_canary(srv), 0); real = os.replace
        def no_aside(src, dst):
            if os.path.basename(src) == 'canary.json': raise OSError(errno.EXDEV, 'rename falhou')
            return real(src, dst)
        with mock.patch.object(os, 'replace', no_aside): self.assertEqual(self.run_canary(srv), 0)    # sem rename: sobrescreve no lugar ok=false e o canario novo vale
        self.assertTrue(jl(self.canary_p())['ok'])
        calls = []
        def no_aside_then_fail(path, obj, *a):
            calls.append(obj.get('state'))
            raise OSError(errno.ENOSPC, 'x')
        with mock.patch.object(os, 'replace', no_aside), mock.patch.object(B, 'write_json_atomic', no_aside_then_fail):
            with self.assertRaises(B.Parar) as cm: B.invalidate_canary(self.root)
        self.assertIn('nao consegui invalidar', str(cm.exception))
        with mock.patch.object(os, 'replace', no_aside), mock.patch.object(B, 'write_json_atomic', no_aside_then_fail):
            self.assertEqual(self.run_canary(srv), 3)                                             # nem rename nem sobrescrita: PARAR antes de ler qualquer coisa (rc 3)
        self.assertEqual(calls, ['invalidado', 'invalidado'])

    def test_failed_gate_or_stop_also_invalidates_old_canary(self):
        """commit 14 (N4): portao fechado => PARAR ANTES de mexer no canary.json (nada lido, nada renomeado); uma parada DURANTE a leitura continua invalidando."""
        srv = self.ready(); self.assertEqual(self.run_canary(srv), 0); good = rd(self.canary_p(), 'rb'); n = len(srv.calls)
        with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'canary', '--route-label', 'r'), 3)       # sem --audited: PARAR
        self.assertEqual(rd(self.canary_p(), 'rb'), good); self.assertEqual(self.asides(), []); self.assertEqual(len(srv.calls), n)
        self.assertEqual(self.run_canary(srv), 0); self.assertTrue(jl(self.canary_p())['ok'])
        bad = FakeServer(tamper=[self.url_path_of('canario_Range')]); self.assertEqual(self.run_canary(bad), 3)
        self.assertIs(jl(self.canary_p())['ok'], False)
    def url_path_of(self, role): return [p for p in self.plan if p['role'] == role][0]['url'].split('127.0.0.1:%d' % self.port)[1]

    def test_phase2_requires_canary_from_the_current_script(self):
        srv = self.ready(); self.assertEqual(self.run_canary(srv), 0); good = jl(self.canary_p()); me = B.sha256_file(B.__file__)
        muts = (lambda c: c.pop('script_sha256'), lambda c: c.update(script_sha256='0' * 64), lambda c: c.update(script_sha256='82692f065f4e57711322a21272b6232bcffd8ceec1bd9eaf5e6d3fb2d9be428e'),
                lambda c: c.update(script_sha256=None), lambda c: c.update(script_sha256=me.upper()), lambda c: c.update(state='in_progress'), lambda c: c.pop('state'),
                lambda c: c.update(ok='true'), lambda c: c.update(ok=1))
        for i, mut in enumerate(muts):
            c = json.loads(json.dumps(good)); mut(c); jd(c, self.canary_p())
            with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited'), 3, i)
        jd(good, self.canary_p())
        with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited'), 0)
        with self.assertRaises(B.Parar) as cm: (lambda: (jd(dict(good, script_sha256='1' * 64), self.canary_p()), B.canary_valid(self.root, 'r')))()
        self.assertIn('outro script', str(cm.exception))
        wr(self.canary_p(), '{ nao e json')
        with self.assertRaises(B.Parar): B.canary_valid(self.root, 'r')                           # ilegivel: PARAR, nao traceback

    # ---- item 4: --dry-run falha fechado
    def test_dry_run_fails_closed_with_revoked_or_not_current_script(self):
        me = B.sha256_file(B.__file__); self.notes()
        self.assertEqual(self.run_cli('--dry-run'), 0)
        nt = os.path.join(self.root, 'NOTES.md'); keep = rd(nt)
        with mock.patch.dict(B.REVOKED_FETCH_SHA256, {me: 'teste'}): self.assertEqual(self.run_cli('--dry-run'), 3)             # revogado pelo codigo
        wr(nt, keep + '%s: sha256=%s\n' % (B.FETCH_REVOKED_TAG, me)); self.assertEqual(self.run_cli('--dry-run'), 3)           # revogado pelo NOTES
        wr(nt, keep + '%s: sha256=%s\n' % (B.FETCH_CURRENT_TAG, '2' * 64)); self.assertEqual(self.run_cli('--dry-run'), 3)    # nao e o ATUAL
        wr(nt, '\n'.join(l for l in keep.splitlines() if not l.startswith(B.FETCH_CURRENT_TAG)) + '\n'); self.assertEqual(self.run_cli('--dry-run'), 3)   # sem a linha
        wr(nt, ''); self.assertEqual(self.run_cli('--dry-run'), 3); os.remove(nt); self.assertEqual(self.run_cli('--dry-run'), 3)
        wr(nt, keep); self.assertEqual(self.run_cli('--dry-run'), 0)

    def test_dry_run_process_exit_code_with_revoked_copy(self):
        """processo de verdade: a COPIA do script em <root>/src, revogada no NOTES, faz o --dry-run sair com codigo != 0 (e a boa, 0)."""
        self.notes(); script = os.path.join(self.root, 'src', 'blc1_fetch.py'); nt = os.path.join(self.root, 'NOTES.md'); keep = rd(nt)
        def go():
            r = subprocess.run([sys.executable, script, '--root', self.root, '--rawdir', self.rawdir, '--logdir', self.logdir, '--dry-run'], capture_output=True, text=True, timeout=120)
            return r.returncode, r.stdout, r.stderr
        rc, out, err = go(); self.assertEqual(rc, 0, err); self.assertIn('hosts permitidos', out); self.assertIn('127.0.0.1:%d' % self.port, out)
        wr(nt, keep + '%s: sha256=%s\n' % (B.FETCH_REVOKED_TAG, B.sha256_file(script)))
        rc, out, err = go(); self.assertEqual(rc, 3); self.assertIn('REVOGADO', out + err); self.assertIn('PARAR', err)
        self.assertEqual(err.count('ResourceWarning'), 0)

    # ---- item 5
    def test_helpers_close_files(self):
        p = os.path.join(self.tmp, 'x.txt'); wr(p, 'a\n'); self.assertEqual(B.read_text(p), 'a\n'); self.assertEqual(B.read_bytes(p), b'a\n'); wr(os.path.join(self.tmp, 'j.json'), '{"a": 1}')
        self.assertEqual(B.load_json(os.path.join(self.tmp, 'j.json')), {'a': 1})
        src = rd(B.__file__)
        self.assertEqual([l for l in src.splitlines() if re.search(r'(?<![\w.])open\(', l) and not re.search(r'\bwith open\(', l)], [])    # todo open() do script e em `with`

    def test_revoked_list_has_both_old_scripts(self):
        self.assertEqual(set(B.REVOKED_FETCH_SHA256), {'da65decc85d203d40ad52bdafa452bda0951213910f67c778bebea3ad0665a6e', '82692f065f4e57711322a21272b6232bcffd8ceec1bd9eaf5e6d3fb2d9be428e', self.OLD_C13, T15.OLD_C14})
        self.assertIn('commit 14', B.REVOKED_FETCH_SHA256[self.OLD_C13])
        self.assertIn('commit 13', B.REVOKED_FETCH_SHA256['82692f065f4e57711322a21272b6232bcffd8ceec1bd9eaf5e6d3fb2d9be428e']); self.assertNotIn(B.sha256_file(B.__file__), B.REVOKED_FETCH_SHA256)


    # ---- commit 13: U-1 (Content-Range com total '*'), U-2 (portao AUDITADO estrito) e U-5 (TLS so vale para https)
    # ---- U-1
    def test_u1_content_range_star_or_wrong_total_refused_before_body(self):
        url = self.plan[2]['url']
        for kw, frag in ((dict(bad_cr='star'), "total '*'"), (dict(bad_cr='total'), 'esperado')):
            srv = FakeServer(**kw)
            with self.patched(srv):
                with self.assertRaises(B.Parar, msg=str(kw)) as cm: self.net().range_get(url, 0, 4095, expected_total=len(Handler.files[url.split('127.0.0.1:%d' % self.port)[1]]))
            self.assertIn(frag, str(cm.exception)); self.assertEqual(srv.body_bytes_read, 0, kw)
        srv = FakeServer(bad_cr='star')                                                           # '*' falha mesmo sem expected_total (nenhum caminho aceita total desconhecido)
        with self.patched(srv), self.assertRaises(B.Parar): self.net().range_get(url, 0, 4095)
        with self.patched(FakeServer()):
            body, total = self.net().range_get(url, 0, 4095); self.assertEqual((len(body), total), (4096, len(Handler.files[url.split('127.0.0.1:%d' % self.port)[1]])))
            with self.assertRaises(B.Parar): self.net().range_get(url, 0, 4095, expected_total=12345)       # total exato diferente do esperado
    def test_u1_canary_with_star_total_fails_closed(self):
        srv = self.ready(); self.assertEqual(self.run_canary(srv), 0)
        bad = FakeServer(bad_cr='star'); self.assertEqual(self.run_canary(bad), 3)
        self.assertIs(jl(self.canary_p())['ok'], False)
        cdir = os.path.join(self.rawdir, 'canary'); leftovers = [f for dp, _, fs in os.walk(cdir) for f in fs if f.endswith('.partial')] if os.path.isdir(cdir) else []
        self.assertEqual(leftovers, [])                                                           # nenhum .partial; o .fil do canario BOM anterior nao e tocado por esta falha
    def test_u1_phase2_slices_with_star_total_stop(self):
        srv = self.ready(); self.assertEqual(self.run_canary(srv), 0)
        with self.patched(FakeServer(bad_cr='star')): self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited'), 3)
        self.assertFalse([f for dp, _, fs in os.walk(self.rawdir) for f in fs if f.startswith('int_')])
        with self.patched(FakeServer(bad_cr='total')): self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited'), 3)
        with self.patched(FakeServer()): self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited'), 0)

    # ---- U-2
    OLD_C12 = '82692f065f4e57711322a21272b6232bcffd8ceec1bd9eaf5e6d3fb2d9be428e'
    OLD_C13 = 'dd59f1e37351b4db5f019e4513a1b6d9c5391b9919d00bf53da8e937c6e94c77'
    def strict_ok(self): return B.audit_gate_strict(self.root)
    def test_u2_old_9e_line_alone_does_not_open_canary_or_phase2(self):
        self.pipeline_ready(); srv = FakeServer()
        with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 0)       # com as linhas do formato exato, a fase 1 roda
        self.notes(*self.audit_lines_9e()); ok, why = self.strict_ok(); self.assertFalse(ok); self.assertIn('formato', why)
        n = len(srv.calls)
        with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 3)       # commit 14 (V-5): o 9e sozinho tambem NAO abre a fase 1
        self.assertEqual(self.run_canary(srv), 3); self.assertEqual(len(srv.calls), n); self.assertFalse(os.path.isdir(os.path.join(self.rawdir, 'canary')))
        self.assertFalse(os.path.exists(self.canary_p()))                                          # commit 14 (N4): portao fechado => canary.json nem e criado
        with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited'), 3)
        self.assertEqual(len(srv.calls), n)
    def test_u2_9f_line_with_old_script_sha_does_not_count_for_new_script(self):
        self.pipeline_ready(); srv = FakeServer()
        self.notes(*self.audit_lines(script=self.OLD_C12)); self.assertNotEqual(B.sha256_file(B.__file__), self.OLD_C12)
        ok, why = self.strict_ok(); self.assertFalse(ok); self.assertIn('Kryptos', why); self.assertIn('Voynich', why)
        n = len(srv.calls); self.assertEqual(self.run_canary(srv), 3); self.assertEqual(len(srv.calls), n)
        with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited'), 3)
    def test_u2_each_pin_is_required_and_both_auditors(self):
        self.pipeline_ready(); k, v = self.audit_lines(); pre = B.sha256_file(os.path.join(self.root, 'PREREG.md')); add = B.sha256_file(os.path.join(self.root, B.ADDENDUM_IN_FORCE)); me = B.sha256_file(B.__file__)
        for name, lines in (('so Kryptos', [k]), ('so Voynich', [v]), ('sem sha do script', [l.replace(me, '') for l in (k, v)]), ('sem sha do adendo', [l.replace(add, '') for l in (k, v)]),
                            ('sem sha do PREREG', [l.replace(pre, '') for l in (k, v)]), ('adendo errado', self.audit_lines(addendum='1' * 64)), ('sem AUDITADO', [l.replace('AUDITADO', 'visto') for l in (k, v)]),
                            ('Kryptos duas vezes', [k, k]), ('prereg e adendo sem script', ['- AUDITADO: Elyra Kryptos %s %s' % (pre, add), '- AUDITADO: Elyra Voynich %s %s' % (pre, add)])):
            self.notes(*lines); self.assertFalse(self.strict_ok()[0], name)
        self.notes(k, v); self.assertEqual(self.strict_ok(), (True, 'ok'))                      # a linha que casa os tres shas, das duas, abre
        self.notes(v, k, '- outra linha qualquer'); self.assertTrue(self.strict_ok()[0])
        wr(os.path.join(self.root, 'PREREG.md'), 'mais texto\n', 'a'); self.assertFalse(self.strict_ok()[0])                    # PREREG mudou: nao vale mais
    def test_u2_matching_lines_allow_canary_and_phase2(self):
        srv = self.ready()                                                                          # ready() usa o formato estrito
        self.assertTrue(self.strict_ok()[0]); self.assertEqual(self.run_canary(srv), 0)
        with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited', '--limit-files', '1'), 0)
    def test_u2_kryptos_c12_section10_prose_line_no_longer_counts(self):
        """commit 14 (V-1): a linha em prosa da secao 10 do c12 (3 shas no meio de um texto longo) NAO conta mais, nem com o sha certo; so o formato exato conta."""
        self.pipeline_ready(); pre = B.sha256_file(os.path.join(self.root, 'PREREG.md')); add = B.sha256_file(os.path.join(self.root, B.ADDENDUM_IN_FORCE)); me = B.sha256_file(B.__file__)
        def line(who, script):
            return ('- 2026-12-10 02:00 PT AUDITADO: Elyra %s, sha256 do PREREG.md completo com o 9e %s (inalterado) e do prereg_addenda/ADENDO_9f_BLC1.md %s (documento fora do PREREG.md); '
                    'conferido em clone limpo do commit x. src/blc1_fetch.py %s (BLC1_FETCH_ATUAL; da65decc... REVOGADO). Ressalvas: (1) total "*". Auditoria externa, nao voto.' % (who, pre, add, script))
        self.notes(line('Kryptos', me), line('Voynich', me)); self.assertFalse(self.strict_ok()[0])
        self.notes(line('Kryptos', me), line('Voynich', me), *self.audit_lines()); self.assertTrue(self.strict_ok()[0])      # a prosa pode ficar junto; o que abre e a linha exata
        self.notes(line('Kryptos', self.OLD_C12), line('Voynich', self.OLD_C12)); self.assertFalse(self.strict_ok()[0])
        self.notes(line('Kryptos', me), line('Voynich', self.OLD_C12)); self.assertFalse(self.strict_ok()[0])
    def test_u2_newer_addendum_in_folder_closes_gate(self):
        self.pipeline_ready(); self.notes(*self.audit_lines()); self.assertTrue(self.strict_ok()[0])
        wr(os.path.join(self.root, 'prereg_addenda', 'ADENDO_9g_BLC1.md'), 'adendo novo\n'); ok, why = self.strict_ok(); self.assertFalse(ok); self.assertIn('ADENDO_9g', why)
        self.assertEqual(B.unknown_addenda(self.root), ['ADENDO_9g_BLC1.md (adendo novo)'])
    def test_u2_dry_run_reports_strict_gate_without_failing_on_missing_audit(self):
        import contextlib, io
        self.notes(*self.audit_lines_9e()); o = io.StringIO()
        with contextlib.redirect_stdout(o): self.assertEqual(self.run_cli('--dry-run'), 0)         # falta de AUDITADO e informativa no dry-run (como antes)
        self.assertIn('ESTRITO', o.getvalue()); self.assertIn('formato exato', o.getvalue()); self.assertRegex(o.getvalue(), r'ESTRITO[^\n]*: faltam')
        self.notes(*self.audit_lines()); o = io.StringIO()
        with contextlib.redirect_stdout(o): self.assertEqual(self.run_cli('--dry-run'), 0)
        self.assertRegex(o.getvalue(), r'ESTRITO[^\n]*: ok')

    # ---- U-5
    def test_u5_docs_do_not_claim_tls_protects_the_data_path(self):
        src = rd(B.__file__)
        self.assertNotIn('TLS sempre verificado', src); self.assertIn('NAO protege o caminho real de dados', src)
        import contextlib, io
        self.notes(); o = io.StringIO()
        with contextlib.redirect_stdout(o): self.assertEqual(self.run_cli('--dry-run'), 0)
        self.assertIn('U-5', o.getvalue()); self.assertIn('http puro', o.getvalue()); self.assertIn('NAO protege', o.getvalue())
        self.assertEqual(B.endpoint_of(self.plan[0]['url'])[0], '127.0.0.1')

class T14(_Base):
    """Commit 14: V-1..V-6 da reauditoria da Kryptos e N1..N7 do portao da Firefly ao commit 13 (pedidos (a)..(f) da Kryptos explicitos). So endurece; nenhum dado de BLC1."""
    OLD_C12 = T13.OLD_C12; OLD_C13 = T13.OLD_C13
    patched = T13.patched; canary_p = T13.canary_p; run_canary = T13.run_canary; ready = T13.ready; asides = T13.asides; strict_ok = T13.strict_ok
    def ok_with(self, *lines):
        self.notes(*lines); return self.strict_ok()[0]
    def kv(self, **kw): return self.audit_lines(**kw)

    # ---- V-1 / N2: linha inteira, coluna 0, formato exato
    def test_v1_exact_lines_open_and_format_matches_regex(self):
        self.pipeline_ready(); k, v = self.kv()
        self.assertTrue(B.AUDITADO_RE.fullmatch(k)); self.assertTrue(self.ok_with(k, v)); self.assertTrue(self.ok_with(v, '', '- outra linha', k))
        self.assertFalse(self.ok_with(k.replace('AUDITADO: Kryptos', 'AUDITADO: Elyra Kryptos'), v.replace('AUDITADO: Voynich', 'AUDITADO: Elyra Voynich')))   # commit 15 (G-4): sem "Elyra " opcional
        self.assertFalse(self.ok_with('- ' + k, '- ' + v))                                                                # commit 15 (G-4): sem "- " opcional
        self.assertFalse(self.ok_with(k.replace('AUDITADO: Kryptos', 'AUDITADO:Kryptos'), v))                              # sem espaco (falsificacao da Voynich, W-1)
        self.assertFalse(self.ok_with(k, 'NAO e AUDITADO: Voynich recusa ' + v))
    def test_v1_a_nao_auditado_does_not_count(self):
        self.pipeline_ready(); k, v = self.kv()
        for pre in ('NAO ', 'NÃO ', 'nao ', 'X', '-', '--', '- - ', '-  ', ' - ', '* ', '1. ', '# ', '**', 'NAO-', 'REVOGADO, ex-', '- NAO ', '- REVOGADO '):
            self.assertFalse(self.ok_with(pre + k, pre + v), pre); self.assertFalse(self.ok_with(k, pre + v), pre)
    def test_v1_b_leading_whitespace_does_not_count(self):
        self.pipeline_ready(); k, v = self.kv()
        for ws in (' ', '  ', '    ', '\t', '\u00a0'):
            self.assertFalse(self.ok_with(ws + k, ws + v), repr(ws)); self.assertFalse(self.ok_with(k, ws + v), repr(ws))
    def test_v1_trailing_text_case_or_cr_does_not_count(self):
        self.pipeline_ready(); k, v = self.kv()
        for bad in (v + ' ', v + '.', v + ' -- NAO vale', v + '\r', v.replace('AUDITADO:', 'auditado:'), v.replace('AUDITADO: ', 'AUDITADO:'), v.replace('Voynich', 'voynich'),
                    v.replace('Voynich', 'Voynich2'), v.replace(', ', ',  ', 1), v.replace('Z, PREREG', ' PT, PREREG'), v.replace('2026-12-10T09:31:00Z', '2026-13-40T09:31:00Z'),
                    v.replace('2026-12-10T09:31:00Z', '2026-12-10 09:31'), v.replace('2026-12-10T09:31:00Z', '2026-12-10T09:31Z')):
            self.assertFalse(self.ok_with(k, bad), repr(bad[-40:]))
    def test_v1_c_fenced_comment_or_quote_does_not_count(self):
        self.pipeline_ready(); k, v = self.kv()
        cases = {'cerca ```': ['```', v, '```'], 'cerca ~~~': ['~~~', v, '~~~'], 'cerca com lingua': ['```text', v, '```'], 'cerca recuada': ['   ```', v, '   ```'],
                 'cerca sem fechar': ['```', 'x', v], 'cerca maior': ['````', '```', v, '```', '````x'], 'comentario': ['<!--', v, '-->'], 'comentario na linha': ['<!-- ' + v + ' -->'],
                 'comentario aberto antes': ['texto <!-- abre', v, 'fecha -->'], 'comentario sem fechar': ['<!--', 'x', v], 'citacao': ['> ' + v], 'citacao colada': ['>' + v],
                 'citacao dupla': ['> > ' + v], 'codigo inline': ['`' + v + '`']}
        for name, block in cases.items():
            self.assertFalse(self.ok_with(k, *block), name)
        self.assertTrue(self.ok_with(k, '```', 'AUDITADO: Voynich (exemplo)', '```', v))                     # depois do bloco fechado, a linha exata volta a valer
        self.assertTrue(self.ok_with(k, '<!-- nota -->', v)); self.assertTrue(self.ok_with(k, '<!--', 'x', '-->', v))
        self.assertTrue(self.ok_with('~~~', '```', '~~~', k, v))                                                    # ``` dentro de ~~~ nao fecha nem abre nada
    def test_v1_notes_live_lines_tracker(self):
        L = B.notes_live_lines('a\n```\nb\n```\nc\n<!-- d\ne -->\nf\n<!-- g --> h\ni\n~~~~\nj\n~~~\nk\n~~~~\nl')
        self.assertEqual(L, ['a', 'c', 'f', 'i', 'l'])
    def test_v1_d_old_or_wrong_shas_do_not_count(self):
        self.pipeline_ready()
        for name, kw in (('script dd59f1e3 (commit 13)', dict(script=self.OLD_C13)), ('script 82692f06 (commit 12)', dict(script=self.OLD_C12)),
                         ('script da65decc', dict(script='da65decc85d203d40ad52bdafa452bda0951213910f67c778bebea3ad0665a6e')), ('PREREG errado', dict(prereg='3' * 64)),
                         ('9f errado', dict(addendum='4' * 64)), ('9f = sha do PREREG', dict(addendum=B.sha256_file(os.path.join(self.root, 'PREREG.md'))))):
            self.assertFalse(self.ok_with(*self.kv(**kw)), name)
            k, v = self.kv(); self.assertFalse(self.ok_with(k, self.kv(**kw)[1]), name)                          # uma certa e a outra velha: fechado
        k, v = self.kv(); me = B.sha256_file(B.__file__); pre = B.sha256_file(os.path.join(self.root, 'PREREG.md'))
        self.assertFalse(self.ok_with(k, v.replace(me, me[:63]))); self.assertFalse(self.ok_with(k, v.replace(me, me.upper())))
        self.assertFalse(self.ok_with(k.replace(pre, 'x' + pre[1:]), v))
    def test_v1_f_same_auditor_twice_counts_once(self):
        self.pipeline_ready(); k, v = self.kv(); k2 = self.audit_line('Kryptos', utc='2026-12-10T09:40:00Z')
        self.assertFalse(self.ok_with(k, k)); self.assertFalse(self.ok_with(k, k2)); self.assertFalse(self.ok_with(k, k2, k.replace('Kryptos', 'Kryptos ')))
        ok, why = self.strict_ok(); self.assertIn('Voynich', why); self.assertNotIn('Kryptos,', why.split('formato')[0])
        self.assertEqual(len(B.audited_records(self.root)), 1)
        self.assertFalse(self.ok_with(v, v.replace('09:31', '09:45'))); self.assertTrue(self.ok_with(k, k2, v))
    def test_v1_gate_closed_lines_block_every_phase_cli(self):
        srv = self.ready(); n = len(srv.calls); k, v = self.kv()
        for block in (['NAO ' + k, 'NAO ' + v], ['```', k, v, '```'], ['<!--', k, v, '-->'], ['> ' + k, '> ' + v], [' ' + k, ' ' + v], [k, k]):
            self.notes(*block)
            with self.patched(srv):
                for ph in ('phase1', 'canary', 'phase2'): self.assertEqual(self.run_cli('--phase', ph, '--route-label', 'r', '--audited'), 3, (ph, block[0][:12]))
        self.assertEqual(len(srv.calls), n)
    def test_v1_docs_say_line_is_unauthenticated(self):
        src = rd(B.__file__); self.assertIn('TEXTO SEM AUTENTICACAO', src)
        notes = rd(os.path.join(B.ROOT, 'NOTES.md')); readme = rd(os.path.join(B.ROOT, 'README.md'))
        for t in (notes, readme): self.assertIn('sem autenticação', t); self.assertIn(B.AUDITADO_FORMAT, t)

    # ---- V-5: a fase 1 no portao estrito
    def test_v5_phase1_uses_strict_gate(self):
        self.pipeline_ready(); srv = FakeServer()
        for lines in (self.audit_lines_9e(), self.kv(script=self.OLD_C13), self.kv()[:1]):
            self.notes(*lines)
            with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 3)
        self.assertEqual(srv.calls, [])
        self.notes(*self.kv())
        with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 0)
    def test_v5_dry_run_still_works_and_reports_gate(self):
        import contextlib, io
        for lines, frag in ((self.audit_lines_9e(), 'faltam'), (self.kv(), ': ok')):
            self.notes(*lines); o = io.StringIO()
            with contextlib.redirect_stdout(o): self.assertEqual(self.run_cli('--dry-run'), 0)
            self.assertRegex(o.getvalue(), r'ESTRITO de phase1, canary, phase2 e do adaptador[^\n]*' + re.escape(frag))
            self.assertIn(B.AUDITADO_FORMAT, o.getvalue())
    def test_v5_old_9d7_gate_removed(self):
        self.assertFalse(hasattr(B, 'audit_gate'))                                                 # o portao do 9d.7 (so o PREREG) nao existe mais; adaptador antigo falha no import
        self.assertNotIn('strict=True', rd(B.__file__)); self.pipeline_ready(); self.notes(*self.audit_lines_9e()); self.assertFalse(B.audit_gate_strict(self.root)[0])

    # ---- N1: a fase 1 passa expected_total
    def test_n1_phase1_rejects_wrong_content_range_total(self):
        self.pipeline_ready()
        for kw in (dict(bad_cr='total'), dict(bad_cr='star')):
            with self.patched(FakeServer(**kw)): self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 3, kw)
            self.assertIn('parada: Content-Range', rd(os.path.join(self.root, 'runs/blc1/phase1_report.tsv')).splitlines()[0])
        seen = []; real = B.Net.range_get
        def spy(net, url, a, b, expected_total=None): seen.append(expected_total); return real(net, url, a, b, expected_total=expected_total)
        with self.patched(FakeServer()), mock.patch.object(B.Net, 'range_get', spy): self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 0)
        self.assertTrue(seen); self.assertNotIn(None, seen)

    # ---- N3 / V-2: qualquer outro adendo fecha o portao (pedido (e) da Kryptos incluido)
    def test_n3_any_other_addendum_closes_gate(self):
        self.pipeline_ready(); self.notes(*self.kv()); self.assertTrue(self.strict_ok()[0]); d = os.path.join(self.root, 'prereg_addenda')
        for name in ('ADENDO_9g_BLC1.md', 'adendo_9g_BLC1.md', 'ADENDO_9G_BLC1.md', 'ADENDO_9f2_BLC1.md', 'ADENDO_10_BLC1.md', 'ADENDO_10b_BLC1.md', 'ADENDO_9h.md', 'Adendo_9g.txt', 'ADENDO_9F_BLC1.md',
                     'ADENDO_9g_blc1.md', 'ADENDO_9g', 'ADENDO_9g_BLC1.MD', 'adendo_9g'):
            if os.path.exists(os.path.join(d, name)): continue                                                    # FS sem diferenciar maiusculas (macOS)
            wr(os.path.join(d, name), 'novo\n'); ok, why = self.strict_ok(); self.assertFalse(ok, name); self.assertIn(name, why)
            self.assertEqual(B.unknown_addenda(self.root), ['%s (adendo novo)' % name])
            with self.patched(FakeServer()): self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 3, name)
            os.remove(os.path.join(d, name)); self.assertTrue(self.strict_ok()[0])
        wr(os.path.join(d, 'ADENDO_9e_BLC1.md'), 'mais velho\n'); self.assertTrue(self.strict_ok()[0])                     # os ja conhecidos nao fecham
        wr(os.path.join(d, '.DS_Store'), 'x'); self.assertTrue(self.strict_ok()[0])                                          # so o .DS_Store e ignorado (commit 15: qualquer outro fecha)
    def test_n3_real_repo_has_only_known_addenda(self):
        self.assertEqual(B.unknown_addenda(B.ROOT), [])
        self.assertEqual(sorted(n for n in os.listdir(os.path.join(B.ROOT, 'prereg_addenda')) if n.lower().startswith('adendo')), sorted(B.KNOWN_ADDENDA))

    # ---- N4: o canario confere os portoes antes de mexer no canary.json
    def test_n4_canary_checks_gates_before_touching_canary_json(self):
        srv = self.ready(); self.assertEqual(self.run_canary(srv), 0); good = rd(self.canary_p(), 'rb'); n = len(srv.calls)
        for lines in (self.audit_lines_9e(), ['NAO ' + l for l in self.kv()], self.kv()[:1]):
            self.notes(*lines)
            with mock.patch.object(B, 'invalidate_canary', side_effect=AssertionError('mexeu no canary.json')), mock.patch.object(B, 'write_json_atomic', side_effect=AssertionError('gravou')):
                self.assertEqual(self.run_canary(srv), 3)
            self.assertEqual(rd(self.canary_p(), 'rb'), good); self.assertEqual(self.asides(), [])
        self.notes(*self.kv()); wr(os.path.join(self.root, 'prereg_addenda', 'ADENDO_10_BLC1.md'), 'x\n')
        self.assertEqual(self.run_canary(srv), 3); self.assertEqual(rd(self.canary_p(), 'rb'), good); self.assertEqual(len(srv.calls), n)
        os.remove(os.path.join(self.root, 'prereg_addenda', 'ADENDO_10_BLC1.md'))
        old = B.free_gb; B.free_gb = lambda p: 3.0
        try: self.assertEqual(self.run_canary(srv), 3)
        finally: B.free_gb = old
        self.assertEqual(rd(self.canary_p(), 'rb'), good); self.assertEqual(self.asides(), [])

    # ---- V-3: Location malformado
    def test_v3_malformed_location_is_clean_parar(self):
        net = self.net(); base = 'http://127.0.0.1:%d' % self.port
        for loc in ('http://[bad', 'http://[::1', 'http://a:b:c/', 'http://h:99999/x', 'http://u:p@127.0.0.1:%d/x' % self.port):
            with self.assertRaises(B.Parar, msg=loc) as cm: net.refuse_redirect(base + '/a', 302, {'location': loc})
            self.assertIn('nunca', str(cm.exception))
        with self.assertRaises(B.Parar): B.endpoint_of('http://[bad')
        self.pipeline_ready()
        with mock.patch.object(B.Net, 'request', lambda net, m, u, rng=None: net.refuse_redirect(u, 302, {'location': 'http://[bad'})):
            self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 3)

    # ---- V-4: canary.json sem campos
    def test_v4_canary_json_missing_fields_is_clean_parar(self):
        srv = self.ready(); self.assertEqual(self.run_canary(srv), 0); good = jl(self.canary_p())
        muts = [lambda c, k=k: c.pop(k) for k in ('route_label', 'utc', 'results', 'method', 'deviation_id', 'ok', 'state', 'script_sha256')]
        muts += [lambda c: c.update(utc='ontem'), lambda c: c.update(utc=5), lambda c: c.update(route_label=None), lambda c: c.update(results=['x', 'y']), lambda c: c.update(results={}),
                 lambda c: c['results'][0].pop('md5_expected')]
        for i, mut in enumerate(muts):
            c = json.loads(json.dumps(good)); mut(c); jd(c, self.canary_p())
            with self.assertRaises(B.Parar, msg=i): B.canary_valid(self.root, 'r')
            with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited'), 3, i)
        for raw in ('[]', '"x"', 'null', '{}'):
            wr(self.canary_p(), raw)
            with self.assertRaises(B.Parar, msg=raw): B.canary_valid(self.root, 'r')

    # ---- dd59f1e3 revogado; README (N5/V-6); espacos no fim (N7)
    def test_c13_script_revoked_in_code_and_notes(self):
        self.assertIn(self.OLD_C13, B.REVOKED_FETCH_SHA256); self.assertNotEqual(B.sha256_file(B.__file__), self.OLD_C13)
        notes = rd(os.path.join(B.ROOT, 'NOTES.md'))
        self.assertIn('%s: sha256=%s' % (B.FETCH_REVOKED_TAG, self.OLD_C13), notes.splitlines())
        self.pipeline_ready(); nt = os.path.join(self.root, 'NOTES.md')
        wr(nt, rd(nt) + '%s: sha256=%s\n' % (B.FETCH_CURRENT_TAG, self.OLD_C13)); self.assertTrue(any('REVOGADO' in x for x in B.check_registered(self.root)))
    def test_n5_readme_has_current_shas_and_describes_new_gate(self):
        readme = rd(os.path.join(B.ROOT, 'README.md'))
        for rel in ('src/blc1_fetch.py', 'data/blc1/blc1_fetch_plan.tsv', 'data/blc1/header_reference.tsv', 'src/intermod_pair_fil.py', 'src/build_blc1_plan.py'):
            self.assertIn(B.sha256_file(os.path.join(B.ROOT, rel)), readme, rel)
        self.assertNotIn('md5 (https)', readme); self.assertNotIn('fases md5 (https)', readme); self.assertIn('fase 1', readme); self.assertIn('coluna 0', readme)
    def test_n7_no_trailing_whitespace_in_touched_files(self):
        for rel in ('src/blc1_fetch.py', 'src/cse_realdata_adapter.py', 'tests/test_blc1_fetch.py', 'tests/test_cse_realdata_adapter.py', 'tests/test_cse_offcompleteness.py',
                    'tests/test_intermod_pair_fil.py', 'tests/test_manifest_last_entry.py', 'tools/manifest_last_entry.awk'):
            bad = [i + 1 for i, l in enumerate(rd(os.path.join(B.ROOT, rel)).split('\n')) if l != l.rstrip(' \t')]
            self.assertEqual(bad, [], rel)

    # ---- W-4 (Voynich): PLANO_ATUAL / HEADER_REF_ATUAL, vale a ultima linha valida
    OLD_PLAN_C3 = 'f6addeaf4f97a74d84eeb077eeab220ba59ef7e4a715bfef4ed338db7118ee06'
    def test_w4_plan_and_header_reference_must_be_the_pinned_current(self):
        self.pipeline_ready(); self.assertEqual(B.check_registered(self.root), []); nt = os.path.join(self.root, 'NOTES.md'); keep = rd(nt)
        plan_p = os.path.join(self.root, 'data/blc1/blc1_fetch_plan.tsv'); cur = B.sha256_file(plan_p)
        no_pin = '\n'.join(l for l in keep.splitlines() if not l.startswith('PLANO_ATUAL')) + '\n'
        for name, txt in (('sem PLANO_ATUAL (sha so como texto)', no_pin), ('PLANO_ATUAL velho por ultimo', keep + 'PLANO_ATUAL: sha256=%s\n' % self.OLD_PLAN_C3),
                          ('PLANO_ATUAL ilegivel', keep + 'PLANO_ATUAL: %s\n' % cur), ('PLANO_ATUAL maiusculo', keep + 'PLANO_ATUAL: sha256=%s\n' % cur.upper()),
                          ('HEADER_REF_ATUAL outro', keep + 'HEADER_REF_ATUAL: sha256=%s\n' % ('7' * 64))):
            wr(nt, txt); self.assertTrue(B.check_registered(self.root), name)
            with self.patched(FakeServer()): self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 3, name)
        for name, extra in (('em codigo', '```\nPLANO_ATUAL: sha256=%s\n```\n' % ('5' * 64)), ('em comentario', '<!--\nPLANO_ATUAL: sha256=%s\n-->\n' % ('5' * 64)),
                            ('citacao', '> PLANO_ATUAL: sha256=%s\n' % ('5' * 64)), ('recuada', ' PLANO_ATUAL: sha256=%s\n' % ('5' * 64)), ('lista', '- PLANO_ATUAL: sha256=%s\n' % ('5' * 64))):
            wr(nt, keep + extra); f = B.check_registered(self.root)                                 # commit 15 (K14-1): escondida ou torta nao vale E fecha (PARAR), nunca abre
            self.assertTrue(f, name); self.assertTrue(all('escondida' in x or 'ilegivel' in x for x in f), (name, f))
        wr(nt, no_pin + '- historico do plano %s\n' % cur); self.assertIn('sem a linha PLANO_ATUAL', ' '.join(B.check_registered(self.root)))
        wr(nt, no_pin + 'PLANO_ATUAL: sha256=%s\n' % ('8' * 64) + 'PLANO_ATUAL: sha256=%s\n' % cur); self.assertEqual(B.check_registered(self.root), [])   # vale a ULTIMA
        wr(nt, keep + 'PLANO_ATUAL: sha256=%s\n' % ('8' * 64) + 'PLANO_ATUAL: sha256=%s\n' % cur)                                                        # commit 15 (W-17): o ATUAL substituido nao volta
        self.assertTrue(any('REVOGADO' in x for x in B.check_registered(self.root)))
    def test_w4_restored_commit3_plan_f6addeaf_is_refused(self):
        """o plano do commit 3 (f6addeaf..., que o NOTES real cita como historico) restaurado => PARAR e nenhuma conexao."""
        notes = rd(os.path.join(B.ROOT, 'NOTES.md')); self.assertIn(self.OLD_PLAN_C3, notes)
        self.assertTrue(B.pinned_problems(notes, 'data/blc1/blc1_fetch_plan.tsv', self.OLD_PLAN_C3))
        self.assertEqual(B.pinned_problems(notes, 'data/blc1/blc1_fetch_plan.tsv', B.sha256_file(os.path.join(B.ROOT, 'data/blc1/blc1_fetch_plan.tsv'))), [])
        self.assertEqual(B.pinned_problems(notes, 'data/blc1/header_reference.tsv', B.sha256_file(os.path.join(B.ROOT, 'data/blc1/header_reference.tsv'))), [])
        try:
            old = subprocess.run(['git', '-C', B.ROOT, 'show', 'b290fb0:data/blc1/blc1_fetch_plan.tsv'], capture_output=True, timeout=60).stdout
        except (OSError, subprocess.SubprocessError): old = b''
        # commit 15: sem pular (o CI usa fetch-depth 0): sem o historico do commit 3 o teste FALHA, nunca vira "OK (skipped=1)"
        self.assertEqual(hashlib.sha256(old).hexdigest(), self.OLD_PLAN_C3, 'historico do git sem o commit 3 (checkout raso?): rode num clone completo (fetch-depth 0)')
        d = tempfile.mkdtemp()
        try:
            for rel in ('NOTES.md', 'PREREG.md', 'src/blc1_fetch.py', B.ADAPTER_SCRIPT, B.ADDENDUM_IN_FORCE, 'data/blc1/header_reference.tsv'):
                os.makedirs(os.path.dirname(os.path.join(d, rel)) or d, exist_ok=True); shutil.copy(os.path.join(B.ROOT, rel), os.path.join(d, rel))
            wr(os.path.join(d, 'data/blc1/blc1_fetch_plan.tsv'), old)
            self.assertTrue(any('PLANO_ATUAL' in x for x in B.check_registered(d)))
            def boom(*a, **k): raise AssertionError('abriu conexao')
            with mock.patch.object(http.client, 'HTTPConnection', boom), mock.patch.object(http.client, 'HTTPSConnection', boom):
                rc = B.main(['--root', d, '--rawdir', os.path.join(d, 'raw'), '--logdir', os.path.join(d, 'logs'), '--phase', 'phase1', '--audited'])
            self.assertEqual(rc, 3)
        finally:
            shutil.rmtree(d)
    def test_w4_real_notes_pin_current_plan_and_header_reference(self):
        notes = rd(os.path.join(B.ROOT, 'NOTES.md'))
        for rel, tag in B.PINNED_TAGS.items():
            self.assertEqual(B.pinned_current(notes, tag), (B.sha256_file(os.path.join(B.ROOT, rel)), []), tag)

    # ---- W-5 (Voynich): a fase 2 amarra o relatorio da fase 1 e recalcula os offsets
    def p1_paths(self): return os.path.join(self.root, 'runs/blc1/phase1_report.tsv'), os.path.join(self.root, 'runs/blc1/phase1_binding.json')
    def test_w5_phase1_writes_binding_and_log(self):
        srv = self.ready(); rp, bp = self.p1_paths(); b = jl(bp)
        self.assertEqual(b['report_sha256'], B.sha256_file(rp)); self.assertEqual(b['script_sha256'], B.sha256_file(B.__file__))
        self.assertEqual(b['plan_sha256'], B.sha256_file(os.path.join(self.root, 'data/blc1/blc1_fetch_plan.tsv')))
        self.assertEqual(b['header_ref_sha256'], B.sha256_file(os.path.join(self.root, 'data/blc1/header_reference.tsv')))
        log = rd(os.path.join(self.logdir, B.PHASE1_BINDING_LOG)).splitlines(); self.assertEqual(json.loads(log[-1]), b)
    def test_w5_swapped_or_tampered_report_refused_with_zero_gets(self):
        srv = self.ready(); self.assertEqual(self.run_canary(srv), 0); rp, bp = self.p1_paths(); good_r = rd(rp); good_b = rd(bp)
        def rows_of(txt): return txt.split('\n')
        first_line = [l for l in rows_of(good_r) if l and not l.startswith('#') and not l.startswith('role')][0]
        off_field = [f for f in first_line.split('\t') if f.startswith('W1:')][0]
        ch_c, lo, first, stride, length = [int(x) for x in off_field[3:].split(',')]
        plus4 = 'W1:%d,%d,%d,%d,%d' % (ch_c, lo, first + 4, stride, length)
        def rebind(): b = jl(bp); b['report_sha256'] = B.sha256_file(rp); jd(b, bp)
        cases = [('relatorio trocado (sha != binding)', lambda: wr(rp, good_r.replace(off_field, plus4, 1))),
                 ('offset +4 B, binding refeito', lambda: (wr(rp, good_r.replace(off_field, plus4, 1)), rebind())),
                 ('fch1 forjado, binding refeito', lambda: (wr(rp, good_r.replace('\t%s\t' % first_line.split('\t')[13], '\t%r\t' % (float(first_line.split('\t')[13]) + 0.5), 1)), rebind())),
                 ('tstart forjado (janelas iguais), binding refeito', lambda: (wr(rp, good_r.replace(first_line, '\t'.join(f if i != B.P1_COLS.index('tstart') else repr(float(f) + 1.0) for i, f in enumerate(first_line.split('\t'))), 1)), rebind())),
                 ('janela vazia, binding refeito', lambda: (wr(rp, good_r.replace(off_field, 'W1:indeterminado_borda', 1)), rebind())),
                 ('sem binding', lambda: os.remove(bp)), ('binding ilegivel', lambda: wr(bp, '{x')),
                 ('binding de outro script', lambda: (lambda b: (b.update(script_sha256=self.OLD_C13), jd(b, bp)))(jl(bp))),
                 ('binding sem campo', lambda: (lambda b: (b.pop('plan_sha256'), jd(b, bp)))(jl(bp)))]
        n = len(srv.calls)
        for name, mut in cases:
            wr(rp, good_r); wr(bp, good_b); mut()
            with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited'), 3, name)
            self.assertEqual(len(srv.calls), n, name)
        wr(rp, good_r); wr(bp, good_b)
        with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited', '--limit-files', '1'), 0)
    def test_w5_header_reference_changed_after_phase1_refused(self):
        srv = self.ready(); self.assertEqual(self.run_canary(srv), 0); n = len(srv.calls)
        ref = os.path.join(self.root, 'data/blc1/header_reference.tsv'); wr(ref, rd(ref) + '# comentario novo\n'); self.notes(*self.audit_lines())   # HEADER_REF_ATUAL novo, mas o binding e do antigo
        with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited'), 3)
        self.assertEqual(len(srv.calls), n)
    def test_w5_phase2_requests_only_recomputed_offsets(self):
        srv = self.ready(); self.assertEqual(self.run_canary(srv), 0); n0 = len(srv.calls)
        plan = B.load_plan(self.root); rows, _ = B.apply_reconcile(self.root, B.readable_rows(plan), plan); reqs = B.phase2_requests(self.root, rows, B.load_phase1(self.root))
        want = set()
        for r in rows:
            for tag, first, stride, length, nint in reqs[B.stem_of(r)]:
                for i in range(nint): want.add((B.endpoint3_of(r['url']), r['url'].split('127.0.0.1:%d' % self.port)[1], first + i * stride, first + i * stride + length - 1))
        with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited'), 0)
        got = [c for c in srv.calls[n0:] if c[0] == 'GET']; self.assertTrue(got)
        hl = {r['url'].split('127.0.0.1:%d' % self.port)[1]: int(r['hdr_len_expected']) for r in rows}
        hdr = [c for c in got if c[2]['Range'] == 'bytes=0-%d' % (hl[c[1]] - 1)]; data = [c for c in got if c not in hdr]
        self.assertEqual(sorted(c[1] for c in hdr), sorted(hl)); self.assertEqual(got[:len(hdr)], hdr)          # commit 15 (W-19): 1 releitura do cabecalho por arquivo, ANTES de qualquer dado
        for m, path, h in data:
            a, b = [int(x) for x in h['Range'].split('=')[1].split('-')]
            self.assertIn((('http', '127.0.0.1', self.port), path, a, b), want)
        self.assertEqual(len(data), 2 * len(want))                                             # cada fatia 2x, nada a mais

    # ---- W-10 (Voynich): esquema na lista de hosts
    def test_w10_scheme_is_part_of_the_allowlist(self):
        net = self.net(); path = self.plan[2]['url'].split('127.0.0.1:%d' % self.port)[1]
        def boom(*a, **k): raise AssertionError('abriu conexao')
        with mock.patch.object(http.client, 'HTTPConnection', boom), mock.patch.object(http.client, 'HTTPSConnection', boom):
            with self.assertRaises(B.Parar) as cm: net.request('HEAD', 'https://127.0.0.1:%d%s' % (self.port, path))
            self.assertIn('https://127.0.0.1:%d' % self.port, str(cm.exception))
            real = B.Net(allowed_hosts={('http', 'blpd2.ssl.berkeley.edu', 80)})
            for u in ('https://blpd2.ssl.berkeley.edu:80/x', 'https://blpd2.ssl.berkeley.edu/x', 'http://blpd2.ssl.berkeley.edu:443/x', 'http://blpd2.ssl.berkeley.edu:8080/x'):
                with self.assertRaises(B.Parar, msg=u): real.check_host(u)
            self.assertEqual(real.check_host('http://blpd2.ssl.berkeley.edu/x'), ('blpd2.ssl.berkeley.edu', 80)); self.assertEqual(real.check_host('http://BLPD2.ssl.berkeley.edu:80/x'), ('blpd2.ssl.berkeley.edu', 80))
            for bad in ({('blpd2.ssl.berkeley.edu', 80)}, {('ftp', 'blpd2.ssl.berkeley.edu', 21)}):
                with self.assertRaises(B.Parar, msg=repr(bad)): B.Net(allowed_hosts=bad)
        self.assertEqual(B.plan_hosts(B.load_plan(B.ROOT)), frozenset({('http', 'blpd2.ssl.berkeley.edu', 80)}))           # o plano real

class T15(_Base):
    """Commit 15: W-15..W-21 da Voynich, K14-1..K14-5 da Kryptos e G-2/G-4/G-6 da Firefly ao commit 14 (com as reproducoes delas da W-17, da W-19 e do K14-1). So endurece;
    nenhum dado de BLC1; rede so em camada simulada (FakeServer) ou loopback."""
    OLD_C14 = 'de27615a8de219074416c0a48e0d40387719875bfce1e931917d76c66876f9b7'
    OLD_ADAPTER_C14 = 'c9d18b918a0fe83ed70f87b4d4cbe15d13257384f245299144e5defe0c58ad53'
    OLD_PLAN_C3 = 'f6addeaf4f97a74d84eeb077eeab220ba59ef7e4a715bfef4ed338db7118ee06'
    OLD_REF_C3 = '1a2a1f923a8ff230d5cac073479635ab34f81a633f9687232e079709853a9b75'
    patched = T13.patched; canary_p = T13.canary_p; run_canary = T13.run_canary; ready = T13.ready; strict_ok = T13.strict_ok
    def p1_paths(self): return os.path.join(self.root, 'runs/blc1/phase1_report.tsv'), os.path.join(self.root, 'runs/blc1/phase1_binding.json')
    def ok_with(self, *lines):
        self.notes(*lines); return self.strict_ok()[0]
    def boom(self):
        def boom(*a, **k): raise AssertionError('abriu conexao')
        return mock.patch.object(http.client, 'HTTPConnection', boom), mock.patch.object(http.client, 'HTTPSConnection', boom)
    def phase2(self, srv):
        with self.patched(srv): return self.run_cli('--phase', 'phase2', '--route-label', 'r', '--audited')
    def gets(self, srv, n0):
        """(GETs de cabecalho, GETs de dado) desde n0."""
        hl = {r['url'].split('127.0.0.1:%d' % self.port)[1]: int(r['hdr_len_expected']) for r in self.plan}
        g = [c for c in srv.calls[n0:] if c[0] == 'GET']
        hdr = [c for c in g if c[2].get('Range') == 'bytes=0-%d' % (hl[c[1]] - 1)]
        return hdr, [c for c in g if c not in hdr]
    def forge(self, dch=None, dmhz=None, rebind='report'):
        """reescreve o relatorio da fase 1 com o fch1 deslocado (dch canais ou dmhz MHz) e janelas COERENTES com o fch1 novo; rebind='report' refaz so o sha do relatorio no binding
        (reproducao da Voynich), 'full' refaz tambem os campos por arquivo (reproducao da Kryptos: quem escreve o relatorio escreve o binding inteiro)."""
        rp, bp = self.p1_paths(); lines = rd(rp).split('\n'); hdr = lines[1].split('\t'); ix = {c: i for i, c in enumerate(hdr)}; wi = ix[B.P1_WINCOL]; b = jl(bp)
        for i in range(2, len(lines)):
            r = lines[i].split('\t')
            if not lines[i].strip() or not r[wi]: continue
            foff = float(r[ix['foff']]); fch1 = float(r[ix['fch1']]) + (dmhz if dmhz is not None else -dch * foff)
            r[ix['fch1']] = repr(fch1)
            hd = dict(nchans=int(r[ix['nchans']]), nbits=int(r[ix['nbits']]), nifs=int(r[ix['nifs']]), fch1=fch1, foff=foff)
            w = B.window_offsets(hd, int(r[ix['hdr_len']]), B.F_BLC1, 65536)
            r[wi] = 'W1:%d,%d,%d,%d,%d' % (w['ch_c'], w['lo'], w['first'], w['stride'], w['length']); lines[i] = '\t'.join(r)
            if rebind == 'full': b['files'][r[ix['stem']]].update({'fch1': r[ix['fch1']], B.P1_WINCOL: r[wi]})
        wr(rp, '\n'.join(lines)); b['report_sha256'] = B.sha256_file(rp); jd(b, bp)

    # ---- W-17 / K14-1 / G-4 / G-6: o formato exato e o conjunto auditado inteiro
    def test_w17_g4_format_is_exact_and_regex_is_generated_from_it(self):
        self.pipeline_ready(); k, v = self.audit_lines()
        self.assertTrue(self.ok_with(k, v)); self.assertTrue(B.AUDITADO_RE.fullmatch(k))
        filled = B.AUDITADO_FORMAT.replace('<Kryptos|Voynich>', 'Kryptos').replace('<AAAA-MM-DDTHH:MM:SSZ>', '2026-12-10T09:30:00Z').replace('<64 hex>', 'a' * 64)
        self.assertTrue(B.AUDITADO_RE.fullmatch(filled))                                                         # G-4: o formato impresso casa o regex
        self.assertNotIn('?', B.AUDITADO_RE.pattern); self.assertNotIn('[- ]', B.AUDITADO_FORMAT); self.assertNotIn('Elyra', B.AUDITADO_FORMAT)   # nada opcional
        self.assertEqual([f for f in B.AUDITED_FILES], ['PREREG.md', B.ADDENDUM_IN_FORCE, 'src/blc1_fetch.py', 'src/cse_realdata_adapter.py', B.PLAN_REL, B.REF_REL])
        for rel in ('PREREG.md', 'ADENDO_9f_BLC1.md', 'src/blc1_fetch.py', 'src/cse_realdata_adapter.py', 'data/blc1/blc1_fetch_plan.tsv', 'data/blc1/header_reference.tsv'):
            self.assertIn(rel + ' sha256 <64 hex>', B.AUDITADO_FORMAT)
        c14 = [x.split(', src/cse_realdata_adapter.py')[0] for x in (k, v)]                                      # o formato do commit 14 (5 campos): de proposito, nao vale
        self.assertFalse(self.ok_with(*c14)); self.assertFalse(self.ok_with(k, c14[1]))
        for bad in ('- ' + v, v.replace('AUDITADO: Voynich', 'AUDITADO: Elyra Voynich'), v.replace('09:31:00Z', '09:31Z')):    # G-4 / G-6
            self.assertFalse(self.ok_with(k, bad), bad[:40])
        import contextlib, io
        o = io.StringIO()
        with contextlib.redirect_stdout(o): self.assertEqual(self.run_cli('--dry-run'), 0)
        self.assertIn('formato exato da linha AUDITADO: %s ' % B.AUDITADO_FORMAT, o.getvalue())
    def test_w17_k14_1_each_audited_file_change_closes_gate(self):
        self.pipeline_ready(); k, v = self.audit_lines(); self.assertTrue(self.ok_with(k, v))
        for rel in ('PREREG.md', B.ADDENDUM_IN_FORCE, B.ADAPTER_SCRIPT, B.PLAN_REL, B.REF_REL):
            p = os.path.join(self.root, rel); keep = rd(p, 'rb')
            wr(p, keep + b'# mudado depois da auditoria\n'); self.notes(k, v)          # o fixture ja grava PLANO_ATUAL / HEADER_REF_ATUAL novos; as AUDITADO sao as MESMAS
            ok, why = self.strict_ok(); self.assertFalse(ok, rel); self.assertIn('faltam', why)
            with self.patched(FakeServer()) as _p, self.boom()[0], self.boom()[1]:
                for ph in ('phase1', 'canary', 'phase2'): self.assertEqual(self.run_cli('--phase', ph, '--route-label', 'r', '--audited'), 3, (rel, ph))
            self.assertTrue(self.ok_with(*self.audit_lines()), rel)                     # linhas novas que citam o arquivo novo: abre
            wr(p, keep); self.notes(k, v); self.assertTrue(self.strict_ok()[0], rel)
        os.remove(os.path.join(self.root, B.ADAPTER_SCRIPT)); ok, why = self.strict_ok(); self.assertFalse(ok); self.assertIn('adaptador', why)
    def test_w17_voynich_repro_swapped_plan_with_new_plano_atual_and_same_audit_lines(self):
        """reproducao da Voynich (W-17): plano trocado + PLANO_ATUAL novo + as MESMAS linhas AUDITADO => antes abria; agora fecha, e nenhuma conexao."""
        self.pipeline_ready(); k, v = self.audit_lines(); pp = os.path.join(self.root, B.PLAN_REL)
        wr(pp, rd(pp).replace('127.0.0.1:%d' % self.port, 'outro-host.example:80', 1)); self.notes(k, v)
        self.assertEqual(B.check_registered(self.root), [])                             # o PLANO_ATUAL novo esta la (como na sonda)
        ok, why = self.strict_ok(); self.assertFalse(ok); self.assertIn('faltam', why)
        srv = FakeServer()
        with self.patched(srv), self.boom()[0], self.boom()[1]: self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 3)
        self.assertEqual(srv.calls, [])
    def test_w17_kryptos_repro_plan_moved_to_second_port_after_phase1(self):
        """reproducao da Kryptos (W-17): fase 1 com K+V, depois o plano vai para outra porta de loopback, PLANO_ATUAL novo, as mesmas AUDITADO => antes 8 pedidos ao servidor novo;
        agora rc 3 e 0 pedidos em qualquer porta."""
        srv = self.ready(); k, v = self.audit_lines(); n0 = len(srv.calls); pp = os.path.join(self.root, B.PLAN_REL)
        wr(pp, rd(pp).replace('127.0.0.1:%d' % self.port, '127.0.0.1:%d' % (self.port + 1))); self.notes(k, v)
        self.assertEqual(B.check_registered(self.root), [])
        with self.patched(srv): self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 3)
        self.assertEqual(len(srv.calls), n0)
    def test_w17_revoked_plan_and_header_reference_never_current(self):
        self.pipeline_ready(); self.notes(*self.audit_lines()); self.assertEqual(B.check_registered(self.root), [])
        self.assertIn(self.OLD_PLAN_C3, B.REVOKED_PLAN_SHA256); self.assertIn(self.OLD_REF_C3, B.REVOKED_HEADER_REF_SHA256)
        nt = os.path.join(self.root, 'NOTES.md'); keep = rd(nt)
        for rel, rtag in ((B.PLAN_REL, 'PLANO_REVOGADO'), (B.REF_REL, 'HEADER_REF_REVOGADO')):
            cur = B.sha256_file(os.path.join(self.root, rel))
            wr(nt, keep + '%s: sha256=%s\n' % (rtag, cur)); f = B.check_registered(self.root); self.assertTrue(any('REVOGADO' in x for x in f), (rel, f))
            with self.patched(FakeServer()): self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 3)
            wr(nt, keep + '%s: sha256=xyz\n' % rtag); self.assertTrue(any('ilegivel' in x for x in B.check_registered(self.root)))
        for tag, old in (('PLANO_ATUAL', self.OLD_PLAN_C3), ('HEADER_REF_ATUAL', self.OLD_REF_C3)):
            wr(nt, keep + '%s: sha256=%s\n' % (tag, old)); self.assertTrue(any('REVOGADO' in x for x in B.check_registered(self.root)), tag)
            self.assertTrue(B.pinned_current(B.read_notes(self.root), tag)[1], tag)
    def test_w17_superseded_current_never_comes_back(self):
        """um *_ATUAL substituido por outro e depois reposto (A, B, A) nao vale: um sha antigo nunca volta (script, plano, referencia)."""
        self.pipeline_ready(); self.notes(*self.audit_lines()); nt = os.path.join(self.root, 'NOTES.md'); keep = rd(nt)
        me = B.sha256_file(B.__file__)
        for tag, cur in ((B.FETCH_CURRENT_TAG, me), ('PLANO_ATUAL', B.sha256_file(os.path.join(self.root, B.PLAN_REL))), ('HEADER_REF_ATUAL', B.sha256_file(os.path.join(self.root, B.REF_REL)))):
            wr(nt, keep + '%s: sha256=%s\n%s: sha256=%s\n' % (tag, '9' * 64, tag, cur)); f = B.check_registered(self.root)
            self.assertTrue(any('REVOGADO' in x for x in f), (tag, f))
            with self.patched(FakeServer()): self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 3, tag)
        cur, rev, bad = B.pinned_state('X_ATUAL: sha256=%s\nX_ATUAL: sha256=%s\nX_ATUAL: sha256=%s' % ('1' * 64, '2' * 64, '1' * 64), 'X_ATUAL', 'X_REVOGADO')
        self.assertEqual(cur, '1' * 64); self.assertIn('1' * 64, rev); self.assertIn('2' * 64, rev); self.assertTrue(bad)
        cur, rev, bad = B.pinned_state('X_ATUAL: sha256=%s\nX_ATUAL: sha256=%s\nX_ATUAL: sha256=%s' % ('1' * 64, '2' * 64, '2' * 64), 'X_ATUAL', 'X_REVOGADO')
        self.assertEqual((cur, bad), ('2' * 64, [])); self.assertIn('1' * 64, rev); self.assertNotIn('2' * 64, rev)
    def test_k14_1_every_pin_line_goes_through_the_tracker(self):
        """K14-1 (Kryptos): toda linha *_ATUAL / *_REVOGADO escondida (codigo, comentario, citacao, <pre>, <details>, recuada, item de lista, Unicode parecido) => PARAR;
        nunca abre, nunca fecha em silencio. Vale para BLC1_FETCH, ADAPTADOR, PLANO e HEADER_REF."""
        self.pipeline_ready(); self.notes(*self.audit_lines()); nt = os.path.join(self.root, 'NOTES.md'); keep = rd(nt); h = '5' * 64
        wraps = {'cerca': '```\n%s\n```\n', 'til': '~~~\n%s\n~~~\n', 'comentario': '<!--\n%s\n-->\n', 'comentario na linha': '<!-- %s -->\n', 'citacao': '> %s\n',
                 'citacao preguicosa': '> nota\n%s\n', 'pre': '<pre>\n%s\n</pre>\n', 'details': '<details>\n\n%s\n\n</details>\n', 'div hidden': '<div hidden>\n%s\n</div>\n',
                 'recuada': '    %s\n', 'lista': '- %s\n', 'fullwidth': None, 'cirilico': None, 'largura zero': None, 'crlf': '%s\r\n', 'espaco no fim': '%s \n'}
        for tag in ('BLC1_FETCH_ATUAL', 'BLC1_FETCH_REVOGADO', 'ADAPTADOR_ATUAL', 'ADAPTADOR_REVOGADO', 'PLANO_ATUAL', 'PLANO_REVOGADO', 'HEADER_REF_ATUAL', 'HEADER_REF_REVOGADO'):
            line = '%s: sha256=%s' % (tag, h)
            for name, w in wraps.items():
                txt = {'fullwidth': line.replace(':', '\uff1a', 1) + '\n', 'cirilico': line.replace('A', '\u0410', 1) + '\n', 'largura zero': line.replace('_', '_\u200b', 1) + '\n'}.get(name) or w % line
                wr(nt, keep + txt); f = B.check_registered(self.root)
                self.assertTrue(f, (tag, name)); self.assertTrue(B.pin_tag_problems(B.read_notes(self.root)) or any('ilegivel' in x for x in f), (tag, name))
        wr(nt, keep + 'texto: a linha `PLANO_ATUAL: sha256=<64 hex>` (prosa, sem sha)\n'); self.assertEqual(B.check_registered(self.root), [])    # prosa sem sha nao atrapalha
        wr(nt, keep + '<!--\nPLANO_ATUAL: sha256=%s\n-->\n' % h)
        with self.patched(FakeServer()) as _p:
            for ph in ('phase1', 'canary', 'phase2'): self.assertEqual(self.run_cli('--phase', ph, '--route-label', 'r', '--audited'), 3, ph)
        import contextlib, io
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()): self.assertEqual(self.run_cli('--dry-run'), 3)      # o portao do script tambem fecha
    def test_k14_1_real_notes_pins_are_live_and_new_lines_at_the_end_open(self):
        """NOTES REAL: nenhuma linha *_ATUAL/*_REVOGADO escondida. Numa copia temporaria, o NOTES SEM o bloco das linhas de auditoria do commit 15 (achado pelo TEXTO do
        titulo, sem git: vale tambem num clone raso) deixa o portao estrito FECHADO; duas linhas exatas acrescentadas no fim ABREM (o rastreador nao engole o fim do NOTES).
        No ROOT real, o portao esta aberto se e so se o NOTES tem linhas validas das DUAS auditoras para os seis shas atuais (pelo mesmo parser, sem valor fixo)."""
        notes = rd(os.path.join(B.ROOT, 'NOTES.md'))
        self.assertEqual(B.pin_tag_problems(notes), []); self.assertEqual(B.check_registered(B.ROOT), [])
        want, bad = B.current_set(B.ROOT); self.assertEqual(bad, [])
        found = {who for who, rs in B.audited_records(B.ROOT).items() if any(r == want for r in rs)}
        self.assertEqual(B.audit_gate_strict(B.ROOT)[0], found >= {'Kryptos', 'Voynich'})
        mark = '\n## Linhas de auditoria do commit 15'
        base = notes[:notes.index(mark) + 1] if mark in notes else notes
        d = tempfile.mkdtemp()
        try:
            for rel in ('NOTES.md', 'PREREG.md', 'src/blc1_fetch.py', B.ADAPTER_SCRIPT, B.PLAN_REL, B.REF_REL) + tuple('prereg_addenda/' + n for n in B.KNOWN_ADDENDA):
                os.makedirs(os.path.dirname(os.path.join(d, rel)) or d, exist_ok=True); shutil.copy(os.path.join(B.ROOT, rel), os.path.join(d, rel))
            wr(os.path.join(d, 'NOTES.md'), base)
            self.assertFalse(B.audit_gate_strict(d)[0]); self.assertEqual(B.audited_records(d), {})                # sem as linhas do commit 15: fechado; nenhuma AUDITADO antiga vale
            want_d, bad = B.current_set(d); self.assertEqual((want_d, bad), (want, []))
            utc = B.utc_z(B.now_utc() - datetime.timedelta(minutes=1))
            lines = ['AUDITADO: %s, %s, PREREG.md sha256 %s, ADENDO_9f_BLC1.md sha256 %s, src/blc1_fetch.py sha256 %s, src/cse_realdata_adapter.py sha256 %s, data/blc1/blc1_fetch_plan.tsv sha256 %s, '
                     'data/blc1/header_reference.tsv sha256 %s' % ((who, utc) + want) for who in ('Kryptos', 'Voynich')]
            with open(os.path.join(d, 'NOTES.md'), 'a', encoding='utf-8', newline='') as f: f.write('\n'.join(lines) + '\n')
            self.assertEqual(B.audit_gate_strict(d), (True, 'ok')); self.assertEqual(B.check_registered(d), [])
        finally:
            shutil.rmtree(d)

    # ---- W-15 / G-6: data/hora real, nao futura, nao anterior ao 9f
    def test_w15_timestamp_must_be_real_not_future_not_before_9f(self):
        self.pipeline_ready(); now = B.now_utc()
        k = self.audit_line('Kryptos')
        def v(utc): return self.audit_line('Voynich', utc=utc)
        for utc in ('2026-12-10T09:31Z', '2026-12-10T24:00:00Z', '2026-12-10T09:31:60Z', '2026-02-30T09:31:00Z', '2026-13-10T09:31:00Z', '2099-12-31T23:59:59Z', '2000-01-01T00:00:00Z',
                    '0001-01-01T00:00:00Z', B.utc_z(now + datetime.timedelta(minutes=11)), '2026-12-10T08:21:59Z', '2026-12-10T09:31:00.5Z', '2026-12-10T09:31:00+00:00'):
            self.assertFalse(self.ok_with(k, v(utc)), utc)
        for utc in (B.AUDIT_MIN_UTC, B.utc_z(now), B.utc_z(now + datetime.timedelta(minutes=5)), '2026-12-10T09:31:00Z'):
            self.assertTrue(self.ok_with(k, v(utc)), utc)
        self.assertEqual(B.audit_utc_problem('2026-12-10T09:31:60Z'), 'data/hora inexistente'); self.assertIn('futuro', B.audit_utc_problem('2099-01-01T00:00:00Z'))
        self.assertIn('anterior', B.audit_utc_problem('2026-12-09T23:59:59Z')); self.assertEqual(B.CLOCK_SKEW_S, 600)

    # ---- W-16: <pre>, <details>, bloco HTML e citacao preguicosa nao contam
    def test_w16_html_blocks_and_lazy_quote_do_not_count(self):
        self.pipeline_ready(); k, v = self.audit_lines()
        cases = {'pre': ['<pre>', v, '</pre>'], 'details': ['<details>', '<summary>x</summary>', '', v, '', '</details>'], 'div hidden': ['<div hidden>', v, '</div>'],
                 'details aninhado': ['<details>', '<details>', 'x', '</details>', v, '</details>'], 'pre no meio da linha': ['texto <pre> aqui', v, '</pre>'],
                 'pre sem fechar': ['<pre>', '', 'x', v], 'bloco html ate a linha em branco': ['<custom-tag>', v], 'citacao preguicosa': ['> nota', v],
                 'citacao preguicosa longa': ['> nota', 'mais', v], 'PRE maiusculo': ['<PRE>', v, '</PRE>'], 'script': ['<script>', v, '</script>']}
        for name, block in cases.items():
            self.assertFalse(self.ok_with(k, *block), name)
        self.assertTrue(self.ok_with(k, '<pre>', 'x', '</pre>', v)); self.assertTrue(self.ok_with(k, '> nota', '', v)); self.assertTrue(self.ok_with(k, '<div hidden>x</div>', v))
        self.assertTrue(self.ok_with(k, '<custom-tag>', '', v))
    def test_w16_k17_tracker_units(self):
        L = B.notes_live_lines('a\n<pre>\nb\n\nc\n</pre>\nd\n> q\nlazy\n\ne\n<details>\n<details>\nf\n</details>\ng\n</details>\nh\n<div hidden>x</div>\ni\n<x-y>\nj\n\nk\nx --> y <!-- z\nm\n-->\nn')
        self.assertEqual(L, ['a', 'd', '', 'e', 'h', 'i', '', 'k', 'n'])                                       # K17 da Kryptos: '--> x <!--' na mesma linha reabre o comentario
        self.assertEqual(B.notes_live_lines('a\n<!-- x --> y <!-- z -->\nb'), ['a', 'b'])

    # ---- W-18: canario do futuro
    def test_w18_canary_dated_in_the_future_is_refused(self):
        srv = self.ready(); self.assertEqual(self.run_canary(srv), 0); c = jl(self.canary_p()); now = B.now_utc()
        for dt, ok in ((datetime.timedelta(minutes=5), True), (datetime.timedelta(minutes=11), False), (datetime.timedelta(days=365 * 70), False), (datetime.timedelta(hours=-1), True)):
            c['utc'] = B.utc_z(now + dt); jd(c, self.canary_p())
            if ok: self.assertTrue(B.canary_valid(self.root, 'r'))
            else:
                with self.assertRaises(B.Parar) as cm: B.canary_valid(self.root, 'r')
                self.assertIn('futuro', str(cm.exception))
        c['utc'] = B.utc_z(now + datetime.timedelta(hours=2)); jd(c, self.canary_p())
        n0 = len(srv.calls); self.assertEqual(self.phase2(srv), 3); self.assertEqual(len(srv.calls), n0)

    # ---- W-20: nunca escrever atraves de symlink
    def test_w20_report_binding_logs_and_dirs_symlinks_refused(self):
        self.pipeline_ready(); outside = tempfile.mkdtemp()
        try:
            rp, bp = self.p1_paths()
            for name, link in (('relatorio', rp), ('binding', bp), ('binding .tmp', bp + '.tmp'), ('log do binding', os.path.join(self.logdir, B.PHASE1_BINDING_LOG))):
                tgt = os.path.join(outside, 'alvo'); wr(tgt, 'intocado\n'); os.makedirs(os.path.dirname(link), exist_ok=True); os.symlink(tgt, link)
                with self.patched(FakeServer()): self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 3, name)
                self.assertEqual(rd(tgt), 'intocado\n', name); self.assertTrue(os.path.islink(link), name); os.remove(link)
            rb = os.path.join(self.root, 'runs', 'blc1'); moved = os.path.join(outside, 'blc1'); shutil.move(rb, moved); os.symlink(moved, rb)     # o mesmo conteudo, mas por link
            before = sorted(os.listdir(moved))
            with self.patched(FakeServer()) as _p: self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 3)
            self.assertEqual(sorted(os.listdir(moved)), before); self.assertEqual(sorted(os.listdir(outside)), ['alvo', 'blc1'])
            os.remove(rb); shutil.move(moved, rb)
            with self.patched(FakeServer()): self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 0)       # sem o link, a mesma pasta passa
        finally:
            shutil.rmtree(outside)
    def test_w20_canary_and_reads_through_symlink_refused(self):
        srv = self.ready(); self.assertEqual(self.run_canary(srv), 0); outside = tempfile.mkdtemp()
        try:
            tgt = os.path.join(outside, 'alvo.json'); wr(tgt, rd(self.canary_p())); os.remove(self.canary_p()); os.symlink(tgt, self.canary_p()); before = rd(tgt)
            n0 = len(srv.calls); self.assertEqual(self.run_canary(srv), 3); self.assertEqual(rd(tgt), before); self.assertEqual(len(srv.calls), n0)
            self.assertEqual(self.phase2(srv), 3); self.assertEqual(len(srv.calls), n0)                       # e a fase 2 nao le um canary.json que e link
            os.remove(self.canary_p()); self.assertEqual(self.run_canary(srv), 0)
            rp, bp = self.p1_paths(); t2 = os.path.join(outside, 'rel.tsv'); shutil.move(rp, t2); os.symlink(t2, rp)
            n0 = len(srv.calls); self.assertEqual(self.phase2(srv), 3); self.assertEqual(len(srv.calls), n0)
            os.remove(rp); shutil.move(t2, rp); self.assertEqual(self.phase2(srv), 0)
            stem = B.stem_of(self.plan[2]); sl = os.path.join(self.rawdir, stem, 'W1', 'int_0000.bin'); os.remove(sl); t3 = os.path.join(outside, 'fatia'); wr(t3, 'x')
            os.symlink(t3, sl); lp = os.path.join(self.logdir, 'raw_buffers_blc1_%s.sha256' % stem); keep = rd(lp)
            wr(lp, '\n'.join(l for l in keep.splitlines() if 'int_0000' not in l.split()[1] or 'W1' not in l) + '\n')
            self.assertEqual(self.phase2(srv), 3); self.assertEqual(rd(t3), 'x')                                # a fatia nao e escrita atraves do link
        finally:
            shutil.rmtree(outside)

    # ---- W-21: qualquer adendo depois do 9f, em qualquer grafia e nivel
    def test_w21_any_unknown_entry_in_prereg_addenda_closes_gate(self):
        self.pipeline_ready(); self.notes(*self.audit_lines()); self.assertTrue(self.strict_ok()[0]); d = os.path.join(self.root, 'prereg_addenda')
        new = {'\u0410DENDO_9g_BLC1.md': 'adendo novo', 'ADDENDUM_9g_BLC1.md': 'adendo novo', 'addendum.md': 'adendo novo', 'sub/ADENDO_9g_BLC1.md': 'adendo novo',
               'ADEN\u200bDO_9g.md': 'adendo novo', '\uff21\uff24\uff25\uff2e\uff24\uff2f_9g.md': 'adendo novo', '.ADENDO_9g.md': 'adendo novo', ' ADENDO_9g.md': 'adendo novo',
               'Ad\u0435ndo_9g.md': 'adendo novo', 'ADE\u0301NDO_9g.md': 'adendo novo', '9g_BLC1.md': 'desconhecido', 'README.md': 'desconhecido', 'sub/x.txt': 'desconhecido'}
        for name, kind in new.items():
            p = os.path.join(d, name); os.makedirs(os.path.dirname(p), exist_ok=True); wr(p, 'novo\n')
            ok, why = self.strict_ok(); self.assertFalse(ok, name); u = B.unknown_addenda(self.root); self.assertTrue(any(kind in x for x in u), (name, u))
            with self.patched(FakeServer()): self.assertEqual(self.run_cli('--phase', 'phase1', '--audited'), 3, name)
            os.remove(p)
            if os.path.dirname(name): os.rmdir(os.path.dirname(p))
            self.assertTrue(self.strict_ok()[0], name)
        os.makedirs(os.path.join(d, 'ADENDO_9g')); self.assertFalse(self.strict_ok()[0]); os.rmdir(os.path.join(d, 'ADENDO_9g'))          # pasta vazia tambem fecha
        os.symlink(os.path.join(d, 'ADENDO_9f_BLC1.md'), os.path.join(d, 'ADENDO_9e_BLC1.md')); self.assertFalse(self.strict_ok()[0])          # nome conhecido como symlink
        self.assertIn('symlink', ' '.join(B.unknown_addenda(self.root))); os.remove(os.path.join(d, 'ADENDO_9e_BLC1.md'))
        self.assertEqual(B.addendum_key('\u0410DENDO'), 'adendo'); self.assertEqual(B.addendum_key('\uff21\uff24\uff24\uff25\uff2e\uff24\uff35\uff2d'), 'addendum')
        self.assertEqual(B.unknown_addenda(B.ROOT), [])

    # ---- W-19 / K14-2 / G-2: fase 2 sem tolerancia, cabecalho relido, pedidos so nas janelas exatas
    def test_w19_voynich_repro_rebound_report_with_fch1_shift_zero_gets(self):
        """reproducao da Voynich (W-19): binding refeito (so o sha do relatorio), fch1 deslocado 1000 canais, janelas coerentes => antes rc 0 e 8 GETs deslocados; agora rc 3, 0 GETs."""
        srv = self.ready(); self.assertEqual(self.run_canary(srv), 0); self.forge(dch=1000, rebind='report'); n0 = len(srv.calls)
        self.assertEqual(self.phase2(srv), 3); self.assertEqual(len(srv.calls), n0)
    def test_w19_kryptos_repro_fully_rebound_shift_within_tolerance_zero_data_gets(self):
        """reproducao da Kryptos (K14-2/W-19): +0,0099 MHz (~2595 canais) e o binding INTEIRO refeito (quem escreve runs/ escreve tudo) => antes rc 0 e 8 GETs deslocados; agora a
        releitura do cabecalho (1 Range de hdr_len bytes por arquivo) pega a diferenca: rc 3 e 0 GETs de dado."""
        for kw in (dict(dmhz=0.0099), dict(dch=1000)):
            srv = self.ready(); self.assertEqual(self.run_canary(srv), 0); self.forge(rebind='full', **kw); n0 = len(srv.calls)
            self.assertEqual(self.phase2(srv), 3, kw); hdr, data = self.gets(srv, n0); self.assertEqual(data, [], kw); self.assertLessEqual(len(hdr), 2, kw)
    def test_w19_report_or_binding_fch1_or_window_deviation_zero_gets(self):
        srv = self.ready(); self.assertEqual(self.run_canary(srv), 0); rp, bp = self.p1_paths(); good_r, good_b = rd(rp), rd(bp)
        stem = B.stem_of(self.plan[2])
        def bnd(**up):
            b = jl(bp); b['files'][stem].update(up); jd(b, bp)
        f1 = jl(bp)['files'][stem]['fch1']; w1 = jl(bp)['files'][stem][B.P1_WINCOL]
        cases = (('fch1 da amarracao +1 ulp', lambda: bnd(fch1=repr(float(f1) + abs(float(f1)) * 2.3e-16))), ('fch1 da amarracao como outro texto', lambda: bnd(fch1=f1 + '0')),
                 ('janela da amarracao +4 B', lambda: bnd(**{B.P1_WINCOL: w1.replace(w1.split(',')[2], str(int(w1.split(',')[2]) + 4), 1)})),
                 ('sha do cabecalho da amarracao', lambda: bnd(hdr_sha256='0' * 64)), ('arquivo sem entrada', lambda: (lambda b: (b['files'].pop(stem), jd(b, bp)))(jl(bp))),
                 ('binding sem files', lambda: (lambda b: (b.pop('files'), jd(b, bp)))(jl(bp))), ('relatorio fch1 +1 canal, binding do sha refeito', lambda: self.forge(dch=1, rebind='report')))
        for name, mut in cases:
            wr(rp, good_r); wr(bp, good_b); mut(); n0 = len(srv.calls)
            rc = self.phase2(srv); hdr, data = self.gets(srv, n0)
            self.assertEqual(rc, 3, name); self.assertEqual(data, [], name)
            if name != 'sha do cabecalho da amarracao': self.assertEqual(hdr, [], name)                          # divergencia local: 0 GETs
        wr(rp, good_r); wr(bp, good_b); self.assertEqual(self.phase2(srv), 0)
    def test_w19_server_header_changed_after_phase1_zero_data_gets(self):
        srv = self.ready(); self.assertEqual(self.run_canary(srv), 0); path = self.plan[2]['url'].split('127.0.0.1:%d' % self.port)[1]; f = Handler.files[path]
        h = dict(telescope_id=4, machine_id=0, data_type=1, source_name='SYNTH', tstart=float(B.parse_sigproc(f)[0]['tstart']), tsamp=16.777216, fch1=FCH1 + FOFF, foff=FOFF, nchans=NCH, nbits=32, nifs=1)
        hb = B.build_sigproc(h); self.assertEqual(len(hb), B.parse_sigproc(f)[1]); Handler.files[path] = hb + f[len(hb):]
        n0 = len(srv.calls); self.assertEqual(self.phase2(srv), 3); hdr, data = self.gets(srv, n0); self.assertEqual(data, []); self.assertTrue(hdr)
        h2 = dict(h, fch1=FCH1, source_name='SYNTX'); hb2 = B.build_sigproc(h2); self.assertEqual(len(hb2), len(hb)); Handler.files[path] = hb2 + f[len(hb2):]    # so um campo nao numerico: so o sha pega
        self.assertEqual(B.parse_sigproc(Handler.files[path])[0]['fch1'], B.parse_sigproc(f)[0]['fch1']); self.assertNotEqual(hb2, f[:len(hb2)])
        n0 = len(srv.calls); self.assertEqual(self.phase2(srv), 3); hdr, data = self.gets(srv, n0); self.assertEqual(data, []); self.assertTrue(hdr)
        Handler.files[path] = f; self.assertEqual(self.phase2(srv), 0)
    def test_g2_requests_outside_the_plan_windows_are_refused_even_if_requests_are_wrong(self):
        """G-2 (Firefly) / K9 (Kryptos): o conjunto permitido sai do plano + cabecalho RELIDO, independente dos pedidos; um pedido errado (simulado trocando phase2_requests)
        e recusado antes de qualquer GET de dado. Este teste falha se a checagem for tirada."""
        srv = self.ready(); self.assertEqual(self.run_canary(srv), 0); real = B.phase2_requests
        for shift in (4, -4, 262144):
            def bad(*a, **k): return {s_: [(t, f + shift, st, ln, n) for t, f, st, ln, n in ws] for s_, ws in real(*a, **k).items()}
            n0 = len(srv.calls)
            with mock.patch.object(B, 'phase2_requests', bad): rc = self.phase2(srv)
            hdr, data = self.gets(srv, n0); self.assertEqual(rc, 3, shift); self.assertEqual(data, [], shift)
        def extra(*a, **k):
            out = real(*a, **k); s_ = sorted(out)[0]; t, f, st, ln, n = out[s_][0]; out[s_] = out[s_] + [('W9', f + st * n, st, ln, 1)]; return out
        n0 = len(srv.calls)
        with mock.patch.object(B, 'phase2_requests', extra): self.assertEqual(self.phase2(srv), 3)
        self.assertEqual(self.gets(srv, n0)[1], [])                                           # a fatia extra (fora das janelas do plano) nao foi pedida
        def fewer(*a, **k):
            out = real(*a, **k); s_ = sorted(out)[-1]; out[s_] = out[s_][:-1]; return out
        n0 = len(srv.calls)
        with mock.patch.object(B, 'phase2_requests', fewer): self.assertEqual(self.phase2(srv), 3)           # faltando janela do plano: tambem nao (conjunto exato)
        self.assertEqual(self.gets(srv, n0)[1], [])
        self.assertEqual(self.phase2(srv), 0)
    def test_w19_plan_slices_equal_recomputed_requests(self):
        srv = self.ready(); plan = B.load_plan(self.root); rows, _ = B.apply_reconcile(self.root, B.readable_rows(plan), plan); p1 = B.load_phase1(self.root)
        reqs = B.phase2_requests(self.root, rows, p1)
        for r in rows:
            hd, hl = B.parse_sigproc(Handler.files[r['url'].split('127.0.0.1:%d' % self.port)[1]])
            self.assertEqual(B.plan_slices(r, hd, hl), {(f + i * st, ln) for _t, f, st, ln, n in reqs[B.stem_of(r)] for i in range(n)})
        self.assertIn('hdr_sha256', list(jl(self.p1_paths()[1])['files'].values())[0])

    # ---- revogacoes e docs do commit 15
    def test_c14_script_revoked_and_notes_readme_describe_commit15(self):
        self.assertIn(self.OLD_C14, B.REVOKED_FETCH_SHA256); self.assertIn('commit 15', B.REVOKED_FETCH_SHA256[self.OLD_C14]); self.assertNotIn(B.sha256_file(B.__file__), B.REVOKED_FETCH_SHA256)
        notes = rd(os.path.join(B.ROOT, 'NOTES.md')); readme = rd(os.path.join(B.ROOT, 'README.md'))
        for t in ('BLC1_FETCH_REVOGADO: sha256=' + self.OLD_C14, 'ADAPTADOR_REVOGADO: sha256=' + self.OLD_ADAPTER_C14, 'PLANO_REVOGADO: sha256=' + self.OLD_PLAN_C3,
                  'HEADER_REF_REVOGADO: sha256=' + self.OLD_REF_C3, 'BLC1_FETCH_ATUAL: sha256=' + B.sha256_file(B.__file__), 'ADAPTADOR_ATUAL: sha256=' + B.sha256_file(os.path.join(B.ROOT, B.ADAPTER_SCRIPT))):
            self.assertIn('\n' + t + '\n', notes, t)
        for t in (notes, readme): self.assertIn(B.AUDITADO_FORMAT, t); self.assertIn(B.AUDITADO_RE.pattern, t)
        self.assertIn(B.sha256_file(B.__file__), readme); self.assertIn(B.sha256_file(os.path.join(B.ROOT, B.ADAPTER_SCRIPT)), readme)
        self.assertIn('Commit 15', notes)



if __name__ == '__main__':
    unittest.main(verbosity=1)

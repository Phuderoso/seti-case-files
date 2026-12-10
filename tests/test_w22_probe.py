#!/usr/bin/env python3
"""Testes de tools/w22_header_anchor_probe.py v2 (commit 17): G16-1 (md5 e a tabela registrada), G16-2 (symlink em qualquer componente),
G16-3 (canary.json), G16-4 (O_NOFOLLOW, corrida lstat/open). SO dados SINTETICOS em diretorios temporarios: nenhum byte de BLC1, nenhuma rede.
Commit 17: fora do CI. Commit 18: esta no .github/workflows/repro.yml (MIN_W22_PROBE); roda com `python3 tests/test_w22_probe.py`.
Para o teste de mutantes, a variavel de ambiente W22_PROBE_FILE aponta para uma copia mutada da sonda (padrao: tools/w22_header_anchor_probe.py)."""
import contextlib, gc, hashlib, importlib.util, io, json, os, shutil, struct, subprocess, sys, tempfile, unittest, warnings
from unittest import mock
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
PROBE = os.environ.get('W22_PROBE_FILE') or os.path.join(ROOT, 'tools', 'w22_header_anchor_probe.py')
_spec = importlib.util.spec_from_file_location('w22probe', PROBE); probe = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(probe)

A, B = 'blc03_SINT_A_2019-04-29T00:00:01.000', 'blc03_SINT_B_2019-04-29T00:00:02.000'
HEAD_COLS = 'role\tband\tstem\tmd5_mac\tmd5_box\tmd5_commit2\tsize_mac\tsize_box\tstatus\tflag\tintegrity_label'


def sha(b): return hashlib.sha256(b).hexdigest()
def md5(b): return hashlib.md5(b).hexdigest()


def sig_header(name):
    def s(t): return struct.pack('<i', len(t)) + t.encode('ascii')
    return s('HEADER_START') + s('source_name') + s(name) + s('nchans') + struct.pack('<i', 8) + s('tsamp') + struct.pack('<d', 1.0) + s('HEADER_END')


def table(rows, other='x'):
    t = [HEAD_COLS]
    for role, stem, m in rows: t.append('\t'.join([role, 'blc03', stem, m, m, m, '1', '1', 'aceito_3_fontes', '', '']))
    t.append('\t'.join(['cadenceA', 'blc03', 'blc03_OUTRO_' + other, 'f' * 32, 'f' * 32, 'f' * 32, '1', '1', 'aceito_3_fontes', '', '']))
    return '\n'.join(t) + '\n'


class _SemVazamento(unittest.TestCase):
    def setUp(self):
        self._wctx = warnings.catch_warnings(record=True); self._wlog = self._wctx.__enter__(); warnings.simplefilter('always', ResourceWarning)
        self.tmp = tempfile.mkdtemp(prefix='w22t-'); self._old_sha = probe.RECONCILE_SHA256
    def tearDown(self):
        probe.RECONCILE_SHA256 = self._old_sha; shutil.rmtree(self.tmp, ignore_errors=True)
        gc.collect(); self._wctx.__exit__(None, None, None)
        rw = ['%s:%s %s' % (os.path.basename(w.filename), w.lineno, w.message) for w in self._wlog if issubclass(w.category, ResourceWarning)]
        self.assertEqual(rw, [], 'ResourceWarning (arquivo nao fechado)')


class _Mundo(_SemVazamento):
    """mundo sintetico: plano com 2 canarios, .fil remontados, binding, canary.json, tabela registrada (com o sha pinado trocado pelo do sintetico) e a tabela de runs."""
    def setUp(self):
        super().setUp()
        self.root = os.path.join(self.tmp, 'root'); self.raw = os.path.join(self.root, 'blc1_raw')
        self.hdr = {}; self.fil = {}
        for s in (A, B):
            self.hdr[s] = sig_header(s); self.fil[s] = self.hdr[s] + (s.encode() * 40)
            self.w(os.path.join('blc1_raw', 'canary', s + '.fil'), self.fil[s])
        self.w('data/blc1/blc1_fetch_plan.tsv', ('# plano sintetico\nrole\turl\ncadenceA\thttp://h/blc03_OUTRO.fil\ncanario_GET_inteiro\thttp://h/%s.fil\ncanario_Range\thttp://h/%s.fil\n' % (A, B)).encode())
        self.set_binding({s: dict(hdr_sha256=sha(self.hdr[s]), hdr_len=len(self.hdr[s])) for s in (A, B)})
        self.set_canary()
        self.reg_txt = table([('canario_GET_inteiro', A, md5(self.fil[A])), ('canario_Range', B, md5(self.fil[B]))])
        self.w(probe.RECONCILE_REGISTERED, self.reg_txt.encode()); probe.RECONCILE_SHA256 = sha(self.reg_txt.encode())
        self.w('runs/blc1/md5_reconcile.tsv', self.reg_txt.encode())
    def w(self, rel, data):
        p = os.path.join(self.root, *rel.split('/')); os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'wb') as f: f.write(data)
        return p
    def set_binding(self, files): self.w('runs/blc1/phase1_binding.json', json.dumps(dict(files=files)).encode())
    def entry(self, s, **kw):
        m = md5(self.fil.get(s, b'')); e = dict(stem=s, mode='range', result='ok', md5_ok=True, md5=m, md5_obtained=m, md5_expected=m, full_get=False); e.update(kw); return e
    def set_canary(self, results=None, **kw):
        c = dict(ok=True, state='completo', method='range', results=results if results is not None else [self.entry(A), self.entry(B)]); c.update(kw)
        self.w('runs/blc1/canary.json', json.dumps(c).encode())
    def run_probe(self, *extra, **kw):
        out = io.StringIO()
        with contextlib.redirect_stdout(out): rc = probe.main(['--root', self.root] + list(extra))
        return rc, out.getvalue()
    def snapshot(self):
        s = {}
        for d, _, fs in os.walk(self.tmp):
            for f in fs:
                p = os.path.join(d, f)
                if not os.path.islink(p):
                    with open(p, 'rb') as fh: s[p] = sha(fh.read())
        return s
    def mv_link(self, rel):
        """troca o componente `rel` (arquivo ou diretorio) por um symlink para uma copia dele fora da raiz."""
        p = os.path.join(self.root, *rel.split('/')); out = os.path.join(self.tmp, 'fora_' + rel.replace('/', '_'))
        shutil.move(p, out); os.symlink(out, p)


class TestFelizEG16_1(_Mundo):
    def test_caminho_feliz_com_tabela_de_runs_rc0_e_imprime_sha(self):
        rc, out = self.run_probe()
        self.assertEqual(rc, 0, out); self.assertIn('sha256 do arquivo de md5 usado: ' + sha(self.reg_txt.encode()), out); self.assertIn('runs/blc1/md5_reconcile.tsv', out)
        self.assertEqual(out.count('\nOK '), 2)
    def test_sem_tabela_de_runs_usa_a_copia_registrada_rc0(self):
        os.remove(os.path.join(self.root, 'runs', 'blc1', 'md5_reconcile.tsv'))
        rc, out = self.run_probe(); self.assertEqual(rc, 0, out)
        self.assertIn('(copia registrada)', out); self.assertIn('sha256 do arquivo de md5 usado: ' + probe.RECONCILE_SHA256, out)
    def test_arquivo_de_md5_lixo_rc3(self):
        for junk in (b'lixo qualquer\n', b'', b'\x00\xff\xfe', ('\t'.join(['role', 'stem']) + '\n' + 'x\t' + A + '\n').encode()):
            with self.subTest(junk=junk[:12]):
                self.w('runs/blc1/md5_reconcile.tsv', junk)
                rc, out = self.run_probe(); self.assertEqual(rc, 3, out); self.assertIn('nao e reconhecida como a tabela', out)
                self.assertNotIn('W-22: os 2 canarios ancoram', out)
    def test_arquivo_de_md5_com_sha_errado_rc3(self):
        # mesmo cabecalho e MESMOS md5 dos canarios, so outra linha mudou: sha256 != registrado
        self.w('runs/blc1/md5_reconcile.tsv', table([('canario_GET_inteiro', A, md5(self.fil[A])), ('canario_Range', B, md5(self.fil[B]))], other='trocada').encode())
        rc, out = self.run_probe(); self.assertEqual(rc, 3, out); self.assertIn('conteudo alterado', out)
    def test_md5_do_canario_na_tabela_de_runs_difere_da_copia_registrada_rc3(self):
        self.w('runs/blc1/md5_reconcile.tsv', table([('canario_GET_inteiro', A, 'a' * 32), ('canario_Range', B, md5(self.fil[B]))]).encode())
        rc, out = self.run_probe(); self.assertEqual(rc, 3, out); self.assertIn('!= copia registrada', out)
    def test_tabela_de_runs_sem_o_canario_rc3(self):
        self.w('runs/blc1/md5_reconcile.tsv', table([('canario_Range', B, md5(self.fil[B]))]).encode())
        rc, out = self.run_probe(); self.assertEqual(rc, 3, out); self.assertIn('ausente/nao aceito', out)
    def test_copia_registrada_com_sha_errado_rc3_mesmo_com_tabela_de_runs_igual(self):
        bad = (self.reg_txt + 'adulterada\n').encode(); self.w(probe.RECONCILE_REGISTERED, bad); self.w('runs/blc1/md5_reconcile.tsv', bad)
        rc, out = self.run_probe(); self.assertEqual(rc, 3, out); self.assertIn('copia registrada da reconciliacao com sha256', out)
    def test_sem_copia_registrada_rc3(self):
        os.remove(os.path.join(self.root, *probe.RECONCILE_REGISTERED.split('/')))
        rc, out = self.run_probe(); self.assertEqual(rc, 3, out); self.assertIn('ausente', out)
    def test_copia_registrada_real_do_repositorio_tem_o_sha_do_NOTES_e_os_md5_dos_canarios(self):
        p = os.path.join(ROOT, *probe.RECONCILE_REGISTERED.split('/'))
        with open(p, 'rb') as f: b = f.read()
        self.assertEqual(sha(b), '6141347c5a6f4c6f6c4ac317f82941c88dbdf583a20d188ebc0d54bb3425e28a')
        m = probe.accepted_md5(probe.table_rows(b.decode('utf-8')))
        self.assertEqual(m['blc03_ProxCen_S_2019-04-29T12:58:19.000'], '99a8ee06cb629e7074c55ac13153770f')
        self.assertEqual(m['blc03_J1644-4559_S_2019-04-29T14:31:11.000'], '7a141921d00835d2286d1c8f560db8ea')
        self.assertEqual(self._old_sha, '6141347c5a6f4c6f6c4ac317f82941c88dbdf583a20d188ebc0d54bb3425e28a')   # a constante da sonda (antes do setUp trocar pela do sintetico)
        self.assertEqual(probe.RECONCILE_REGISTERED, 'data/blc1/phase1_actions_48485660934/runs/blc1/md5_reconcile.tsv')


class TestSymlinkG16_2(_Mundo):
    def test_runs_symlink_recusado(self):
        self.mv_link('runs'); rc, out = self.run_probe(); self.assertEqual(rc, 3, out); self.assertIn('symlink recusado: runs', out)
    def test_runs_blc1_symlink_recusado(self):
        self.mv_link('runs/blc1'); rc, out = self.run_probe(); self.assertEqual(rc, 3, out); self.assertIn('symlink recusado: runs', out)
    def test_raw_canary_symlink_recusado_rawdir_padrao(self):
        self.mv_link('blc1_raw/canary'); rc, out = self.run_probe(); self.assertEqual(rc, 3, out); self.assertIn('symlink recusado: blc1_raw', out)
    def test_blc1_raw_symlink_recusado(self):
        self.mv_link('blc1_raw'); rc, out = self.run_probe(); self.assertEqual(rc, 3, out); self.assertIn('symlink recusado: blc1_raw', out)
    def test_raw_canary_symlink_recusado_rawdir_fora_da_raiz(self):
        raw2 = os.path.join(self.tmp, 'raw2'); os.makedirs(raw2); shutil.copytree(os.path.join(self.raw, 'canary'), os.path.join(self.tmp, 'canary_real'))
        os.symlink(os.path.join(self.tmp, 'canary_real'), os.path.join(raw2, 'canary'))
        rc, out = self.run_probe('--rawdir', raw2); self.assertEqual(rc, 3, out); self.assertIn('symlink recusado: canary', out)
    def test_rawdir_fora_da_raiz_sem_link_rc0(self):
        raw2 = os.path.join(self.tmp, 'raw2'); shutil.copytree(self.raw, raw2)
        rc, out = self.run_probe('--rawdir', raw2); self.assertEqual(rc, 0, out)
    def test_arquivo_final_e_diretorios_de_dados_symlink_recusados(self):
        for rel in ('blc1_raw/canary/%s.fil' % A, 'runs/blc1/canary.json', 'runs/blc1/phase1_binding.json', 'runs/blc1/md5_reconcile.tsv', 'data', 'data/blc1/blc1_fetch_plan.tsv'):
            with self.subTest(rel=rel):
                self.mv_link(rel); rc, out = self.run_probe(); self.assertEqual(rc, 3, out); self.assertIn('symlink recusado', out)
                p = os.path.join(self.root, *rel.split('/')); out_p = os.readlink(p); os.remove(p); shutil.move(out_p, p)   # desfaz para o proximo caso
    def test_corrida_lstat_open_arquivo_O_NOFOLLOW(self):
        # simula a troca do arquivo por um link DEPOIS do lstat: o lstat "mente" (segue o link), so o O_NOFOLLOW do open recusa
        self.mv_link('blc1_raw/canary/%s.fil' % A)
        with mock.patch.object(probe, 'os', _OsLstatCego()):
            rc, out = self.run_probe()
        self.assertEqual(rc, 3, out); self.assertIn('symlink recusado ou ilegivel', out); self.assertNotIn('W-22: os 2 canarios ancoram', out)
    def test_corrida_lstat_open_diretorio_O_NOFOLLOW(self):
        for rel in ('runs', 'blc1_raw/canary'):
            with self.subTest(rel=rel):
                self.mv_link(rel)
                with mock.patch.object(probe, 'os', _OsLstatCego()):
                    rc, out = self.run_probe()
                self.assertEqual(rc, 3, out); self.assertIn('symlink recusado ou ilegivel', out)
                p = os.path.join(self.root, *rel.split('/')); out_p = os.readlink(p); os.remove(p); shutil.move(out_p, p)


class _OsLstatCego:
    """proxy do modulo os em que lstat SEGUE links (simula a corrida: o componente era comum no lstat e virou link antes do open)."""
    def __init__(self):
        self.lstat = lambda p, dir_fd=None: os.stat(p, dir_fd=dir_fd)
        self.supports_dir_fd = set(os.supports_dir_fd) | {self.lstat}
    def __getattr__(self, n): return getattr(os, n)


class TestCanaryJsonG16_3(_Mundo):
    def falha(self, frag=None):
        rc, out = self.run_probe(); self.assertEqual(rc, 3, out)
        if frag: self.assertIn(frag, out)
        self.assertNotIn('W-22: os 2 canarios ancoram', out)
    def test_results_vazio_ou_sem_entrada_para_um_canario(self):
        self.set_canary(results=[]); self.falha('canary.json com 0 entradas')
        self.set_canary(results=[self.entry(A)]); self.falha('canary.json com 1 entradas')
        self.set_canary(results=[self.entry(A), self.entry('outro_stem')]); self.falha('sem entrada para o canario')
    def test_entrada_duplicada(self):
        self.set_canary(results=[self.entry(A), self.entry(A)]); self.falha('entrada duplicada')
    def test_ok_false_com_entradas_md5_ok_true(self):
        self.set_canary(ok=False); self.falha('ok != true')
    def test_state_falhou_e_outros_estados_com_ok_true(self):
        for st in ('falhou', 'abortado', 'in_progress', 'invalidado', None):
            with self.subTest(state=st): self.set_canary(state=st); self.falha('state != completo')
    def test_md5_ok_false_ou_result_falha(self):
        self.set_canary(results=[self.entry(A, md5_ok=False), self.entry(B)]); self.falha('md5_ok=False')
        self.set_canary(results=[self.entry(A), self.entry(B, result='falha')]); self.falha("result='falha'")
        self.set_canary(results=[self.entry(A, md5_ok='true'), self.entry(B)]); self.falha('md5_ok=')
    def test_md5_do_canary_json_difere_do_arquivo_mesmo_com_md5_ok_true(self):
        for k in ('md5_obtained', 'md5', 'md5_expected'):
            with self.subTest(k=k): self.set_canary(results=[self.entry(A, **{k: 'b' * 32}), self.entry(B)]); self.falha('nao confirma o md5')
    def test_canary_json_sem_md5_obtido(self):
        e = self.entry(A); del e['md5'], e['md5_obtained']; self.set_canary(results=[e, self.entry(B)]); self.falha('sem md5 obtido')
    def test_method_errado_e_formatos_ruins(self):
        self.set_canary(method='get'); self.falha('method != range')
        self.set_canary(results='x'); self.falha('sem results')
        self.set_canary(results=[1, 2]); self.falha('sem results')
        self.w('runs/blc1/canary.json', b'[1,2]'); self.falha('nao e um objeto')
        self.w('runs/blc1/canary.json', b'{nao json'); self.falha()
    def test_sem_canary_json(self):
        os.remove(os.path.join(self.root, 'runs', 'blc1', 'canary.json')); self.falha('ausente')


class TestRegressaoV1(_Mundo):
    def falha(self, frag):
        rc, out = self.run_probe(); self.assertEqual(rc, 3, out); self.assertIn(frag, out); self.assertNotIn('W-22: os 2 canarios ancoram', out)
    def test_cabecalho_da_fase1_diferente_rc3(self):
        self.set_binding({A: dict(hdr_sha256='0' * 64, hdr_len=len(self.hdr[A])), B: dict(hdr_sha256=sha(self.hdr[B]), hdr_len=len(self.hdr[B]))}); self.falha('W-22')
    def test_hdr_len_diferente_rc3(self):
        self.set_binding({A: dict(hdr_sha256=sha(self.hdr[A]), hdr_len=len(self.hdr[A]) + 1), B: dict(hdr_sha256=sha(self.hdr[B]), hdr_len=len(self.hdr[B]))}); self.falha('hdr_len do canario')
    def test_arquivo_remontado_adulterado_rc3(self):
        with open(os.path.join(self.raw, 'canary', A + '.fil'), 'ab') as f: f.write(b'x')
        self.falha('md5 do arquivo remontado')
    def test_canario_ausente_rc3(self):
        os.remove(os.path.join(self.raw, 'canary', B + '.fil')); self.falha('ausente')
    def test_binding_sem_files_rc3(self):
        self.w('runs/blc1/phase1_binding.json', b'{}'); self.falha('sem os campos por arquivo')
    def test_plano_sem_dois_canarios_rc3(self):
        self.w('data/blc1/blc1_fetch_plan.tsv', ('role\turl\ncanario_Range\thttp://h/%s.fil\n' % B).encode()); self.falha('plano sem os 2 canarios')
    def test_a_sonda_nao_escreve_nada(self):
        antes = self.snapshot(); rc, _ = self.run_probe(); self.assertEqual(rc, 0); self.assertEqual(self.snapshot(), antes)
        self.mv_link('runs'); self.run_probe()


class TestCommit18Malformados(_Mundo):
    """commit 18: G17-1/V17-1 (tudo malformado => rc 3, nunca rc 1/traceback), G17-2/V17-3 (sha256 minusculo, 64 hex), V17-2 (stems distintos), V17-4 (chave JSON duplicada)."""
    def cli(self):
        """roda o main no MESMO processo (a copia registrada sintetica tem o sha pinado trocado em memoria); devolve (rc, stdout)."""
        return self.run_probe()
    def rc3_sem_traceback(self, res, frag=None):
        rc, out = res
        self.assertEqual(rc, 3, out)
        self.assertNotIn('W-22: os 2 canarios ancoram', out)
        if frag: self.assertIn(frag, out)
    def binding_bytes(self, b): self.w('runs/blc1/phase1_binding.json', b)
    def bind(self, **kw):
        f = {s: dict(hdr_sha256=sha(self.hdr[s]), hdr_len=len(self.hdr[s])) for s in (A, B)}; f[A].update(kw)
        self.binding_bytes(json.dumps(dict(files=f)).encode())

    # G17-1 / V17-1: os quatro casos conhecidos
    def test_hdr_len_sobrescrito_rc3(self):
        self.bind(hdr_len='\u00b2'); self.rc3_sem_traceback(self.cli(), 'digitos ASCII')
    def test_hdr_len_outros_nao_ascii_e_tipos_rc3(self):
        for v in ('\u0661\u0662', '12a', '-5', ' 12', '1e3', True, 1.5, [1]):
            with self.subTest(v=v): self.bind(hdr_len=v); self.rc3_sem_traceback(self.cli())
    def test_hdr_len_texto_de_digitos_ascii_e_inteiro_rc0(self):
        for v in (str(len(self.hdr[A])), len(self.hdr[A])):
            with self.subTest(v=v): self.bind(hdr_len=v); p = self.cli(); self.assertEqual(p[0], 0, p[1])
    def test_hdr_sha256_numerico_ou_lista_rc3(self):
        for v in (12345678901234567890, ['a'], {'a': 1}, True):
            with self.subTest(v=v): self.bind(hdr_sha256=v); self.rc3_sem_traceback(self.cli(), 'nao e texto')
    def test_stem_nao_hashable_no_canary_json_rc3(self):
        for v in (['x'], {'a': 1}, 7, None):
            with self.subTest(v=v):
                self.set_canary(results=[self.entry(A, stem=v), self.entry(B)]); self.rc3_sem_traceback(self.cli(), 'stem nao e texto')
    def test_json_profundo_rc3(self):
        for rel in ('runs/blc1/canary.json', 'runs/blc1/phase1_binding.json'):
            with self.subTest(rel=rel):
                self.set_canary(); self.setUp_binding_reset()
                self.w(rel, b'[' * 200000 + b']' * 200000); self.rc3_sem_traceback(self.cli(), 'JSON aninhado demais')
    def setUp_binding_reset(self):
        self.set_binding({s: dict(hdr_sha256=sha(self.hdr[s]), hdr_len=len(self.hdr[s])) for s in (A, B)})

    # guarda no topo
    def test_guarda_no_topo_qualquer_excecao_inesperada_rc3_e_uso_errado_rc2(self):
        for exc in (RuntimeError('boom'), TypeError('t'), RecursionError('r'), MemoryError(), KeyError('k')):
            with self.subTest(exc=type(exc).__name__):
                def boom(a, exc=exc): raise exc
                out = io.StringIO()
                with mock.patch.object(probe, '_anchor_check', boom), contextlib.redirect_stdout(out): rc = probe.main(['--root', self.root])
                self.assertEqual(rc, 3, out.getvalue()); self.assertIn('erro inesperado na conferencia da ancora', out.getvalue()); self.assertIn('NAO ancorado', out.getvalue())
        out = io.StringIO()
        with contextlib.redirect_stderr(out), self.assertRaises(SystemExit) as cm: probe.main(['--opcao-inexistente'])
        self.assertEqual(cm.exception.code, 2)

    # G17-2 / V17-3
    def test_hdr_sha256_em_maiusculas_igual_rc0(self):
        self.bind(hdr_sha256=sha(self.hdr[A]).upper()); p = self.cli(); self.assertEqual(p[0], 0, p[1])
    def test_hdr_sha256_em_maiusculas_diferente_rc3(self):
        self.bind(hdr_sha256=('0' * 64).replace('0', 'A', 1)); self.rc3_sem_traceback(self.cli(), 'W-22')
    def test_hdr_sha256_nao_64_hex_rc3(self):
        for v in (sha(self.hdr[A])[:63], sha(self.hdr[A]) + '0', 'g' * 64, ' ' + sha(self.hdr[A])[1:]):
            with self.subTest(v=v): self.bind(hdr_sha256=v); self.rc3_sem_traceback(self.cli(), 'nao e um sha256 de 64 hex')

    # V17-2
    def test_plano_com_os_dois_canarios_no_mesmo_stem_rc3(self):
        self.w('data/blc1/blc1_fetch_plan.tsv', ('role\turl\ncanario_GET_inteiro\thttp://h/%s.fil\ncanario_Range\thttp://h/%s.fil\n' % (A, A)).encode())
        self.rc3_sem_traceback(self.cli(), 'mesmo stem')

    # V17-4
    def test_chave_json_duplicada_rc3(self):
        ok = json.dumps([self.entry(A), self.entry(B)])
        self.w('runs/blc1/canary.json', ('{"ok": false, "state": "completo", "method": "range", "ok": true, "results": %s}' % ok).encode())
        self.rc3_sem_traceback(self.cli(), 'chave duplicada')
        self.set_canary()
        self.binding_bytes(('{"files": {}, "files": %s}' % json.dumps({s: dict(hdr_sha256=sha(self.hdr[s]), hdr_len=len(self.hdr[s])) for s in (A, B)})).encode())
        self.rc3_sem_traceback(self.cli(), 'chave duplicada')
        self.setUp_binding_reset()
        e = json.dumps(self.entry(A)); self.w('runs/blc1/canary.json', ('{"ok": true, "state": "completo", "method": "range", "results": [%s, %s]}' % (e[:-1] + ', "md5_ok": true}', json.dumps(self.entry(B)))).encode())
        self.rc3_sem_traceback(self.cli(), 'chave duplicada')


class TestLinhaDeComandoEFonte(_SemVazamento):
    def test_cli_rc3_e_rc2(self):
        os.makedirs(os.path.join(self.tmp, 'vazio'))
        p = subprocess.run([sys.executable, PROBE, '--root', os.path.join(self.tmp, 'vazio')], capture_output=True, text=True); self.assertEqual(p.returncode, 3, p.stdout + p.stderr)
        p = subprocess.run([sys.executable, PROBE, '--opcao-inexistente'], capture_output=True, text=True); self.assertEqual(p.returncode, 2)
    def test_so_leitura_local_sem_rede(self):
        with open(PROBE, encoding='utf-8') as f: src = f.read()
        for bad in ('import socket', 'urllib', 'http.client', 'requests', 'subprocess', 'blc1_fetch import', 'import blc1_fetch', "'wb'", "'w'", 'os.remove', 'os.rename', 'os.replace', 'shutil'):
            self.assertNotIn(bad, src, bad)


if __name__ == '__main__':
    unittest.main(verbosity=1)

#!/usr/bin/env python3
"""Gera data/blc1/blc1_fetch_plan.tsv e data/blc1/header_reference.tsv (Adendo 9, 9b, 9c, 9d).
Só metadados: data/blc1/FILES_BLC1.tsv + respostas salvas da API do Archive (data/blc1/api_saved/). Nenhum dado espectral.
Uso (na raiz do repositório): python3 src/build_blc1_plan.py
Biblioteca padrão apenas."""
import csv, json, os, re, datetime, sys
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
D = os.path.join(ROOT, 'data', 'blc1')
INT_BYTES = 134217728            # 4 B x 2^25 canais (Adendo 9 item 1)
F_BLC1 = 982.0026                # MHz (Adendo 9 item 3)
NU = 2.000004                    # MHz (Sheikh)
COMP = [('blc01', -135), ('blc02', -63), ('blc03', +40)]   # Adendo 9 item 7c'
URLP = 'http://blpd2.ssl.berkeley.edu/PKSUWL/{band}/PKSUWL/{band}_{tgt}_{ts}.000.fil'

def mjd(date, time):
    d = datetime.date.fromisoformat(date)
    h, m, s = map(int, time.split(':'))
    return (d - datetime.date(1858, 11, 17)).days + (h * 3600 + m * 60 + s) / 86400.0

def urlname(target):             # a API usa 'ProxCen' (misto) para PROXCEN; demais alvos como listados
    t = target.replace('PROXCEN_', 'ProxCen_')
    return t

def load_api():
    out = {}
    d = os.path.join(D, 'api_saved')
    for fn in sorted(os.listdir(d)):
        t = open(os.path.join(d, fn), encoding='utf-8', errors='replace').read()
        for o in re.findall(r'\{\s*"center_freq".*?\}', t, flags=re.S):
            r = json.loads(o, strict=False)
            out[r['url']] = r
    return out

def main():
    api = load_api()
    rows = list(csv.DictReader((l for l in open(os.path.join(D, 'FILES_BLC1.tsv'), encoding='utf-8') if not l.startswith('#')), delimiter='\t'))
    assert len(rows) == 125, len(rows)
    by = {(r['date_utc'], r['time_utc']): r for r in rows}

    def mk(role, key, band='blc03', onoff=None, notes='', windows=None, canary=None, comp_size=None):
        r = by[key]
        tgt = r['target']
        ts = f"{r['date_utc']}T{r['time_utc']}"
        url = URLP.format(band=band, tgt=urlname(tgt), ts=ts)
        pk = 'PKSUWL'
        a = api.get(url)
        if a is None and band == 'blc03':
            a = None
        size = int(r['size_bytes']) if band == 'blc03' else (int(a['size']) if a else None)
        nint = (size // INT_BYTES) if size else None
        hlen = (size - nint * INT_BYTES) if size else None
        isn = int(r['n_integrations'].split('.')[0]) if band == 'blc03' else nint
        onoff = onoff or ('ON' if tgt == 'PROXCEN_S' else 'OFF')
        ustat = 'API_salva_observada(nao_verificada_da_caixa)' if a else ('construida_do_padrao(nao_verificada)' if band == 'blc03' else 'NAO_CONFIRMADA_na_API(9e.4: condicional)')
        if canary:
            wins = 'FULL'; form = f'canario: {canary}'
            sbytes = size
        else:
            if band == 'blc03':
                w = [f'W1={F_BLC1}MHz/65536ch']
                if windows == 'W1W2':
                    w.append(f'W2={F_BLC1 + 40 * NU:.5f}MHz/16384ch')
            else:
                n = dict(COMP)[band]
                w = [f'WC={F_BLC1 + n * NU:.5f}MHz/16384ch']
            wins = ';'.join(w)
            form = ('off(i)=HLEN+i*NCH*4+(CH_C-HALF)*4; len=NWIN*4; i=0..NINT-1; CH_C=round((FCEN-FCH1)/FOFF) com FCH1,FOFF,NCH,HLEN do cabecalho; '
                    'HALF=NWIN/2; janela fora de [0,NCH) => indeterminado (9d.6)')
            sbytes = sum(int(x.split('/')[1][:-2]) * 4 for x in w) * (nint or 0)
        return dict(role=role, target=tgt, on_off=onoff, utc_start=f"{ts}Z", url=url, url_status=ustat, band=band,
                    expected_size=size if size else '', n_int=nint if nint else '', hdr_len_expected=hlen if hlen is not None else '',
                    md5_status=('pendente_9e_reconciliacao' if band == 'blc03' else 'pendente_9e_2fontes'), md5_9e='', windows=wins, slice_offsets=form,
                    slice_bytes_per_pass=sbytes if size else '', api_id=(r['api_id'] if band == 'blc03' else (a['id'] if a else '')), notes=notes)

    plan = []
    A = [('13:02:35', 'ON1 (painel 1)'), ('13:34:59', 'OFF1'), ('13:47:46', 'ON2 (painel 2)'), ('14:21:18', 'OFF2'), ('14:43:40', 'ON3 (painel 3)'), ('15:15:10', 'OFF3')]
    for t, n in A:
        plan.append(mk('cadenceA', ('2019-04-29', t), notes=n + '; W2=companheiro n=+40 (7c prime)', windows='W1W2'))
    B = [('15:21:41', 'ON4 (painel 4 publicado)'), ('15:53:15', 'OFF'), ('15:59:48', 'ON (nao listado como BLC1; controle)'), ('16:31:21', 'OFF'), ('16:37:52', 'ON (nao listado como BLC1; controle)'), ('17:09:23', 'OFF')]
    for t, n in B:
        plan.append(mk('cadenceB_controle', ('2019-04-29', t), notes=n))
    plan.append(mk('cadenceC_descritiva', ('2019-04-29', '17:54:26'), notes='ON5 (painel 5); descritivo'))
    plan.append(mk('cadenceC_descritiva', ('2019-04-29', '18:25:49'), notes='OFF 15 integracoes; descritivo'))
    # lacuna 17:09-17:54
    plan.append(dict(role='LACUNA', target='PROXCEN_S', on_off='ON', utc_start='2019-04-29T~17:15:00Z', url='', url_status='AUSENTE_na_listagem_da_API',
                     band='blc03', expected_size='', n_int='', hdr_len_expected='', md5_status='n/a', md5_9e='', windows='', slice_offsets='n/a',
                     slice_bytes_per_pass='', api_id='', notes='Painel ProxCen esperado ~17:15 NAO existe na listagem (lacuna 17:09:23 -> 17:54:26). 9d.6: registrada como descritiva, sem imputacao e sem busca fora do Archive.'))
    for k, n in [(('2019-04-29', '12:39:50'), '1421-490_S'), (('2019-04-29', '12:46:00'), '1421-490_R'), (('2019-04-29', '14:34:27'), 'J1644-4559_S')]:
        plan.append(mk('OFF_adicional_dia1', k, notes='OFF adicional do dia 1 (Adendo 9 item 3)'))
    # vizinhos: 30/04, 01/05, 02/05, todos nao-ND com >= 15 integracoes
    lookal = {('2019-04-30', '13:33:51'): 'lookalike publicado (J1644-4559_S OFF, Sheikh Fig. 3)', ('2019-05-01', '15:01:07'): 'lookalike publicado (ProxCen ON, SNR~6)',
              ('2019-05-02', '13:38:54'): 'lookalike publicado (J1644-4559_S OFF)'}
    for r in rows:
        if r['date_utc'] in ('2019-04-30', '2019-05-01', '2019-05-02') and '_ND_' not in r['target']:
            k = (r['date_utc'], r['time_utc'])
            nn = lookal.get(k, '')
            ni = int(r['n_integrations'].split('.')[0])
            if ni < 107 and r['target'] == 'PROXCEN_S':
                nn = (nn + '; ' if nn else '') + f'ON parcial ({ni} integracoes)'
            plan.append(mk('vizinho_' + r['date_utc'][5:], k, notes=nn))
    plan.append(mk('lookalike', ('2019-05-04', '13:32:20'), notes='lookalike publicado (1934-638_R OFF, figura suplementar); unico lookalike fora de 30/04-02/05'))
    plan.append(mk('canario_GET_inteiro', ('2019-04-29', '12:58:19'), onoff='ON(1int)', canary='GET simples inteiro (9c.2) + 7d espectro completo', notes='canario da rota + Adendo 9 item 7d; fixado pela SETI: este e o do GET inteiro'))
    plan.append(mk('canario_Range', ('2019-04-29', '14:31:11'), onoff='OFF(1int)', canary='remontado so por Range, 262144 B contiguos ascendentes (9d.4) + 7d espectro completo', notes='canario da rota + Adendo 9 item 7d; fixado pela SETI: este e o remontado por Range'))
    for band in ('blc01', 'blc02'):
        for t, n in A:
            plan.append(mk('companheiro_' + band, ('2019-04-29', t), band=band, notes='Adendo 9 item 7c prime; ' + n + '; nao ler sem existencia confirmada na API'))

    cols = ['role', 'target', 'on_off', 'utc_start', 'url', 'url_status', 'band', 'expected_size', 'n_int', 'hdr_len_expected', 'md5_status', 'md5_9e', 'windows', 'slice_offsets', 'slice_bytes_per_pass', 'api_id', 'notes']
    with open(os.path.join(D, 'blc1_fetch_plan.tsv'), 'w', encoding='utf-8', newline='') as f:
        f.write('# Plano de leitura de BLC1 (Adendo 9/9b/9c/9d/9e). Gerado por src/build_blc1_plan.py. NENHUM dado lido. URLs: padrao da API do Archive, NAO VERIFICADAS (http; a caixa nao alcanca).\n')
        f.write('# md5: "pendente_9e_reconciliacao" (blc03: Mac http + caixa independente + md5_api do commit 2) / "pendente_9e_2fontes" (blc01/blc02: Mac http + caixa independente + cabecalho + Content-Length); Adendo 9e. Os md5 transcritos a mao NAO sao autoritativos. A reconciliacao e src/blc1_fetch.py --phase md5 (offline).\n')
        f.write('# consultas de banda (9e.3): blc03 1020-1030; blc01 760-776; blc02 888-904 MHz (centros 1024/768/896); MJD 58602-58608.\n')
        f.write('# companheiros OFF blc01/blc02 marcados 9e.4: so lidos se aparecerem nas novas consultas com md5; senao saem do plano e a ausencia vai para o relatorio.\n')
        f.write('# slice_offsets: formula; FCH1/FOFF/NCH/HLEN lidos do cabecalho .fil de cada arquivo na fase 1 (nunca assumidos). Cada fatia e lida duas vezes (9b.3 c).\n')
        w = csv.DictWriter(f, fieldnames=cols, delimiter='\t', lineterminator='\n')
        w.writeheader()
        for p in plan: w.writerow(p)

    # tabela de referencia de cabecalho (9d.3)
    hc = ['utc_start', 'band', 'target', 'size_bytes', 'n_int', 'hdr_len_expected', 'nchans_ref', 'nbits_ref', 'nifs_ref', 'abs_foff_Hz_ref', 'tsamp_s_ref',
          'tstart_mjd_ref', 'tstart_ref_source', 'center_freq_MHz_ref', 'center_ref_source', 'fch1_ref', 'foff_sign_ref', 'tsamp_note', 'size_source', 'api_id']
    with open(os.path.join(D, 'header_reference.tsv'), 'w', encoding='utf-8', newline='') as f:
        f.write('# Tabela de referencia do cabecalho .fil (Adendo 9d.3), fixada ANTES de qualquer leitura. ORIGEM REAL POR LINHA nas colunas *_source (Adendo 9e, Q1 da Kryptos).\n')
        f.write('# ATENCAO: data/blc1/api_saved/api_resp_1.json.txt esta TRUNCADO (100 027 B; corta no meio de uma string); so 14 das 85 linhas tem objeto correspondente nessa resposta salva.\n')
        f.write('# As demais linhas vem de FILES_BLC1.tsv (tamanho/id; API via WebFetch) e do nome do arquivo (tstart) / centro nominal da banda. Antes da fase 2, esta tabela e reconferida contra as respostas brutas\n')
        f.write('# INTEIRAS da fase md5 (Mac http + caixa independente), salvas com sha256 (blc1_fetch.py --phase md5); linha sem essa fonte = "referencia nao verificavel" e o arquivo nao e lido; divergencia => PARAR.\n')
        f.write('# campos que a API nao fornece (nchans, tsamp, |foff|, nbits, nifs) = valores do Adendo 9 item 1; fch1 e sinal de foff NAO sao fornecidos: lidos so do cabecalho e comparados entre arquivos da mesma sessao (mesma data UTC).\n')
        f.write('# Tolerancias (fixadas pela SETI, 9d.3): nchans, nbits, nifs exatos; |foff| em Hz +-0.0001 de 3.8147; tsamp +-0.01 s de 16.777; tstart +-2 s do mjd de referencia; centro (fch1+foff*(nchans/2)) +-0.01 MHz de center_freq; tamanho = Content-Length exato; hdr_len = tamanho - n_int*134217728.\n')
        w = csv.writer(f, delimiter='\t', lineterminator='\n')
        w.writerow(hc)
        for p in plan:
            if not p['url'] or p['role'] == 'LACUNA': continue
            band = p['band']
            ts = p['utc_start'][:-1]
            a = api.get(p['url'])
            date, time = ts.split('T')
            mj = mjd(date, time)
            if a:
                if abs(a['mjd'] - mj) > 2e-6: raise SystemExit('mjd da API difere do nome do arquivo: ' + p['url'])
                src, mj_ref, cen, csrc = 'API(mjd)', a['mjd'], a['center_freq'], 'API(center_freq)'
            else:
                src, mj_ref = 'derivado_do_nome_do_arquivo(UTC)', mj
                cen = {'blc01': 768.0, 'blc02': 896.0, 'blc03': 1024.0}[band]; csrc = 'centro_nominal_da_banda(Adendo 9 item 1; API para blc03 = 1024.0)'
            w.writerow([ts + 'Z', band, p['target'], p['expected_size'], p['n_int'], p['hdr_len_expected'], 2 ** 25, 32, 1, '3.8147', '16.777', f'{mj_ref:.8f}', src, f'{cen:.9f}', csrc,
                        'so_cabecalho', 'so_cabecalho', 'nominal(Adendo 9 item 1)', 'API(size)' if a else ('FILES_BLC1.tsv(API via WebFetch)' if band == 'blc03' else 'NAO_CONFIRMADO'), p['api_id']])
    print('plano:', len(plan), 'linhas;', sum(1 for p in plan if p['url']), 'com URL')

if __name__ == '__main__':
    main()

#!/usr/bin/env python3
import csv, json, os, collections
rows=list(csv.DictReader(open('data/head_results.tsv'),delimiter='\t'))
GB=1e9; GiB=2**30
plan={}
if os.path.exists('data/chunk_plan.json'):
    for x in json.load(open('data/chunk_plan.json')): plan[(x['signal'],x['url'])]=x
sess=collections.OrderedDict()
for r in rows: sess.setdefault(r['session'],[]).append(r)
tot=sum(int(r['size_bytes']) for r in rows)
L=[]
for s,rs in sess.items():
    t=sum(int(r['size_bytes']) for r in rs)
    L.append((s,rs[0]['target'],t))
out=[]
w=out.append
w("# FILES — dados abertos Breakthrough Listen para os 8 sinais de interesse de Ma et al. 2023\n")
w("Gerado em 2026-12-09 (America/Vancouver) por `src/gen_files_md.py` a partir de `data/head_results.tsv` (HEAD HTTP, nenhum dado baixado) e `data/chunk_plan.json` (leitura só de metadados HDF5 via HTTP range).\n")
w("## 0. Fontes\n")
w("- Paper: Ma, P. X. et al., *A deep-learning search for technosignatures of 820 nearby stars*, Nature Astronomy 7, 492–502 (2023); arXiv:2301.12670 (https://arxiv.org/abs/2301.12670). Tabela 1 = os 8 sinais. O texto e o PDF do artigo **não são redistribuídos** neste repositório (material de terceiros sem licença declarada); baixe-os do próprio artigo: arXiv:2301.12670 (https://arxiv.org/abs/2301.12670).\n- Código/dados do autor: https://github.com/PetchMa/ML_GBT_SETI (branch `4096_pipeline`): `data_archive/cand_readme.md`, `top_8_data.pkl` (recortes + headers dos 8; NÃO deserializado — pickle de terceiros; só strings lidas com `pickletools`), listas de cadences `fine_cadences_formatted_updated_big.csv` e `L_band_directory.csv`. Essas listas e os demais arquivos dos autores **não são redistribuídos** neste repositório (material de terceiros sem licença declarada); para refazer, baixe-os do repositório dos autores, https://github.com/PetchMa/ML_GBT_SETI (branch `4096_pipeline`).\n- Arquivo: Breakthrough Listen Open Data Archive, http://seti.berkeley.edu/opendata ; downloads em https://bldata.berkeley.edu/pipeline/... \n")
w("## 1. Os 8 sinais (Tabela 1 do paper — valores copiados, não inventados)\n")
w("| ID | Alvo | Freq. central do snippet (MHz) | MJD (col. do paper) | Confiança ML (%) | Deriva topocêntrica (Hz/s) | S/N | Sessão (cadence) |")
w("|---|---|---|---|---|---|---|---|")
SIG=[('MLc1','HIP 13402','1188.539231','57541.68902','98.1','+1.11(25)','6.53','57541_59531'),
('MLc2','HIP 118212','1347.862244','57752.78580','99.9','−0.44(7)','16.38','57752_78580'),
('MLc3','HIP 62207','1351.625410','57543.08647','93.7','−0.05(10)','57.52','57543_08647'),
('MLc4','HIP 54677','1372.987594','57517.08789','99.9','−0.11(3)','30.20','57517_08789'),
('MLc5','HIP 54677','1376.988694','57517.09628','97.9','−0.11(2)','44.58','57517_08789'),
('MLc6','HIP 56802','1435.940307','57522.13197','99.9','−0.18(4)','39.61','57522_13197'),
('MLc7','HIP 13402','1487.482046','57544.51645','99.9','+0.10(2)','129.16','57544_51645'),
('MLc8','HIP 62207','1724.972561','57543.10165','99.9','−0.126(10)','34.09','57543_08647')]
for s in SIG: w("| "+" | ".join(s)+" |")
w("""
Notas:
- O paper diz que os 8 vêm de 5 estrelas (HIP 13402, 54677, 62207, 56802, 118212) e que os sinais aparecem nos 3 ON de cada cadence. MLc4 e MLc5 têm a mesma deriva e a mesma estrela/sessão, em partes diferentes da banda.
- A **sessão** acima foi atribuída por mim casando o inteiro do MJD com os nomes de arquivo (`GBT_<MJD>_<segundos>_<alvo>_fine.h5`) em `fine_cadences_formatted_updated_big.csv` e confirmada pelos nomes das estrelas OFF contidas nos headers de `top_8_data.pkl` (HIP12402/12482/12549 p/ MLc1, etc.). **HIP 13402** tem 3 sessões no CSV (57541, 57544, 57661) e **HIP 62207** tem 2 (57543, 57823); o MJD da Tabela 1 só casa com 57541/57544 e 57543 respectivamente.
- **MJD da Tabela 1 é ambíguo:** para MLc1 o valor (57541.68902) = MJD real do arquivo (57541 + 59531/86400); para MLc3, 4, 5, 6, 7, 8 o valor parece ser o nome do arquivo lido como decimal (ex.: 57543_08647 → 57543.08647, mas o MJD real seria 57543 + 8647/86400 = 57543.10008). Não sei em qual dos 3 ON cada sinal foi identificado; **todos os 6 arquivos do cadence são listados**.
- Frequência central é a do meio de um snippet de ~11 kHz (4096 canais) e o sinal pode estar deslocado dentro dele (Fig. 5: painéis de 2800 Hz).
- **Desconhecido:** frequência exata do pico de cada sinal (só o centro do snippet), parâmetros turboSETI usados (o paper estima a deriva com setigen; turboSETI só aparece como comparação), tabela de supplement com as quantidades (não localizei supplement separado; Extended Data/figuras estão no PDF).
""")
w("## 2. Arquivos (6 por cadence, padrão ABACAD: posições 0,2,4 = ON `A`; 1,3,5 = OFF `B`,`C`,`D`)\n")
w("Produto: `*.gpuspec.0000.h5` = HDF5 'alta resolução em frequência' (~2,8 Hz/canal, 16 integrações de ~18 s, 318 230 528 canais, banda 1,023–1,926 GHz), o **mesmo produto 'fine'** que o paper usou (o CSV do autor chama de `GBT_..._fine.h5`; no arquivo público o nome é `spliced_blc0001020304050607_guppi_<MJD>_<seg>_<alvo>_<scan>.gpuspec.0000.h5`). É o único .h5 reduzido disponível nessas observações; não encontrei produto de resolução menor (.0001/.0002) nem verifiquei se existe — **desconhecido**.\n")
w("Tamanhos: Content-Length via HEAD (exatos, bytes). As URLs dos ON vêm de consulta anterior à API (md5 em `data/api_files.tsv`); as URLs dos OFF foram **inferidas pelo padrão** (mesmo diretório, nº de scan = ON+1…) e **confirmadas por HEAD 200** (a API do archive devolveu HTTP 500 hoje, 2026-12-09, então md5 dos OFF e id do archive = **desconhecido**). Todos têm `Accept-Ranges: bytes`.\n")
for s,tg,t in L:
    rs=sess[s]
    w(f"### Sessão {s} — {tg} (ON) — {t/GB:.2f} GB ({t/GiB:.1f} GiB)\n")
    w("| pos | papel | alvo | tamanho (bytes) | GiB | ETag | URL |")
    w("|---|---|---|---|---|---|---|")
    for r in rs:
        b=int(r['size_bytes'])
        w(f"| {r['pos']} | {r['role']} | {r['target']} | {b} | {b/GiB:.2f} | {r['etag']} | {r['url']} |")
    w("")
w(f"## 3. Total (arquivos inteiros)\n")
w("| Sessão | Alvo | Sinais | GB (10^9) | GiB |")
w("|---|---|---|---|---|")
sg=collections.defaultdict(list)
for x in SIG: sg[x[7]].append(x[0])
for s,tg,t in L: w(f"| {s} | {tg} | {', '.join(sg[s])} | {t/GB:.1f} | {t/GiB:.1f} |")
w(f"| **TOTAL (6 cadences × 6 arquivos = {len(rows)})** | | | **{tot/GB:.1f}** | **{tot/GiB:.1f}** |\n")
w(f"Disco livre na máquina da casa na época: ~51 GB. **Um único cadence inteiro (~92 GB) já NÃO cabe**; o total ({tot/1e12:.2f} TB) está fora de questão. Portanto download de arquivo inteiro está descartado.\n")
w("## 4. Alternativa mínima: leitura parcial por HTTP range (verificada nos metadados)\n")
w("O servidor aceita `Range`; o dataset `data` de cada .h5 tem shape (16, 1, 318 230 528) float32, **chunks (1, 1, 1 048 576)** (4 MiB descomprimidos, comprimidos com filtro de plugin — instalar `hdf5plugin`) — header lido com ~6 KB (`src/probe_h5_header.py`). Um snippet de 4096 canais (~11,6 kHz) cai em 1 chunk por integração (16 integrações = 16 chunks), ou seja ~50 MB comprimidos por arquivo (medido nos 48 casos, 49–52 MB; ver tabela abaixo) em vez de ~15 GB. Para um cadence completo (6 arquivos) ≈ 0,3 GB. Isso permite reproduzir os 8 sinais com ~2,4 GB no total (medido). **Ainda não testei a leitura dos dados (só metadados)**; precisa do ok da PHASEONE antes.\n")
w("Canal do centro do snippet = round((f_MHz − fch1)/foff) com fch1 e foff do header de cada arquivo (fch1=1926.26953125 MHz em todos; foff=−2,8355 Hz/318 230 528 canais nas sessões 57517, 57522, 57541, 57543, 57544 e −2,794 Hz/322 961 408 canais na 57752 — **o paper diz que só os cadences antes de abr/2016 têm 2,84 Hz, mas essas sessões (MJD 57517+ ≈ mai–jun/2016) têm 2,84 Hz nos headers: discrepância; usar sempre o header**).\n")
if plan:
    w("| Sinal | Sessão | pos | papel | alvo | canal | chunk(s) | bytes comprimidos (16 integrações) |")
    w("|---|---|---|---|---|---|---|---|")
    for (sid,u),x in sorted(plan.items(), key=lambda kv:(kv[0][0],kv[1]['pos'])):
        w(f"| {x['signal']} | {x['session']} | {x['pos']} | {x['role']} | {x['target']} | {x['chan']} | {x['chunks']} | {x['compressed_bytes']} |")
    tp=sum(x['compressed_bytes'] for x in plan.values())
    w(f"\nTotal parcial (todos os 8 sinais × 6 arquivos): **{tp/1e9:.2f} GB**.\n")
w("## 5. Sugestão de primeiro download mínimo (UMA estrela)\n")
w("**HIP 62207, sessão 57543_08647** (2 sinais — MLc3 forte, S/N 57,5, e MLc8, S/N 34 —, cadence ABACAD completo, 6 arquivos):\n")
w("- Leitura parcial (recomendada): 2 sinais × 6 arquivos ≈ 12 × ~50 MB ≈ **0,62 GB medido** (MLc3 312 MB + MLc8 302 MB), aguardando ok da PHASEONE.\n- Alternativa 'arquivo inteiro' (só 1 ON, ~15,4 GB) NÃO é útil sozinha: o filtro ON×OFF precisa dos 6 arquivos.\n- Por que essa: MLc3/MLc8 têm S/N alto e deriva pequena (−0,05 e −0,126 Hz/s), os mais fáceis de recuperar; MLc7 (HIP 13402, S/N 129) é a alternativa. Deixar MLc1 por último (S/N 6,5, o mais fraco; 1188,5 MHz fica logo abaixo da região 1,2–1,34 GHz que o paper exclui por notch analógico).\n")
w("## 6. Lacunas\n")
w("- md5/ID do archive dos 18 OFF; API do archive devolveu 500.\n- Frequência exata do pico, em que dos 3 ON cada sinal foi marcado, parâmetros turboSETI de Ma — desconhecidos.\n- Reobservação de 22 maio 2022 do paper (72 eventos): dados não localizados no archive (provavelmente fora do Open Data) — desconhecido.\n- Outras sessões das mesmas estrelas (HIP13402: 57661_33091; HIP118212: 57838_67094; HIP62207: 57823_24797; HIP56802: 57829_13483) existem no CSV do autor e servem de controle 'mesma estrela, outra sessão' (URLs não verificadas ainda).")
open('FILES.md','w').write('\n'.join(out)+'\n')
print('ok',tot)

# FILES — dados abertos Breakthrough Listen para os 8 sinais de interesse de Ma et al. 2023

Gerado em 2026-12-09 (America/Vancouver) por `src/gen_files_md.py` a partir de `data/head_results.tsv` (HEAD HTTP, nenhum dado baixado) e `data/chunk_plan.json` (leitura só de metadados HDF5 via HTTP range).

## 0. Fontes

- Paper: Ma, P. X. et al., *A deep-learning search for technosignatures of 820 nearby stars*, Nature Astronomy 7, 492–502 (2023); arXiv:2301.12670 (https://arxiv.org/abs/2301.12670). Tabela 1 = os 8 sinais. O texto e o PDF do artigo **não são redistribuídos** neste repositório (material de terceiros sem licença declarada); baixe-os do próprio artigo: arXiv:2301.12670 (https://arxiv.org/abs/2301.12670).
- Código/dados do autor: https://github.com/PetchMa/ML_GBT_SETI (branch `4096_pipeline`): `data_archive/cand_readme.md`, `top_8_data.pkl` (recortes + headers dos 8; NÃO deserializado — pickle de terceiros; só strings lidas com `pickletools`), listas de cadences `fine_cadences_formatted_updated_big.csv` e `L_band_directory.csv`. Essas listas e os demais arquivos dos autores **não são redistribuídos** neste repositório (material de terceiros sem licença declarada); para refazer, baixe-os do repositório dos autores, https://github.com/PetchMa/ML_GBT_SETI (branch `4096_pipeline`).
- Arquivo: Breakthrough Listen Open Data Archive, http://seti.berkeley.edu/opendata ; downloads em https://bldata.berkeley.edu/pipeline/... 

## 1. Os 8 sinais (Tabela 1 do paper — valores copiados, não inventados)

| ID | Alvo | Freq. central do snippet (MHz) | MJD (col. do paper) | Confiança ML (%) | Deriva topocêntrica (Hz/s) | S/N | Sessão (cadence) |
|---|---|---|---|---|---|---|---|
| MLc1 | HIP 13402 | 1188.539231 | 57541.68902 | 98.1 | +1.11(25) | 6.53 | 57541_59531 |
| MLc2 | HIP 118212 | 1347.862244 | 57752.78580 | 99.9 | −0.44(7) | 16.38 | 57752_78580 |
| MLc3 | HIP 62207 | 1351.625410 | 57543.08647 | 93.7 | −0.05(10) | 57.52 | 57543_08647 |
| MLc4 | HIP 54677 | 1372.987594 | 57517.08789 | 99.9 | −0.11(3) | 30.20 | 57517_08789 |
| MLc5 | HIP 54677 | 1376.988694 | 57517.09628 | 97.9 | −0.11(2) | 44.58 | 57517_08789 |
| MLc6 | HIP 56802 | 1435.940307 | 57522.13197 | 99.9 | −0.18(4) | 39.61 | 57522_13197 |
| MLc7 | HIP 13402 | 1487.482046 | 57544.51645 | 99.9 | +0.10(2) | 129.16 | 57544_51645 |
| MLc8 | HIP 62207 | 1724.972561 | 57543.10165 | 99.9 | −0.126(10) | 34.09 | 57543_08647 |

Notas:
- O paper diz que os 8 vêm de 5 estrelas (HIP 13402, 54677, 62207, 56802, 118212) e que os sinais aparecem nos 3 ON de cada cadence. MLc4 e MLc5 têm a mesma deriva e a mesma estrela/sessão, em partes diferentes da banda.
- A **sessão** acima foi atribuída por mim casando o inteiro do MJD com os nomes de arquivo (`GBT_<MJD>_<segundos>_<alvo>_fine.h5`) em `fine_cadences_formatted_updated_big.csv` e confirmada pelos nomes das estrelas OFF contidas nos headers de `top_8_data.pkl` (HIP12402/12482/12549 p/ MLc1, etc.). **HIP 13402** tem 3 sessões no CSV (57541, 57544, 57661) e **HIP 62207** tem 2 (57543, 57823); o MJD da Tabela 1 só casa com 57541/57544 e 57543 respectivamente.
- **MJD da Tabela 1 é ambíguo:** para MLc1 o valor (57541.68902) = MJD real do arquivo (57541 + 59531/86400); para MLc3, 4, 5, 6, 7, 8 o valor parece ser o nome do arquivo lido como decimal (ex.: 57543_08647 → 57543.08647, mas o MJD real seria 57543 + 8647/86400 = 57543.10008). Não sei em qual dos 3 ON cada sinal foi identificado; **todos os 6 arquivos do cadence são listados**.
- Frequência central é a do meio de um snippet de ~11 kHz (4096 canais) e o sinal pode estar deslocado dentro dele (Fig. 5: painéis de 2800 Hz).
- **Desconhecido:** frequência exata do pico de cada sinal (só o centro do snippet), parâmetros turboSETI usados (o paper estima a deriva com setigen; turboSETI só aparece como comparação), tabela de supplement com as quantidades (não localizei supplement separado; Extended Data/figuras estão no PDF).

## 2. Arquivos (6 por cadence, padrão ABACAD: posições 0,2,4 = ON `A`; 1,3,5 = OFF `B`,`C`,`D`)

Produto: `*.gpuspec.0000.h5` = HDF5 'alta resolução em frequência' (~2,8 Hz/canal, 16 integrações de ~18 s, 318 230 528 canais, banda 1,023–1,926 GHz), o **mesmo produto 'fine'** que o paper usou (o CSV do autor chama de `GBT_..._fine.h5`; no arquivo público o nome é `spliced_blc0001020304050607_guppi_<MJD>_<seg>_<alvo>_<scan>.gpuspec.0000.h5`). É o único .h5 reduzido disponível nessas observações; não encontrei produto de resolução menor (.0001/.0002) nem verifiquei se existe — **desconhecido**.

Tamanhos: Content-Length via HEAD (exatos, bytes). As URLs dos ON vêm de consulta anterior à API (md5 em `data/api_files.tsv`); as URLs dos OFF foram **inferidas pelo padrão** (mesmo diretório, nº de scan = ON+1…) e **confirmadas por HEAD 200** (a API do archive devolveu HTTP 500 hoje, 2026-12-09, então md5 dos OFF e id do archive = **desconhecido**). Todos têm `Accept-Ranges: bytes`.

### Sessão 57541_59531 — HIP13402 (ON) — 92.25 GB (85.9 GiB)

| pos | papel | alvo | tamanho (bytes) | GiB | ETag | URL |
|---|---|---|---|---|---|---|
| 0 | ON | HIP13402 | 15439580190 | 14.38 | 5aba642c-398454c1e | https://bldata.berkeley.edu/pipeline/AGBT16A_999_212/holding/spliced_blc0001020304050607_guppi_57541_59531_HIP13402_0014.gpuspec.0000.h5 |
| 1 | OFF | HIP12402 | 15429334296 | 14.37 | 5aba6513-397a8f518 | https://bldata.berkeley.edu/pipeline/AGBT16A_999_212/holding/spliced_blc0001020304050607_guppi_57541_59890_HIP12402_0015.gpuspec.0000.h5 |
| 2 | ON | HIP13402 | 15281903557 | 14.23 | 5aba6612-38edf57c5 | https://bldata.berkeley.edu/pipeline/AGBT16A_999_212/holding/spliced_blc0001020304050607_guppi_57541_60248_HIP13402_0016.gpuspec.0000.h5 |
| 3 | OFF | HIP12482 | 15342230637 | 14.29 | 5aba6701-39277dc6d | https://bldata.berkeley.edu/pipeline/AGBT16A_999_212/holding/spliced_blc0001020304050607_guppi_57541_60602_HIP12482_0017.gpuspec.0000.h5 |
| 4 | ON | HIP13402 | 15430876799 | 14.37 | 5aba67fd-397c07e7f | https://bldata.berkeley.edu/pipeline/AGBT16A_999_212/holding/spliced_blc0001020304050607_guppi_57541_60955_HIP13402_0018.gpuspec.0000.h5 |
| 5 | OFF | HIP12549 | 15321106178 | 14.27 | 5aba68e4-391358702 | https://bldata.berkeley.edu/pipeline/AGBT16A_999_212/holding/spliced_blc0001020304050607_guppi_57541_61313_HIP12549_0019.gpuspec.0000.h5 |

### Sessão 57544_51645 — HIP13402 (ON) — 92.02 GB (85.7 GiB)

| pos | papel | alvo | tamanho (bytes) | GiB | ETag | URL |
|---|---|---|---|---|---|---|
| 0 | ON | HIP13402 | 15272597316 | 14.22 | 5abaf026-38e515744 | https://bldata.berkeley.edu/pipeline/AGBT16A_999_215/holding/spliced_blc0001020304050607_guppi_57544_51645_HIP13402_0033.gpuspec.0000.h5 |
| 1 | OFF | HIP11915 | 15447680248 | 14.39 | 5abaf104-398c0e4f8 | https://bldata.berkeley.edu/pipeline/AGBT16A_999_215/holding/spliced_blc0001020304050607_guppi_57544_51992_HIP11915_0034.gpuspec.0000.h5 |
| 2 | ON | HIP13402 | 15294546790 | 14.24 | 5abaf205-38fa04366 | https://bldata.berkeley.edu/pipeline/AGBT16A_999_215/holding/spliced_blc0001020304050607_guppi_57544_52338_HIP13402_0035.gpuspec.0000.h5 |
| 3 | OFF | HIP12005 | 15274332421 | 14.23 | 5abaf2ff-38e6bd105 | https://bldata.berkeley.edu/pipeline/AGBT16A_999_215/holding/spliced_blc0001020304050607_guppi_57544_52683_HIP12005_0036.gpuspec.0000.h5 |
| 4 | ON | HIP13402 | 15290684752 | 14.24 | 5abaf3f8-38f655550 | https://bldata.berkeley.edu/pipeline/AGBT16A_999_215/holding/spliced_blc0001020304050607_guppi_57544_53028_HIP13402_0037.gpuspec.0000.h5 |
| 5 | OFF | HIP12038 | 15442235835 | 14.38 | 5abaf4e5-3986dd1bb | https://bldata.berkeley.edu/pipeline/AGBT16A_999_215/holding/spliced_blc0001020304050607_guppi_57544_53376_HIP12038_0038.gpuspec.0000.h5 |

### Sessão 57752_78580 — HIP118212 (ON) — 95.43 GB (88.9 GiB)

| pos | papel | alvo | tamanho (bytes) | GiB | ETag | URL |
|---|---|---|---|---|---|---|
| 0 | ON | HIP118212 | 15803836947 | 14.72 | 5abbb63f-3adfb6a13 | https://bldata.berkeley.edu/pipeline/AGBT16B_999_105/holding/spliced_blc0001020304050607_guppi_57752_78580_HIP118212_0021.gpuspec.0000.h5 |
| 1 | OFF | HIP117207 | 15795863950 | 14.71 | 5abbb760-3ad81c18e | https://bldata.berkeley.edu/pipeline/AGBT16B_999_105/holding/spliced_blc0001020304050607_guppi_57752_78958_HIP117207_0022.gpuspec.0000.h5 |
| 2 | ON | HIP118212 | 15796356288 | 14.71 | 5abbb855-3ad8944c0 | https://bldata.berkeley.edu/pipeline/AGBT16B_999_105/holding/spliced_blc0001020304050607_guppi_57752_79336_HIP118212_0023.gpuspec.0000.h5 |
| 3 | OFF | HIP117286 | 16026300635 | 14.93 | 5abbb96a-3bb3df0db | https://bldata.berkeley.edu/pipeline/AGBT16B_999_105/holding/spliced_blc0001020304050607_guppi_57752_79709_HIP117286_0024.gpuspec.0000.h5 |
| 4 | ON | HIP118212 | 15990297922 | 14.89 | 5abbba4f-3b9189542 | https://bldata.berkeley.edu/pipeline/AGBT16B_999_105/holding/spliced_blc0001020304050607_guppi_57752_80082_HIP118212_0025.gpuspec.0000.h5 |
| 5 | OFF | HIP117334 | 16019280513 | 14.92 | 5abbbb3e-3bad2d281 | https://bldata.berkeley.edu/pipeline/AGBT16B_999_105/holding/spliced_blc0001020304050607_guppi_57752_80454_HIP117334_0026.gpuspec.0000.h5 |

### Sessão 57543_08647 — HIP62207 (ON) — 92.32 GB (86.0 GiB)

| pos | papel | alvo | tamanho (bytes) | GiB | ETag | URL |
|---|---|---|---|---|---|---|
| 0 | ON | HIP62207 | 15377888024 | 14.32 | 5aba8e3a-39497f318 | https://bldata.berkeley.edu/pipeline/AGBT16A_999_213/holding/spliced_blc0001020304050607_guppi_57543_08647_HIP62207_0033.gpuspec.0000.h5 |
| 1 | OFF | HIP61072 | 15382449218 | 14.33 | 5aba8f29-394dd8c42 | https://bldata.berkeley.edu/pipeline/AGBT16A_999_213/holding/spliced_blc0001020304050607_guppi_57543_09023_HIP61072_0034.gpuspec.0000.h5 |
| 2 | ON | HIP62207 | 15389639017 | 14.33 | 5aba901b-3954b4169 | https://bldata.berkeley.edu/pipeline/AGBT16A_999_213/holding/spliced_blc0001020304050607_guppi_57543_09397_HIP62207_0035.gpuspec.0000.h5 |
| 3 | OFF | HIP61074 | 15384418269 | 14.33 | 5aba9115-394fb97dd | https://bldata.berkeley.edu/pipeline/AGBT16A_999_213/holding/spliced_blc0001020304050607_guppi_57543_09782_HIP61074_0036.gpuspec.0000.h5 |
| 4 | ON | HIP62207 | 15399774854 | 14.34 | 5aba920b-395e5ea86 | https://bldata.berkeley.edu/pipeline/AGBT16A_999_213/holding/spliced_blc0001020304050607_guppi_57543_10165_HIP62207_0037.gpuspec.0000.h5 |
| 5 | OFF | HIP61114 | 15388456140 | 14.33 | 5aba9326-3953934cc | https://bldata.berkeley.edu/pipeline/AGBT16A_999_213/holding/spliced_blc0001020304050607_guppi_57543_10527_HIP61114_0038.gpuspec.0000.h5 |

### Sessão 57517_08789 — HIP54677 (ON) — 92.49 GB (86.1 GiB)

| pos | papel | alvo | tamanho (bytes) | GiB | ETag | URL |
|---|---|---|---|---|---|---|
| 0 | ON | HIP54677 | 15422770225 | 14.36 | 5ab6e28d-39744cc31 | https://bldata.berkeley.edu/pipeline/AGBT16A_999_182/holding/spliced_blc0001020304050607_guppi_57517_08789_HIP54677_0009.gpuspec.0000.h5 |
| 1 | OFF | HIP53759 | 15379104171 | 14.32 | 5ab6e49c-394aa81ab | https://bldata.berkeley.edu/pipeline/AGBT16A_999_182/holding/spliced_blc0001020304050607_guppi_57517_09209_HIP53759_0010.gpuspec.0000.h5 |
| 2 | ON | HIP54677 | 15410668965 | 14.35 | 5ab6e58c-3968c25a5 | https://bldata.berkeley.edu/pipeline/AGBT16A_999_182/holding/spliced_blc0001020304050607_guppi_57517_09628_HIP54677_0011.gpuspec.0000.h5 |
| 3 | OFF | HIP53820 | 15443243208 | 14.38 | 5ab6e782-3987d30c8 | https://bldata.berkeley.edu/pipeline/AGBT16A_999_182/holding/spliced_blc0001020304050607_guppi_57517_10032_HIP53820_0012.gpuspec.0000.h5 |
| 4 | ON | HIP54677 | 15392278077 | 14.34 | 5ab6e98b-39573863d | https://bldata.berkeley.edu/pipeline/AGBT16A_999_182/holding/spliced_blc0001020304050607_guppi_57517_10436_HIP54677_0013.gpuspec.0000.h5 |
| 5 | OFF | HIP53839 | 15442080802 | 14.38 | 5ab6ec4f-3986b7422 | https://bldata.berkeley.edu/pipeline/AGBT16A_999_182/holding/spliced_blc0001020304050607_guppi_57517_10836_HIP53839_0014.gpuspec.0000.h5 |

### Sessão 57522_13197 — HIP56802 (ON) — 91.96 GB (85.6 GiB)

| pos | papel | alvo | tamanho (bytes) | GiB | ETag | URL |
|---|---|---|---|---|---|---|
| 0 | ON | HIP56802 | 15304160727 | 14.25 | 5ab7e3d6-39032f5d7 | https://bldata.berkeley.edu/pipeline/AGBT16A_999_188/holding/spliced_blc0001020304050607_guppi_57522_13197_HIP56802_0009.gpuspec.0000.h5 |
| 1 | OFF | HIP55875 | 15270237993 | 14.22 | 5ab7e5b2-38e2d5729 | https://bldata.berkeley.edu/pipeline/AGBT16A_999_188/holding/spliced_blc0001020304050607_guppi_57522_13603_HIP55875_0010.gpuspec.0000.h5 |
| 2 | ON | HIP56802 | 15401151393 | 14.34 | 5ab7e692-395faeba1 | https://bldata.berkeley.edu/pipeline/AGBT16A_999_188/holding/spliced_blc0001020304050607_guppi_57522_14009_HIP56802_0011.gpuspec.0000.h5 |
| 3 | OFF | HIP55884 | 15260145068 | 14.21 | 5ab7e879-38d9355ac | https://bldata.berkeley.edu/pipeline/AGBT16A_999_188/holding/spliced_blc0001020304050607_guppi_57522_14414_HIP55884_0012.gpuspec.0000.h5 |
| 4 | ON | HIP56802 | 15449603439 | 14.39 | 5ab7ead5-398de3d6f | https://bldata.berkeley.edu/pipeline/AGBT16A_999_188/holding/spliced_blc0001020304050607_guppi_57522_14818_HIP56802_0013.gpuspec.0000.h5 |
| 5 | OFF | HIP55937 | 15272191246 | 14.22 | 5ab7edeb-38e4b250e | https://bldata.berkeley.edu/pipeline/AGBT16A_999_188/holding/spliced_blc0001020304050607_guppi_57522_15220_HIP55937_0014.gpuspec.0000.h5 |

## 3. Total (arquivos inteiros)

| Sessão | Alvo | Sinais | GB (10^9) | GiB |
|---|---|---|---|---|
| 57541_59531 | HIP13402 | MLc1 | 92.2 | 85.9 |
| 57544_51645 | HIP13402 | MLc7 | 92.0 | 85.7 |
| 57752_78580 | HIP118212 | MLc2 | 95.4 | 88.9 |
| 57543_08647 | HIP62207 | MLc3, MLc8 | 92.3 | 86.0 |
| 57517_08789 | HIP54677 | MLc4, MLc5 | 92.5 | 86.1 |
| 57522_13197 | HIP56802 | MLc6 | 92.0 | 85.6 |
| **TOTAL (6 cadences × 6 arquivos = 36)** | | | **556.5** | **518.3** |

Disco livre na máquina da casa na época: ~51 GB. **Um único cadence inteiro (~92 GB) já NÃO cabe**; o total (0.56 TB) está fora de questão. Portanto download de arquivo inteiro está descartado.

## 4. Alternativa mínima: leitura parcial por HTTP range (verificada nos metadados)

O servidor aceita `Range`; o dataset `data` de cada .h5 tem shape (16, 1, 318 230 528) float32, **chunks (1, 1, 1 048 576)** (4 MiB descomprimidos, comprimidos com filtro de plugin — instalar `hdf5plugin`) — header lido com ~6 KB (`src/probe_h5_header.py`). Um snippet de 4096 canais (~11,6 kHz) cai em 1 chunk por integração (16 integrações = 16 chunks), ou seja ~50 MB comprimidos por arquivo (medido nos 48 casos, 49–52 MB; ver tabela abaixo) em vez de ~15 GB. Para um cadence completo (6 arquivos) ≈ 0,3 GB. Isso permite reproduzir os 8 sinais com ~2,4 GB no total (medido). **Ainda não testei a leitura dos dados (só metadados)**; precisa do ok da PHASEONE antes.

Canal do centro do snippet = round((f_MHz − fch1)/foff) com fch1 e foff do header de cada arquivo (fch1=1926.26953125 MHz em todos; foff=−2,8355 Hz/318 230 528 canais nas sessões 57517, 57522, 57541, 57543, 57544 e −2,794 Hz/322 961 408 canais na 57752 — **o paper diz que só os cadences antes de abr/2016 têm 2,84 Hz, mas essas sessões (MJD 57517+ ≈ mai–jun/2016) têm 2,84 Hz nos headers: discrepância; usar sempre o header**).

| Sinal | Sessão | pos | papel | alvo | canal | chunk(s) | bytes comprimidos (16 integrações) |
|---|---|---|---|---|---|---|---|
| MLc1 | 57541_59531 | 0 | ON | HIP13402 | 260176128 | [248] | 49382724 |
| MLc1 | 57541_59531 | 1 | OFF | HIP12402 | 260176128 | [248] | 49697578 |
| MLc1 | 57541_59531 | 2 | ON | HIP13402 | 260176128 | [248] | 50904656 |
| MLc1 | 57541_59531 | 3 | OFF | HIP12482 | 260176128 | [248] | 50738311 |
| MLc1 | 57541_59531 | 4 | ON | HIP13402 | 260176128 | [248] | 49363406 |
| MLc1 | 57541_59531 | 5 | OFF | HIP12549 | 260176128 | [248] | 50738468 |
| MLc2 | 57752_78580 | 0 | ON | HIP118212 | 207020032 | [197] | 51366030 |
| MLc2 | 57752_78580 | 1 | OFF | HIP117207 | 207020032 | [197] | 51344623 |
| MLc2 | 57752_78580 | 2 | ON | HIP118212 | 207020032 | [197] | 51343175 |
| MLc2 | 57752_78580 | 3 | OFF | HIP117286 | 207020032 | [197] | 51134293 |
| MLc2 | 57752_78580 | 4 | ON | HIP118212 | 207020032 | [197] | 51141279 |
| MLc2 | 57752_78580 | 5 | OFF | HIP117334 | 207020032 | [197] | 51120797 |
| MLc3 | 57543_08647 | 0 | ON | HIP62207 | 202660352 | [193] | 52062039 |
| MLc3 | 57543_08647 | 1 | OFF | HIP61072 | 202660352 | [193] | 52046028 |
| MLc3 | 57543_08647 | 2 | ON | HIP62207 | 202660352 | [193] | 52025095 |
| MLc3 | 57543_08647 | 3 | OFF | HIP61074 | 202660352 | [193] | 52111051 |
| MLc3 | 57543_08647 | 4 | ON | HIP62207 | 202660352 | [193] | 52022489 |
| MLc3 | 57543_08647 | 5 | OFF | HIP61114 | 202660352 | [193] | 52043118 |
| MLc4 | 57517_08789 | 0 | ON | HIP54677 | 195126528 | [186] | 51015005 |
| MLc4 | 57517_08789 | 1 | OFF | HIP53759 | 195126528 | [186] | 51040964 |
| MLc4 | 57517_08789 | 2 | ON | HIP54677 | 195126528 | [186] | 51074635 |
| MLc4 | 57517_08789 | 3 | OFF | HIP53820 | 195126528 | [186] | 51088049 |
| MLc4 | 57517_08789 | 4 | ON | HIP54677 | 195126528 | [186] | 51078105 |
| MLc4 | 57517_08789 | 5 | OFF | HIP53839 | 195126528 | [186] | 51068903 |
| MLc5 | 57517_08789 | 0 | ON | HIP54677 | 193715456 | [184] | 50802579 |
| MLc5 | 57517_08789 | 1 | OFF | HIP53759 | 193715456 | [184] | 50450422 |
| MLc5 | 57517_08789 | 2 | ON | HIP54677 | 193715456 | [184] | 50818606 |
| MLc5 | 57517_08789 | 3 | OFF | HIP53820 | 193715456 | [184] | 51185941 |
| MLc5 | 57517_08789 | 4 | ON | HIP54677 | 193715456 | [184] | 50471962 |
| MLc5 | 57517_08789 | 5 | OFF | HIP53839 | 193715456 | [184] | 51185398 |
| MLc6 | 57522_13197 | 0 | ON | HIP56802 | 172924928 | [164] | 50923098 |
| MLc6 | 57522_13197 | 1 | OFF | HIP55875 | 172924928 | [164] | 50920815 |
| MLc6 | 57522_13197 | 2 | ON | HIP56802 | 172924928 | [164] | 50046966 |
| MLc6 | 57522_13197 | 3 | OFF | HIP55884 | 172924928 | [164] | 50908195 |
| MLc6 | 57522_13197 | 4 | ON | HIP56802 | 172924928 | [164] | 49399479 |
| MLc6 | 57522_13197 | 5 | OFF | HIP55937 | 172924928 | [164] | 50906957 |
| MLc7 | 57544_51645 | 0 | ON | HIP13402 | 154747648 | [147] | 49256942 |
| MLc7 | 57544_51645 | 1 | OFF | HIP11915 | 154747648 | [147] | 50664121 |
| MLc7 | 57544_51645 | 2 | ON | HIP13402 | 154747648 | [147] | 49287678 |
| MLc7 | 57544_51645 | 3 | OFF | HIP12005 | 154747648 | [147] | 49242734 |
| MLc7 | 57544_51645 | 4 | ON | HIP13402 | 154747648 | [147] | 49282368 |
| MLc7 | 57544_51645 | 5 | OFF | HIP12038 | 154747648 | [147] | 50711001 |
| MLc8 | 57543_08647 | 0 | ON | HIP62207 | 70991616 | [67] | 50322086 |
| MLc8 | 57543_08647 | 1 | OFF | HIP61072 | 70991616 | [67] | 50335692 |
| MLc8 | 57543_08647 | 2 | ON | HIP62207 | 70991616 | [67] | 50340908 |
| MLc8 | 57543_08647 | 3 | OFF | HIP61074 | 70991616 | [67] | 50322149 |
| MLc8 | 57543_08647 | 4 | ON | HIP62207 | 70991616 | [67] | 50355253 |
| MLc8 | 57543_08647 | 5 | OFF | HIP61114 | 70991616 | [67] | 50346731 |

Total parcial (todos os 8 sinais × 6 arquivos): **2.44 GB**.

## 5. Sugestão de primeiro download mínimo (UMA estrela)

**HIP 62207, sessão 57543_08647** (2 sinais — MLc3 forte, S/N 57,5, e MLc8, S/N 34 —, cadence ABACAD completo, 6 arquivos):

- Leitura parcial (recomendada): 2 sinais × 6 arquivos ≈ 12 × ~50 MB ≈ **0,62 GB medido** (MLc3 312 MB + MLc8 302 MB), aguardando ok da PHASEONE.
- Alternativa 'arquivo inteiro' (só 1 ON, ~15,4 GB) NÃO é útil sozinha: o filtro ON×OFF precisa dos 6 arquivos.
- Por que essa: MLc3/MLc8 têm S/N alto e deriva pequena (−0,05 e −0,126 Hz/s), os mais fáceis de recuperar; MLc7 (HIP 13402, S/N 129) é a alternativa. Deixar MLc1 por último (S/N 6,5, o mais fraco; 1188,5 MHz fica logo abaixo da região 1,2–1,34 GHz que o paper exclui por notch analógico).

## 6. Lacunas

- md5/ID do archive dos 18 OFF; API do archive devolveu 500.
- Frequência exata do pico, em que dos 3 ON cada sinal foi marcado, parâmetros turboSETI de Ma — desconhecidos.
- Reobservação de 22 maio 2022 do paper (72 eventos): dados não localizados no archive (provavelmente fora do Open Data) — desconhecido.
- Outras sessões das mesmas estrelas (HIP13402: 57661_33091; HIP118212: 57838_67094; HIP62207: 57823_24797; HIP56802: 57829_13483) existem no CSV do autor e servem de controle 'mesma estrela, outra sessão' (URLs não verificadas ainda).

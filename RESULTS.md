# RESULTS — passo 1: HIP 62207, sessão 57543_08647 (MLc3 e MLc8) — 2026-12-09

Tudo conforme PREREG.md (v1.0 + Adendos 1, 1b, 2). Nada aqui é descoberta. sha256 de entradas/saídas em `data/MANIFEST.sha256`; versões em `requirements.lock`.

## Leitura (HTTP Range, sem baixar arquivos inteiros)
- 6 arquivos (A1 ON HIP62207 scan 0033; B OFF HIP61072 0034; A2 ON 0035; C OFF HIP61074 0036; A3 ON 0037; D OFF HIP61114 0038), chunks 193 (MLc3, canal 202 660 352) e 67 (MLc8, canal 70 991 616), 16 integrações cada.
- 192 buffers brutos comprimidos (6×2×16) = **614 332 639 bytes (0,614 GB)**; sha256 de cada um em `data/raw_buffers.sha256`. Buffers temporários apagados (`data/raw_tmp/` vazio).
- 12 snippets de 65 536 canais (~186 kHz) em `snippets/` (49 MB). Verificação: linha 5 do snippet MLc3 ON1 idêntica à releitura direta remota (bit a bit).
- API do archive: **HTTP 500 de novo** (2026-12-09 15:12).

## turboSETI 2.3.2 (max_drift 10 Hz/s, snr 10, n_coarse_chan=1; Adendos 1/1b)
Hits (top hit por arquivo; deriva com sinal turboSETI = frequência crescente positiva):

| Sinal | Scan | Papel | Alvo | Freq (MHz) | Deriva (Hz/s) | SNR |
|---|---|---|---|---|---|---|
| MLc3 | 0033 | A1 ON | HIP62207 | 1351.623638 | +0.0526 | 92.5 |
| MLc3 | 0034 | B OFF | HIP61072 | 1351.623658 | +0.0526 | 11.7 |
| MLc3 | 0035 | A2 ON | HIP62207 | 1351.623678 | +0.0631 | 76.8 |
| MLc3 | 0036 | C OFF | HIP61074 | — | — | <10 |
| MLc3 | 0037 | A3 ON | HIP62207 | 1351.623723 | +0.0631 | 42.8 |
| MLc3 | 0038 | D OFF | HIP61114 | — (snr5 exploratório: 1351.623743, +0.0631, SNR 8.8) | | <10 |
| MLc8 | 0033 | A1 ON | HIP62207 | 1724.970630 | +0.1471 | 25.0 |
| MLc8 | 0034/36/38 | OFF | — | — | — | <10 (e <5 perto da trilha: exploratório) |
| MLc8 | 0035 | A2 ON | HIP62207 | 1724.970741 | +0.1471 | 49.3 |
| MLc8 | 0037 | A3 ON | HIP62207 | 1724.970849 | +0.1366 | 53.5 |

- MLc3: as frequências dos 3 ON + OFF1 + OFF3 caem na MESMA trilha contínua (~+0,05–0,06 Hz/s extrapolada entre scans: .623638 → .623658 (OFF1, +375 s) → .623678 (+750 s) → .623723 → .623743 (OFF3)). É uma portadora única presente ao longo de toda a sequência, mais forte nos ON, fraca nos OFF.
- MLc8: trilha contínua só nos 3 ON (deriva +0,14 a +0,15; salto entre scans = deriva×750 s ≈ 110 Hz, confere), nada compatível nos OFF.
- `find_event_pipeline` (filter_threshold=3): **MLc3 = nenhum evento** (hit em OFF); **MLc8 = 1 evento** (3 ON, 0 OFF). CSVs em `runs/*/events_thr*.csv`.

## Controles
1. **OFF-only:** MLc3 FALHA (hit em OFF1 SNR 11,7, mesma frequência/deriva; OFF3 SNR 8,8 em rodada exploratória snr=5). MLc8 passa (sem hit nos 3 OFF ≥10; nada na trilha ≥5).
2. **Rotulagens ON/OFF alternativas (exaustivo, 20 = C(6,3), seed 20261209 só ordena a execução):** MLc3: 0/20 rotulagens com evento (inclusive a verdadeira). MLc8: **1/20** (só a verdadeira). p empírico mínimo atingível = 0,05; pelo Adendo 1 item 6 esse controle não sustenta sozinho nenhum "sinal de interesse". Não rodei ≥1000 permutações (impossível, só 20 rotulagens distintas).
3. **Injeção setigen** (seed 20261209+2, deriva de entrada +0,10 Hz/s, S/N nominal 30, 43 kHz fora do MLc3, só nos 3 ON, trajetória contínua entre scans): recuperada pelo turboSETI como 1 evento (deriva 0,105; SNR 24,5–27,2 nos 3 ON; 0 em OFF). N=1 injeção: **não é curva de completude**; apenas prova que a cadeia recupera um sinal desse tipo e que o filtro ON/OFF o aceita. Observação: a 1ª versão da injeção (mesma f_start em cada scan, sem continuidade) NÃO foi recuperada como evento — erro meu de desenho, corrigido; ambas rodadas descritas em NOTES.md.
4. **Outras estrelas / mesma estrela outra sessão:** NÃO rodado neste passo.
5. **RFI manual (exploratória, não versionada):** 1351,62 MHz e 1724,97 MHz — não chequei tabela de alocações; intermodulação/clock não testados.

## Vereditos
| Sinal | Veredito pré-registrado (literal) | Leitura pós-hoc (Adendo 2) |
|---|---|---|
| MLc3 (1351.6254 MHz) | **REPRODUZIDO + EXPLICADO POR RFI/ARTEFATO** (3 ON batem; critério (c) falha: portadora contínua também em OFF1 e OFF3; critério de deriva passa com tolerância 3σ=0,30) | idem; vale com qualquer convenção de sinal |
| MLc8 (1724.9726 MHz) | **NÃO REPRODUZIDO pelo critério literal de deriva (sinal oposto: +0,14 vs −0,126(10)).** | Com a convenção de índice do paper (evidência: dados do próprio Ma + injeção setigen) as magnitudes batem e o sinal é só-ON, sem hit em OFF, passa o controle de rotulagens (1/20) e a injeção: **"reproduzido (parcial) — pendente de controles"** (NÃO 'sinal de interesse': faltam outras estrelas/outra sessão/RFI versionada). Precisa de ok da PHASEONE para adotar. |

Nada disso é descoberta. O degrau "viu de novo?" não foi tocado.

## Estranho / ressalvas
- Sinal da deriva da Tabela 1 é oposto ao do turboSETI nos 2 sinais (ver Adendo 2).
- MLc8 é uma trilha limpa, contínua entre os 3 ON, com saltos entre scans consistentes com deriva constante: assinatura típica de transmissor terrestre/em órbita visto só no ON por acaso de pointing? Não sei; falta o controle "outras estrelas / outras sessões" e a checagem versionada de RFI para saber.
- Só top hit por arquivo é listado quando só há 1 hit ≥ snr 10 na janela; janela de apenas 65 536 canais (~186 kHz).
- Patch local de 1 linha no turbo_seti (numpy 2) — ver Adendo 1b.
- MJD da Tabela 1 e reobservação 2022 continuam **não resolvidos**.

## Gráficos
- `plots/MLc3_HIP62207_cadence.png`, `plots/MLc8_HIP62207_cadence.png` (6 painéis ABACAD, janela 2800 Hz).

## Questão em aberto (2026-12-09 16:05) — sinal da deriva
A deriva medida por turboSETI (e nos recortes do próprio Ma, `src/drift_sign_ma_pkl.py`) tem sinal OPOSTO ao da Tabela 1 em MLc3 e MLc8; nos recortes do Ma isso também vale para MLc5, MLc6 e MLc7 (5 casos mensuráveis; MLc1/MLc2/MLc4 inconclusivos). Se for sistemático (convenção de índice vs frequência absoluta, foff<0), é uma possível **nota de reprodutibilidade sobre o trabalho de Ma et al. 2023** — NÃO uma acusação de erro; o plano de prova está em PLAN_MLc8.md §1.
Pista: reobservação de 2022 — cadence HIP62207 MJD 59718 (AGBT22A_999_27, blc42) cobre 1689–1876,5 MHz; identidade com a reobservação de 21/05/2022 do paper não resolvida.

---
## Execução do PLAN_MLc8 (Adendo 3) — 2026-12-09, ~15:50–16:25 America/Vancouver
Rede lida nesta etapa: ≈1,68 GB (vizinhos 0,901 GB; reobs 59718 0,296 GB; 2 produtos `.0002` 0,482 GB; fontes RFI ~6 MB). Todos os buffers brutos com sha256 e apagados após extração.

### 1. Convenção de sinal da deriva (P1–P4)
| prova | resultado |
|---|---|
| P1 foff | < 0 em todos os arquivos (armazenamento em frequência decrescente) |
| P2 injeção setigen ±0,10 Hz/s (seed 20261209+3) | turboSETI devolve +0,105 / −0,105 (−0,095) **nas duas orientações do eixo** (descendente original e invertido, foff>0); MLc8 real = +0,137…+0,147 nas duas ⇒ turboSETI = setigen = frequência absoluta crescente (`runs/convention/p2_results.json`) |
| P3 recortes do próprio Ma (`top_8_data.pkl`) | deriva em freq. absoluta de sinal **oposto** ao da Tabela 1 nos 5 casos mensuráveis (MLc8: +0,140/+0,143 vs −0,126) |
| P4 código/README do Ma | **inconclusivo**: nenhum código público (branches 4096_pipeline, main, dev, 256_pipeline) mostra como a deriva da Tabela 1 foi calculada/reportada; só o README ("reverse frequency axis to create the plots") e o bug de inclinação da simulação |

**Status: QUESTÃO DE REPRODUTIBILIDADE EM ABERTO** (não é acusação). P1–P3 concordam entre si (a deriva nos dados, inclusive nos recortes do autor, é positiva em frequência absoluta), mas P4 não demonstra a convenção usada na Tabela 1, então a regra "só se as 4 concordarem" não é satisfeita. Hipótese mais simples, não provada: a Tabela 1 reporta a deriva no eixo de índice de canal (foff<0) e não em frequência absoluta.

### 2a. Vizinhos na mesma sessão (regra pré-registrada) — `runs/controls_2a/*/controls.json`
Hit compatível = ±2 kHz da trilha de MLc8 extrapolada a +0,14 Hz/s e |d−0,14| ≤ 0,05 Hz/s, qualquer ON/OFF.
| cadence | hits snr≥10 por arquivo (janela 186 kHz) | compatíveis | detalhe |
|---|---|---|---|
| 57543_06379 (ON HIP47513; ~38 min antes) | 1,1,1,1,1,1 | **6/6 (3 ON + 3 OFF)** | 1724,970324→1724,970560 MHz, d=+0,126…+0,147; SNR ON 10,4/24,5/16,6, **OFF 128/199/144** |
| 57543_10898 (ON HIP66459; logo depois) | 0,0,0,0,1,0 | 0 | 1 hit em A3 ON 1724,971124, d=+0,084 (fora da tolerância por 0,006), SNR 12,9; snr5 mostra continuação fraca da mesma trilha |
| 57543_13131 (ON HIP68337) | 0,1,0,0,0,0 | **1 (OFF HIP67120)** | 1724,971229, d=+0,095, SNR 10,4; snr5 segue a trilha em 3 scans seguintes |
Linha de base: fora da trilha, **nenhum** outro hit ≥10 na janela nos 18 arquivos. Eventos find_event (filtro 1/2/3): 06379 3/0/0; 10898 1/1/0; 13131 0/0/0.
⇒ **A mesma portadora com deriva ≈+0,14 Hz/s atravessa a sessão 57543 por >2 h, em 4 cadences e em várias direções de apontamento, inclusive muito mais forte em OFF.** Regra disparada: **"reproduzido e explicado por RFI"**. Gráfico: `plots/MLc8_session57543_track.png`.

### 2b. Mesma estrela, outra sessão — HIP62207 MJD 59718 (2022-05-19 22:55 UTC), AGBT22A_999_27 blc42
- **Identidade com a reobservação do paper: provável, NÃO confirmada.** A favor: as 5 estrelas do paper aparecem reobservadas em sequência no arquivo: HIP54677, HIP56802, HIP62207 (MJD 59718, 19/05 UTC), HIP118212 (MJD 59719, 20/05 06:33 UTC), HIP13402 (MJD 59720, **21/05** 12:46 UTC, AGBT22A_999_28). Hipótese: o paper dá a data do fim da campanha (21/05). Contra/ambíguo: o paper diz 21/05 para as reobservações e o cadence de HIP62207 é de 19/05; não há log oficial ligando. Rótulo do controle: **"mesma estrela, outra sessão (2022); provavelmente parte da reobservação do paper"**.
- Resultado: **0 hits snr≥10 em todos os 6 arquivos** na janela de ~186 kHz centrada em 1724,9726 MHz; em snr≥5 só hits de ruído (16–20/arquivo, máx SNR 7,7, nenhum com deriva compatível). Regra 2b ⇒ **"não reaparece — consistente com o paper"**; limite superior: SNR < 10 (nenhum hit ≥ 7,7 na janela). Ressalva: o deslocamento Doppler topocêntrico entre 2016 e 2022 não foi modelado (a janela de ±93 kHz deve cobrir, sem prova). Gráfico: `plots/MLc8_HIP62207_59718_cadence.png`.

### 3. RFI versionada — `rfi_sources/SOURCES.tsv` (URL, acesso, sha256)
- eCFR 47 CFR 2.106 (versões 2016-12-15 — a mais antiga disponível — e 2022-05-19): nota 5.384A — 1710–1885 MHz identificada para IMT; 1710–1780 MHz = AWS (móvel). **Casa a banda, não casa o tipo de sinal** (LTE/AWS é banda larga; MLc8 é portadora de poucos Hz com deriva). Registrado como compatível-com-alocação, não como explicação.
- FCC fcctable.pdf: **fetch falhou (HTTP 403)**, substituído pelo eCFR.
- NTIA chart PDF baixado (sha registrado); é gráfico, sem texto extraível; nada específico sobre 1724,97.
- GBT RFI scans (L 1,685–1,735 e 1,73–1,78 GHz): cobrem ~2018–2024 (não 2016); nenhuma linha persistente visível em 1,72497 GHz na resolução da imagem. Não casa.
- Intermodulação (produtos `.0002` de ON1 e OFF1, sha no SOURCES.tsv; 300 portadoras fortes z>20; f = a·f1 + b·f2, |a|+|b| ≤ 3, tolerância 1 canal 2,86 kHz): 2 combinações em 1724,9707 em cada arquivo, mas 27% (ON1) e 17% (OFF1) de 500 frequências-controle têm ≥2 ⇒ **indistinguível do acaso; não casa** (`runs/intermod/*.json`).
- Múltiplos de clock: sem lista versionada ⇒ exploratório, fora do veredito.

### Veredito final MLc8 (pré-registrado)
**REPRODUZIDO + EXPLICADO POR RFI** — pelo controle 2a (mesma trilha em cadences vizinhos, inclusive em OFF, regra fixada no Adendo 3 antes de ler os dados). Leitura literal paralela: se a deriva da Tabela 1 (−0,126) for tomada no sentido de frequência absoluta, o veredito literal seria "NÃO REPRODUZIDO"; **em nenhuma das leituras MLc8 chega a "sinal de interesse"**. Nada aqui é descoberta. O degrau "viu de novo?" não foi subido (2b não reapareceu, de qualquer forma).

---
## MLc7 (HIP 13402, 1487,482046 MHz, sessão 57544_51645) — 2026-12-09 ~16:20–16:50 America/Vancouver — protocolo do Adendo 4
Rede: ≈1,69 GB (cadence principal 0,298 GB; 18 vizinhos 0,902 GB; 2 `.0002` 0,484 GB; fontes RFI <1 MB). sha256 de todos os buffers (`data/raw_buffers_mlc7_main.sha256`, `data/raw_buffers_mlc7_neighbors.sha256`), buffers apagados.

### Recuperação (turboSETI snr 10) — `runs/MLc7_snr10/`
| scan | hit | deriva (Hz/s, freq. absoluta) | SNR |
|---|---|---|---|
| A1 ON HIP13402 | 1487,476704 | −0,074 | 140,7 |
| B OFF HIP11915 | — | | |
| A2 ON HIP13402 | 1487,476645 | −0,105 | 164,6 |
| C OFF HIP12005 | — | | |
| A3 ON HIP13402 | 1487,476571 | −0,116 | 189,1 |
| **D OFF HIP12038** | **1487,476531** (exatamente na trilha extrapolada, ~5 Hz) | −0,147 | 12,0 |
- (a) frequência: −5,3 kHz do valor da Tabela 1, dentro de ±5,81 kHz ✔. (b-literal) Tabela 1 +0,10(2): **falha** (sinal oposto). (b-abs, dependente da questão em aberto) |d+0,10| ≤ 0,06: ✔ nos 3 ON. (c) só nos ON: **falha** (hit em OFF3).
- find_event: filtro 1 = 3 hits; filtros 2/3 = **0 eventos** (o hit em OFF3 veta).
- Rotulagens (20): 0/20 com evento, inclusive a verdadeira (por causa do OFF3).
- Injeção setigen (−0,10 Hz/s, S/N 30, seed 20261209+5): recuperada nos 3 ON com −0,105/−0,105/−0,095, SNR 28–30 ✔ (de novo: setigen e turboSETI concordam no sinal absoluto; MLc7 também tem sinal oposto ao da Tabela 1, como nos recortes do Ma).

### Vizinhos de sessão (item 6) — `runs/mlc7_controls_2a/*/controls.json`
d_ref = −0,0736 (ON1), trilha extrapolada a partir de 1487,476704.
| cadence | compatíveis (±2 kHz, |d−d_ref| ≤ 0,05) | detalhe |
|---|---|---|
| 57544_49383 (ON HIP114886, antes) | 0 | nenhum hit ≥10 na janela |
| 57544_53771 (ON HIP12493, depois) | **1 (OFF HIP11124, d −0,116, SNR 92,1)** | + OFF HIP11029 na trilha (d −0,137, SNR 63,1; fora da tolerância por 0,013); ON: nada |
| 57544_55945 (ON HIP12530) | **3/3 OFF** (HIP11124 SNR 43,0; HIP11136 58,1; HIP11139 19,0; d −0,08…−0,09) | ON: nada |
Linha de base: fora da trilha, 0 hits ≥10 nos 18 arquivos. ⇒ a mesma portadora (≈−0,1 Hz/s) continua por >1 h depois do cadence de MLc7 e aparece em **direções OFF** de outras estrelas ⇒ **regra disparada: RFI**. Gráfico: `plots/MLc7_session57544_track.png`.

### RFI versionada em 1487,48 MHz (`rfi_sources/SOURCES.tsv`)
- eCFR 47 CFR 2.106 (2016-12-15 e 2026-12-01): 5.343 (Região 2, 1435–1535 MHz: telemetria aeronáutica tem prioridade), 5.344 (EUA: 1452–1525 MHz fixo e móvel, primário), US84 (estações auxiliares de baixa potência, secundário). Banda ocupada por serviços ativos, mas telemetria modulada não é uma portadora de poucos Hz ⇒ registrado, **não casa** pela definição do Adendo 4 item 8.
- GBT RFI scan L 1,46–1,51 GHz (~2018–2024): só eventos esporádicos, nenhuma linha persistente em 1,4875 GHz. Não casa.
- Intermodulação (.0002 ON1/OFF1, seed 20261209+6): 0 combinações. Não casa.
- Clock: exploratório.

### Item 7 (mesma estrela, outra sessão): **não rodado** — condição pré-declarada (MLc7 sobreviver aos itens 2–6) não satisfeita.

### Veredito MLc7 (pré-registrado)
**REPRODUZIDO + EXPLICADO POR RFI** — controle de vizinhos (4 hits compatíveis em OFF de 2 cadences) e, além disso, hit no OFF3 do próprio cadence, sobre a trilha. Leitura literal paralela (deriva da Tabela 1 com sinal): "NÃO REPRODUZIDO". Em nenhuma leitura chega a "sinal de interesse". Nada aqui é descoberta.
Gráficos: `plots/MLc7_HIP13402_cadence.png`, `plots/MLc7_session57544_track.png`.

---
## MLc5 e MLc4 (HIP 54677, sessão 57517_08789) — 2026-12-09 ~17:30–18:40 America/Vancouver — Adendos 5 e 5b
Rede: ≈3,98 GB (MLc5: principal 0,305 + vizinhos 0,905; MLc4: principal 0,306 + vizinhos 0,916; pente ±4 MHz 0,613; pente 1 MHz (chunk 185) 0,306; 2 `.0002` 0,483; fontes RFI ~1 MB). sha256 de todos os buffers em `data/raw_buffers_{mlc5,mlc4}_{main,neighbors}.sha256`, `data/raw_buffers_comb57517.sha256`, `data/raw_buffers_comb1MHz.sha256`; buffers apagados. df verificado antes de cada download (mínimo visto: 24 GB livres).

### Recuperação (turboSETI snr 10)
| | A1 ON | A2 ON | A3 ON | OFFs |
|---|---|---|---|---|
| MLc5 | 1376,984409, d +0,116, SNR 82,2 | 1376,984511, +0,137, 49,9 | 1376,984613, +0,126, 37,9 | nada na trilha |
| MLc4 | 1372,984455, +0,116, 52,2 | 1372,984557, +0,126, 28,9 | 1372,984662, +0,105, 24,3 | nada na trilha |
- (a) frequência dentro de ±5,81 kHz da Tabela 1 (−4,3 kHz e −3,1 kHz) ✔; (b-literal, −0,11) **falha** (sinal oposto, de novo); (b-abs) ✔; (c) só ON ✔ (no cadence principal).
- find_event filtro 3: evento presente nos dois; rotulagens 1/20 (só a verdadeira) nos dois; injeção setigen −0,11 Hz/s (seeds 20261209+7 / +8) recuperada nos 3 ON (−0,116/−0,105/−0,105) nos dois ✔.
- Outros itens na janela de MLc5: portadora estacionária 1376,953125 MHz (SNR ~33 000, em todos os arquivos e vizinhos) = centro de canal grosso (pico DC do PFB), não relacionada; burst só no ON2 (1377,04–1377,08, d ≈ −0,2), também visto na janela de MLc4 (1373,01–1373,07).

### Vizinhos de sessão (57517_06643 / 11190 / 13252), regra estrita SNR ≥ 10
- MLc5: **0 hits compatíveis** (o único hit ≥10 por arquivo é o pico DC). MLc4: 0.
- Exploratório (pós-hoc, fora do veredito): MLc5 tem 3 hits sub-limiar (SNR 6,9–8,3) a ≤17 Hz da trilha extrapolada com deriva compatível (06643 ON3 HIP53985; 11190 ON1 HIP54872; 13252 OFF HIP54217, a 1 Hz da trilha); acaso esperado ≈0,001. Empilhamento ao longo da trilha (`runs/mlc5_track_stack.json`): Fisher p = 0,019 nos 21 arquivos não-ON. MLc4: 1 hit sub-limiar (06643 ON1, SNR 7,5, 35 Hz).

### Par MLc4–MLc5 / pente (item 7 e Adendo 5b) — **evidência de RFI**
- Gêmeos: Δf observado = 3,999954 / 3,999954 / 3,999951 MHz nos 3 ON (constante a 3 Hz; a Tabela 1 dá 4,001100), mesma deriva, mesma evolução de SNR (razão 1,58/1,73/1,56). Sozinho não prova RFI (pré-declarado).
- Pente de 4 MHz (k = ±1: 1380,99 e 1368,99 MHz): nenhum membro compatível (a janela de 1380,99 tem RFI muito forte perto de GPS L3 1381,05 MHz, o que pode mascarar).
- **Pente de 1 MHz (Adendo 5b, gravado antes da leitura):** os dois hits estão ≈15,6 kHz abaixo de um MHz inteiro. Lendo o chunk 185:
  - **1374,984432 MHz (k=2): portadora na trilha prevista em TODOS os 6 scans — ON SNR 32 210 / 15 226 / 14 980 e OFF SNR 1 817 / 2 147 / 1 305**, deriva +0,116…+0,126.
  - 1375,98 (k=1): ON1 SNR 18,0, ON2 10,4 (ON3 7,5 sub-limiar). 1373,98 (k=3): ON1 SNR 11,3.
  - ⇒ MLc4 e MLc5 são membros fracos de um **pente de tons em N MHz − 15,6 kHz**, todos com a mesma deriva; o membro mais forte aparece nos OFF. O pente é ~10× mais forte apontando para HIP54677 do que para os OFF, por isso os membros fracos só passam do limiar nos ON — exatamente o mecanismo de falso positivo. Gráfico: `plots/MLc45_comb_1MHz.png`.
- Intermodulação (.0002 ON1/OFF1): 0 combinações nos dois alvos; Δf casa diferenças de portadoras no nível do acaso (40% / 18% dos controles). Não casa.

### RFI versionada (`rfi_sources/SOURCES.tsv`)
- eCFR 2.106: 1350–1390 MHz = radiolocalização / fixo e móvel militar (G27), 1350–1370 radionavegação aeronáutica (5.334); 1370–1400 passivo secundário (5.339). Radares pulsados não são portadoras de poucos Hz ⇒ registrado, não casa.
- GBT RFI scans L 1,325–1,375 e 1,37–1,42 GHz: nada persistente em 1,373/1,377; linha fraca recorrente perto de 1,375 GHz e bloco de GPS L3 (~1,381). Não casa diretamente.
- Clock: o pente em N MHz − 15,6 kHz sugere sintetizador com passo de 1 MHz e referência deslocada — **exploratório** (sem lista versionada de relógios), mas a medição do pente em si é dado versionado (sha nos manifestos) e é o que entra no veredito.

### Vereditos (pré-registrados)
- **MLc5: REPRODUZIDO + EXPLICADO POR RFI** — membro de um pente terrestre de 1 MHz cujo membro mais forte (1374,98 MHz) está nos OFF (Adendo 5 item 7(i) / 5b). Leitura literal paralela (sinal da deriva da Tabela 1): "NÃO REPRODUZIDO".
- **MLc4: REPRODUZIDO + EXPLICADO POR RFI** — mesma evidência (gêmeo de MLc5, mesmo pente). Literal paralelo: "NÃO REPRODUZIDO".
- Nenhum chega a "sinal de interesse". Nada aqui é descoberta. "Mesma estrela, outra sessão" não foi lida (desnecessário).
Gráficos: `plots/MLc5_HIP54677_cadence.png`, `plots/MLc4_HIP54677_cadence.png`, `plots/MLc45_comb_1MHz.png`, `plots/MLc5_session57517_track.png`.

---
## MLc6 (HIP 56802, 1435,940307 MHz, sessão 57522_13197) — 2026-12-09 ~17:55–18:45 America/Vancouver — Adendo 6
Rede: ≈1,96 GB (chunk 164 inteiro ×6 = 0,303 GB, contém MLc6 e pente k=+1,+2; chunk 165 ×6 = 0,304 GB, pente k=−1,−2; 17 vizinhos 0,865 GB; 2 `.0002` 0,483 GB; GBT <1 MB). sha256 em `data/raw_buffers_mlc6_{c164,c165,neighbors}.sha256`; buffers e chunks inteiros apagados. df antes de cada download (sempre 24 GB livres).

### Recuperação (turboSETI snr 10) — `runs/MLc6_snr10/`
| A1 ON | A2 ON | A3 ON | OFFs |
|---|---|---|---|
| 1435,943417, d +0,210, SNR 17,3 | 1435,943582, +0,200, 63,5 | 1435,943732, +0,158, 68,4 | nada |
- (a) +3,1 kHz da Tabela 1 ✔; (b-literal −0,18) **falha** (sinal oposto — 7º caso); (b-abs) ✔; (c) só ON ✔.
- find_event filtro 3: evento; rotulagens 1/20 (só a verdadeira); OFF-only limpo.
- Injeção setigen −0,18 Hz/s (seed 20261209+10): recuperada −0,179/−0,168/−0,179 ✔. (Desvio de processo registrado: a 1ª rodada injetou −0,11 por um valor fixo no script; refeita com −0,18 conforme o Adendo 6; script corrigido.)

### Vizinhos de sessão — regra mecânica (d_ref = +0,210 do ON1, |d − d_ref| ≤ 0,05)
- 57522_11008 (antes, GJ473AB): 0 hits ≥10. 57522_17744 (HIP60759): 0 hits ≥10.
- **57522_15605 (logo depois; 5 arquivos, scan 0017 inexistente): hits ≥10 nos 3 OFF**, a −88…−210 Hz da trilha extrapolada: HIP58843 d +0,147 SNR 17,5; HIP58862 +0,116 SNR 14,4; HIP58864 +0,095 SNR 11,4. **Frequência ✔, deriva fora da tolerância** (Δd = 0,063–0,115 > 0,05) ⇒ a regra mecânica **não dispara**.
- Exploratório (pós-hoc) — continuidade (`runs/mlc6_continuity.json`): encadeando os 3 hits de MLc6 com os hits seguintes (≥10 e sub-limiar) em HIP59816 (ON), HIP58843/58862/58864 (OFF) e HIP60759 (ON), a frequência de cada hit bate com a integral trapezoidal das derivas medidas a −6…+6 Hz (8 de 9 passos; um de 12 e um de 18 Hz). É **uma só portadora, contínua por ~1,6 h, com deriva decaindo de +0,21 para +0,01 Hz/s, vista em 6 alvos diferentes (ON e OFF)** — não localizada em HIP56802. Gráfico: `plots/MLc6_session57522_track.png`.

### Pente em N MHz (k = ±1, ±2) — `runs/mlc6_comb/`
- Nenhum membro compatível em nenhum k. Ressalva: as janelas k=+1 e k=−2 ficam na borda de um canal grosso (bandpass) e deram 0 hits mesmo em snr 5; refeito exploratório com bandpass achatado (`runs/mlc6_comb_flat/`): continua sem membro. Pente: **negativo**.

### RFI versionada (`rfi_sources/SOURCES.tsv`)
- eCFR 2.106: 1435,94 MHz está logo acima de 1435 MHz, início da faixa de telemetria aeronáutica (5.343, 1435–1535 MHz; EUA 1452–1525 fixo/móvel 5.344; US84 aux. baixa potência). Telemetria é modulada/larga, não portadora de poucos Hz ⇒ registrado, não casa.
- GBT RFI scan L 1,415–1,465 GHz: nada persistente em 1,4359 GHz. Não casa.
- Intermodulação (.0002 ON1/OFF1): 0 combinações. Não casa. Clock: exploratório.

### Veredito MLc6
- **Resultado mecânico das regras:** nenhuma regra de RFI dispara (vizinho falha só na tolerância de deriva; pente, intermodulação e eCFR negativos) ⇒ pela leitura b-abs, "reproduzido (parcial), pendente de controles"; pela leitura literal (sinal da deriva da Tabela 1), "NÃO REPRODUZIDO".
- **Veredito final aplicado: REPRODUZIDO + EXPLICADO POR RFI (provável), por rebaixamento** — cláusula pré-registrada "falso positivo é o inimigo principal: em dúvida, rebaixar" (Adendo 5 item 9, herdada pelo Adendo 6 item 9). Base: a mesma portadora aparece, com SNR ≥ 10 e na frequência prevista, nos 3 OFF do cadence seguinte, e a continuidade de frequência bate com a deriva medida a poucos Hz. A tolerância de deriva fixa (±0,05 em torno da deriva do ON1) não previa uma deriva que muda com o tempo — lição registrada para os próximos adendos (usar d local / continuidade).
- Não é "sinal de interesse". Nada aqui é descoberta. PHASEONE pode preferir registrar o resultado mecânico; os dois estão acima.
Gráficos: `plots/MLc6_HIP56802_cadence.png`, `plots/MLc6_session57522_track.png`.

## MLc2 — HIP118212, 1347.862244 MHz, −0.44 Hz/s, sessão 57752_78580 (Adendo 7, PREREG sha 55cf374e…)
Concluído 2026-12-09 18:19 America/Vancouver. Rede no turno ≈ 2.33 GB (1.85 GB .0000 Range + 0.48 GB dois .0002). raw buffers: data/raw_buffers_mlc2_{c196,c197,c198,neighbors,0002}.sha256; data/raw_tmp vazio.

**Veredito preregistrado: NÃO REPRODUZIDO** (critério c falha) — contexto aponta **RFI (provável)**. Nada acima de "sinal de interesse"; aqui nem isso.

| critério | resultado |
|---|---|
| (a) ±5.81 kHz | ✓ trilha em 1347.8616–1347.8623 |
| (b-literal) d≈−0.44 | ✗ sinal medido +0.43/+0.45 (+0.48 sub-limiar) — questão de reprodutibilidade aberta (P4) |
| (b-abs) d≈+0.44 | ✓ |
| (c) 3 ON SNR≥10, nenhum OFF | ✗ ON1 só SNR **9.44** (1347.861643, +0.480); ON2 30.2 (1347.862006, +0.429); ON3 22.0 (1347.862311, +0.449). OFF: nada a ±2 kHz nem em snr5 |
| find_event f3 | 2 linhas, mas são do membro k=−2 (1347.806), não MLc2. Rotulagens: 1/20 (a verdadeira) |
| injeção setigen (seed 20261209+12, d=−0.44 lido de FILES.md) | recuperada −0.439/−0.439/−0.449, SNR 31/28/34 ✓ (pipeline sensível) |
| vizinhos regra 6a (antiga, d_ref = hit ON1 sub-limiar +0.480; ON1 sem hit ≥10, declarado) | não dispara em 57752_76405 / _80887 / _83026 |
| vizinhos regra 6b (continuidade, nova) | não dispara (cadeia só ON2→ON3) |
| pente N MHz k=±1,±2 | nenhum membro (k=+1 em borda de canal grosso, 0 hits snr5 → refeito com bandpass achatado exploratório: nada) |
| intermod .0002 (seed 20261222) | nenhuma portadora forte a <178 kHz; 0 casamentos a·f1+b·f2. Teste ΔF=27.9 kHz deu 34/29 vs ctrl 1.4 mas a linha de base (ΔF 1–10 MHz) **não é comparável** para ΔF pequeno → não informativo |
| eCFR 2016 | 1300–1350 MHz: radionavegação aeronáutica (radares de solo + transponders) e radiolocalização — alocação ativa, sem identificação específica |
| GBT RFI scan L_1.325_1.375 (sha d3888a26…) | emissores intermitentes ~1.3475–1.348 GHz em 2019/2021/2024 (não cobre 2016; resolução grossa) — exploratório |

**Evidência-chave de RFI (exploratória, não preregistrada como pente N MHz):** MLc2 é um membro de um **pente local de espaçamento ~27.65 kHz** com 3 trilhas paralelas de mesma deriva (+0.43…+0.58): k=0 (MLc2), k=−1 1347.834 (ON 26.9/83.9/60.7 **e OFF1 HIP117207 10.4, OFF2 8.0 (sub), OFF3 HIP117334 11.3**), k=−2 1347.806 (ON 10.6/26.1/21.3); k=+2 sub-limiar em OFF2 (1347.917126, 7.6). A regra 6b aplicada ao membro k=−1 **dispara** nos OFF próprios (resíduos 2.1 Hz e 0.13 Hz). O membro k=−1 também aparece no cadence anterior (57752_76405: OFF HIP116944 SNR 11.3 d+0.80; ON HIP117795 10.9 d+0.79) e extrapola para ON1 com resíduo de ~31 Hz, mas com deriva diferente (0.79 vs 0.53) → regra formal não liga. Membros irmãos de mesma deriva vistos em OFF de outras estrelas ⇒ "em dúvida, rebaixar": RFI provável.

Plots: plots/MLc2_HIP118212_cadence.png, plots/MLc2_session57752_track.png. Runs: runs/MLc2_snr10, runs/MLc2_snr5, runs/MLc2_perm.log, runs/inject_MLc2/, runs/mlc2_controls_2a/, runs/mlc2_continuity_rule.json, runs/mlc2_continuity_combm1_expl.json, runs/mlc2_comb_{m2,m1,p1,p2}/, runs/mlc2_comb_flat/p1/, runs/intermod/mlc2_{ON1,OFF1}.json.

## MLc1 — HIP13402, 1188.539231 MHz, +1.11(25) Hz/s, S/N 6.53, sessão 57541_59531 (Adendo 8, PREREG sha b19a0901…)
Concluído 2026-12-09 18:42 America/Vancouver. Rede no turno ≈ 2.0 GB (0.60 GB chunks 247/248 ×6, ~0.92 GB vizinhos 18 chunks, 0.48 GB dois .0002, + headers). raw buffers: data/raw_buffers_mlc1_{c247,c248,neighbors,0002}.sha256; data/raw_tmp vazio.

**Veredito preregistrado: NÃO REPRODUZIDO** (critério c falha). Nenhuma regra de RFI dispara sobre a trilha MLc1; ambiente de RFI denso em volta (contexto, não veredito). Não é "sinal de interesse".

| critério | resultado |
|---|---|
| (a) ±5.81 kHz | ✓ ON1 1188.537762 (−1.47 kHz), ON2 1188.537036 (−2.20 kHz) |
| (b-literal) \|d−(+1.11)\| ≤ 0.75 | ✗ medido −1.072 (ON1) / −0.893 (ON2): sinal oposto (8º caso; P4 aberta) |
| (b-abs) \|d+1.11\| ≤ 0.75 | ✓ |
| (c) 3 ON SNR≥10, nenhum OFF | ✗ ON1 só **SNR 8.2** (sub), ON2 **10.7**, ON3 **ausente** (nada a ±2 kHz nem em snr5; no gráfico há talvez um traço muito fraco na posição prevista, não detectado). OFF: nada compatível |
| continuidade ON1→ON2 | frequência bate a 23 Hz (integral trapezoidal), mas \|Δd\| = 0.18 > 0.05 ⇒ a regra 6b não liga nem os dois ON |
| find_event f3 | 0 (ON3 vazio). Rotulagens: 0/20 |
| injeção setigen S/N 30 (seed 20261209+12, d=+1.11 lido de FILES.md) | recuperada +1.1035 ×3, SNR 25/32/29 ✓ |
| injeção extra S/N 6.53 (seed 20261209+14) | **não recuperada nem em snr 5** — no limiar do protocolo, um sinal com o S/N do paper não seria visto; NÃO REPRODUZIDO aqui é compatível com limite de sensibilidade |
| OFF-only (6a, d_ref = ON2 −0.893; 6b) | não dispara |
| vizinhos 57541_57267 / _61711 / _55054 (6a e 6b) | não dispara. (OFF HIP20806 tem hit 1188.540541 d −0.02 SNR 10.3, a 5 kHz da trilha prevista e deriva incompatível) |
| **P — portadoras paralelas (planejado)** | **0** portadoras com \|d−d_MLc1\| ≤ 0.15 a ≤100 kHz ⇒ nada a testar contra OFF |
| pente N MHz k=±1,±2 | nenhum membro compatível; k=+2 com 0 hits snr5 nos OFF → refeito com bandpass achatado (exploratório): nada |
| intermod .0002 ON1/OFF1 (seed 20261222; baseline ΔF corrigida) | 0 casamentos para os alvos; portadora forte mais próxima a 6.8 MHz (ON1) / 0.91 MHz (OFF1); teste ΔF=28.2 kHz: 79 vs ctrl 77.9 (frac 0.54) — **igual ao acaso**; confirma que o "34 vs 1.4" do MLc2 era artefato da baseline antiga |
| eCFR 2.106 (2016) | 1164–1215 MHz: radionavegação por satélite (5.328A: não reclama proteção da radionavegação aeronáutica); 960–1215 MHz: radionavegação aeronáutica (5.328; DME/TACAN, pulsado) |
| GNSS (Navipedia, sha em SOURCES) | GPS L5 / Galileo E5a / BeiDou B2a 1176.45 (BPSK(10), ~20.46 MHz ⇒ até ~1186.7): MLc1 a 1.9 MHz acima da borda do lóbulo principal; Galileo E5 AltBOC centro 1191.795 (MLc1 a 3.3 MHz, entre os lóbulos E5a/E5b); E5b/B2b 1207.14 (18.6 MHz); GLONASS L3 FDMA 1201+k·0.4375 (MLc1 não é canal) e L3OC 1202.025 (13.5 MHz). GNSS é espalhamento espectral, não portadora estreita ⇒ **nenhuma identificação**; geometria de satélites de 2016 não feita (sem fonte pública sem login) |
| GBT RFI scans L_1.145_1.195 / L_1.19_1.24 | banda L5/E5a forte e permanente 1.166–1.187 GHz; E5b/L3 1.200–1.215; 1.188–1.20 GHz com linhas intermitentes (2018–2024; não cobre 2016) — exploratório |

**Contexto exploratório (fora do veredito, reportado com transparência):**
- Família de ≥30 portadoras com deriva comum ≈ −0.40 Hz/s, espaçamento irregular de ~6–15 kHz, de ≤1188.35 a ≥1189.72 MHz, **presente só em ON1 (SNR até 24) e ON2 (mais fraca), ausente em OFF1 (entre eles), OFF2/OFF3 e ON3**. Falharia (c) de qualquer forma (ON3 ausente). Não é "paralela" ao MLc1 (deriva difere em 0.5–0.7). Continuidade 6b num membro: não dispara. ~1 h depois, no cadence vizinho 57541_61711, aparecem hits de deriva parecida (−0.34…−0.44) na mesma faixa em ON HIP21556 e OFF HIP21222 (um com SNR 10.0) — Δt > 1500 s e sem continuidade de frequência, então não liga pela regra; indício fraco de que é ambiente, não a estrela. Origem não determinada.
- Portadoras fortes e estáveis nos 6 arquivos (ON e OFF) em 1186.523 MHz (SNR ~10^5), 1186.68, 1187.50, 1187.62, 1187.72 MHz — banda movimentada.

Plots: plots/MLc1_HIP13402_cadence.png, plots/MLc1_session57541_track.png. Runs: runs/MLc1_snr10, runs/MLc1_snr5, runs/MLc1_perm.log, runs/inject_MLc1/, runs/inject_MLc1_snr6p53/, runs/mlc1_controls_main/, runs/mlc1_controls_2a/, runs/mlc1_continuity_rule.json, runs/mlc1_parallel_P.json, runs/mlc1_continuity_fam040_expl.json, runs/mlc1_comb_{m2,m1,p1,p2}/, runs/mlc1_comb_flat/p2/, runs/intermod/mlc1_{ON1,OFF1}.json.

## Resumo dos 8 sinais (Ma et al. 2023, Tabela 1) — 2026-12-09 18:42 America/Vancouver
Nenhum chegou a "sinal de interesse". Nada aqui é descoberta. O degrau "viu de novo?" não foi subido. Em todos os casos mensuráveis a deriva medida (turboSETI, convenção de frequência absoluta, validada por injeção setigen) tem **sinal oposto** ao da Tabela 1 — questão de reprodutibilidade em aberto (P4), não acusação.

| Sinal | Veredito | Evidência-chave | Deriva: literal (sinal da Tabela 1) vs absoluta |
|---|---|---|---|
| MLc1 HIP13402 1188.54 | **NÃO REPRODUZIDO** | só ON2 ≥10 (10.7); ON1 8.2 sub, ON3 ausente; nenhuma regra de RFI dispara; injeção com S/N do paper (6.53) não é recuperável no protocolo | literal ✗ (medido −1.07/−0.89 vs +1.11); abs ✓ |
| MLc2 HIP118212 1347.86 | **NÃO REPRODUZIDO**, RFI provável (contexto) | ON1 só 9.4; membro de pente local de 27.65 kHz cujo vizinho k=−1 está nos OFF (6b dispara nele) | literal ✗ (+0.43/+0.45 vs −0.44); abs ✓ |
| MLc3 HIP62207 1351.63 | **REPRODUZIDO + EXPLICADO POR RFI/ARTEFATO** | portadora contínua também em OFF1 e OFF3 | sinal oposto, mas passa literal pela tolerância 3σ (deriva pequena); abs ✓ |
| MLc4 HIP54677 1372.99 | **REPRODUZIDO + EXPLICADO POR RFI** | membro de pente de 1 MHz (N MHz − 15.6 kHz) com membro 1374.98 MHz em OFF | literal ✗ (NÃO REPRODUZIDO); abs ✓ |
| MLc5 HIP54677 1376.99 | **REPRODUZIDO + EXPLICADO POR RFI** | mesmo pente de 1 MHz (gêmeo do MLc4) | literal ✗ (NÃO REPRODUZIDO); abs ✓ |
| MLc6 HIP56802 1435.94 | **REPRODUZIDO + EXPLICADO POR RFI (provável), por rebaixamento** | mesma portadora nos 3 OFF do cadence seguinte, continuidade de frequência a poucos Hz; regra fixa falhou só na tolerância de deriva | literal ✗ (NÃO REPRODUZIDO); abs ✓ |
| MLc7 HIP13402 1487.48 | **REPRODUZIDO + EXPLICADO POR RFI** | hit no OFF3 do próprio cadence + 4 hits compatíveis em OFF de 2 cadences vizinhos | literal ✗ (NÃO REPRODUZIDO); abs ✓ |
| MLc8 HIP62207 1724.97 | **REPRODUZIDO + EXPLICADO POR RFI** | mesma trilha em cadences vizinhos, inclusive em OFF (controle 2a) | literal ✗ (+0.14 vs −0.126 ⇒ NÃO REPRODUZIDO); abs ✓ |

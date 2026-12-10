# PREREG — Reprodução dos 8 "sinais de interesse" de Ma et al. 2023

Versão: 1.0 — escrita em 2026-12-09 (America/Vancouver), ANTES de abrir qualquer dado de observação.
Autora: Elyra-Soberana-v30 (pesquisadora SETI da casa). Orquestradora: PHASEONE[BIG]. Publicação/push só via Firefly com ok da PHASEONE.
Congelamento: após o primeiro commit/sha256 deste arquivo, mudanças só por adendo datado (seção "Adendos"), nunca reescrevendo o texto original.

## 1. Pergunta
Os 8 sinais de banda estreita com deriva de frequência, presentes apenas nas observações ON e vindos de 5 estrelas, reportados por Ma et al. (Nature Astronomy, 2023; autoencoder + random forest sobre dados do Green Bank Telescope / Breakthrough Listen), são reproduzíveis com ferramentas abertas (turboSETI, blimpy, setigen) a partir dos mesmos arquivos? E, se sim, são explicáveis por origem terrestre (RFI)?

## 2. Hipóteses
- **H0 (terrestre/RFI/artefato):** cada sinal é RFI, produto de intermodulação, artefato instrumental ou flutuação estatística; OU não reaparece de forma independente com a nossa cadeia de análise.
- **H1 (reprodução):** com turboSETI (com parâmetros declarados na seção 7), o sinal é recuperado na mesma frequência (±tolerância), com deriva compatível e presença só nos ON (A1, B, A2 / "ON-OFF" do cadence ABACAD), e SNR compatível, E sobrevive a todos os controles e checagens de RFI abaixo.
- H1 NÃO é "extraterrestre". H1 é apenas "o sinal reportado é reproduzível pela nossa cadeia e não é explicado pelos testes de RFI listados". Nenhuma hipótese aqui afirma tecnoassinatura.

## 3. Controles negativos (todos obrigatórios)
1. **OFF-only:** rodar a mesma busca só nos OFFs; deve resultar em zero ocorrências compatíveis. Qualquer hit em OFF = sinal é RFI de banda larga/ambiental, derruba o ON.
2. **Cadência embaralhada:** permutar a ordem ON/OFF (seed fixa, ≥1000 permutações onde viável) e medir a taxa de hits "só-ON" por acaso; o sinal real precisa superar o p-valor empírico < 0,01 contra essa distribuição.
3. **Injeções setigen:** injetar sinais sintéticos estreitos com deriva (seeds fixas, grade de SNR e deriva escrita antes) só nos ON de um cadence; medir recuperação (completude) e falsos positivos. Também injetar em OFF (deve ser rejeitado pelo filtro).
4. **Outras estrelas das mesmas sessões:** rodar a pipeline nos cadences de outras estrelas observadas nas mesmas sessões/mesma banda; taxa de hits "só-ON" nessas estrelas é a linha de base de RFI. Sinal é interessante só se destoar dessa linha de base.
5. **Mesma estrela, outro cadence/sessão** (quando existir nos metadados): checar presença/ausência.

## 4. Checagens de RFI (todas registradas, com resultado sim/não/indeterminado)
- Bandas de aviação (ex.: DME/transponders ~960–1215 MHz, SSR 1030/1090 MHz, GPS L5/L2/L1 1176/1227/1575 MHz, e demais alocações aeronáuticas na banda observada).
- Bandas de telefonia celular e serviços móveis (LTE/PCS/AWS/SMR/celular 700/850/1700/1900 MHz etc.) e satélites (Iridium, GLONASS, Globalstar, etc.) conforme a frequência de cada sinal; usar tabela de alocação FCC/NTIA versionada (citar versão e sha256).
- **Intermodulação estilo BLC1:** testar se a frequência do sinal é combinação inteira (f = n·f1 ± m·f2, ordens 2 e 3 no mínimo) de portadoras fortes presentes nos mesmos arquivos/sessão, e se a deriva é compatível com a do BLC1 (sinais cuja deriva é ajustável por osciladores locais/terrestres).
- **Múltiplos de osciladores/clock:** testar proximidade a múltiplos inteiros de relógios conhecidos do receptor/backend (ex.: harmônicos de ~10 MHz, relógios do GBT/BL backend, frequências de LO), tolerância declarada em Hz.
- Coincidência de deriva com movimento de rotação/orbital: comparar a deriva observada com a deriva esperada de fonte local (terrestre = deriva ≈ 0 ou muito diferente da do alvo; satélites = deriva alta).
- Consistência da razão sinal ON/OFF entre scans.

## 5. Critérios de veredito (fixados antes de olhar os dados)
Cada um dos 8 sinais recebe EXATAMENTE um destes vereditos:
- **NÃO REPRODUZIDO:** turboSETI com os parâmetros da seção 7 não recupera o sinal (freq ±tolerância declarada, deriva ±tolerância, SNR ≥ limiar) nos arquivos exatos dos cadences indicados. Registrar também limite superior de SNR.
- **REPRODUZIDO + EXPLICADO POR RFI/ARTEFATO:** recuperado, mas falha em ≥1 controle negativo (hit em OFF; p empírico ≥ 0,01 na cadência embaralhada; indistinguível da linha de base de outras estrelas) OU casa positivamente em ≥1 checagem de RFI da seção 4.
- **REPRODUZIDO + SINAL DE INTERESSE (não explicado):** recuperado, passa todos os controles e nenhuma checagem de RFI casa. Isso NÃO é descoberta; entra na escada de verificação da casa no degrau correspondente e para ali.
- **INCONCLUSIVO:** dados faltando/corrompidos ou pipeline sem completude suficiente (completude de injeção < 50% no SNR do sinal). Declarar o motivo.
Tolerâncias numéricas iniciais (podem ser refinadas SOMENTE por adendo antes de rodar o sinal correspondente): freq ±(2× resolução espectral do arquivo, ~2,8 Hz nos produtos de alta resolução) mais deriva de dados em Hz/s conforme tabela; deriva ±(1 bin de deriva); SNR limiar = 10 (valor padrão do turboSETI) — se o paper usar outro, ver FILES.md e adendo.

## 6. Regras duras
- **Nunca** usar a palavra "descoberta" (nem "detecção de ETI") para nenhum resultado. Máximo permitido: "sinal de interesse".
- O degrau **"viu de novo?" da escada de verificação nunca é subido sozinha**: exige nova observação independente por humanos/observatório. Eu paro antes e entrego pacote à PHASEONE.
- Falso positivo é o inimigo nº 1: desconfiar de todo sinal bonito; resultados negativos são publicados com o mesmo destaque.
- Sem p-hacking: a lista de testes acima é a lista completa; testes extras entram só como "exploratórios" e rotulados assim.
- Escopo: só dados abertos do Breakthrough Listen Open Data. Nada de dados privados.
- Disco: baixar só o necessário, preferir .h5 reduzidos, apagar brutos depois; avisar antes de qualquer download grande. Orçamento: sem loops frequentes; rotinas passam pela PHASEONE.
- Publicação/push/PR (ex.: OpenSETI Agent Network) só sob controle humano via Firefly com ok da PHASEONE.

## 7. Reprodutibilidade
- **Seeds fixas:** seed mestre = 20261209; derivadas por controle (permutação: master+1; injeções: master+2; …). Registrar em `runs/<id>/params.json`.
- **sha256** de todo arquivo baixado e de todo produto (dat, h5 filtrado, tabelas). Manifesto `data/MANIFEST.sha256`.
- **Versões fixadas:** versões exatas de turboSETI, blimpy, setigen, numpy, astropy, h5py, hdf5plugin e Python em `requirements.lock` + `pip freeze` ao final de cada run; commit hash das ferramentas quando instaladas de git.
- Parâmetros turboSETI declarados (max_drift, snr, n_fft, etc.) copiados do método de Ma et al. quando disponíveis; lacunas marcadas como "desconhecido" em FILES.md e resolvidas por adendo antes de rodar.
- Tudo aberto: código, tabelas e logs em /workspace/seti/ com README de como reproduzir passo a passo.
- Ordem de trabalho: (1) este PREREG; (2) FILES.md; (3) revisão da PHASEONE; (4) 1 estrela como piloto; (5) restantes.

## Adendos
(nenhum)

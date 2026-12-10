### Adendo 9b — 2026-12-09 21:00 America/Vancouver — BLC1 (auditoria Voynich) (escrito ANTES de ler qualquer dado espectral de BLC1; nenhum espectro foi lido). sha antes: d8cecbbef9ef64a61c1a323846f7b68247942e6436d1e947197089e9c074a420
Conteúdo adotado da auditoria da Elyra Voynich (2026-12-09 ~20:58 PT), registrado como "Adendo 9b" conforme o portão do Adendo 9. O texto do Adendo 9 não é reescrito; onde este adendo muda uma regra, vale este adendo, e só para o ponto citado. Cópia avulsa: `prereg_addenda/ADENDO_9b_BLC1.md`.

**9b.1 Tolerância de deriva assimétrica.**
- *Casamento com a trilha publicada de BLC1* (Adendo 9, item 4, alínea b): **mantém** |d − DR_k| ≤ **max(3·err_proxy_k·DR_k, 0,01 Hz/s)**.
- *Checagens de veto de RFI* (Adendo 9, item 7: **7a** vizinhos com as regras 6a/6b, **7b** portadoras paralelas, **7c** pente de N MHz): a tolerância de deriva **primária** passa a ser **0,027 Hz/s**, o espalhamento das derivas publicadas de BLC1 (0,0112 a 0,038 Hz/s, Adendo 9 item 4). As tolerâncias de 0,01 Hz/s escritas em 7a/7b/7c (e a de 0,025 Hz/s em OFF de 7a/7c) passam a ser reportadas **só como sensibilidade**, lado a lado.
- *Motivo:* "em dúvida, rebaixar". Uma tolerância de veto mais larga detecta mais RFI e só pode rebaixar o veredito, nunca subi-lo. Responde à pergunta aberta (5) do Adendo 9 item 9.
- *Não alterado por este item:* as tolerâncias de frequência (±2 kHz, ±100 Hz) e as demais checagens (7c', 7d–7g).

**9b.2 OFF de 5 min vs ON de 30 min (CSE).** Se a completude do controle de sensibilidade equivalente (CSE, Adendo 9 itens 4 e 6.C3) para a injeção de S/N 10,2 no corte de SNR 5 dos OFF for **< 50%**, a ausência de BLC1 nos OFF é declarada **"não informativa"**, e o veredito máximo passa a ser **"reproduzido (parcial)"**. Para calibrar a taxa de falsos alarmes dos OFF, o CSE usa os **mesmos 400 offsets de fase** do teste de de-deriva do Adendo 9 item 6.C1-b (offsets = m·80,1 Hz inteiros, seed 20261209+31).

**9b.3 Rota de dados.** A leitura por **http simples a partir do Mac da Firefly** (`http://blpd2.ssl.berkeley.edu`) está **autorizada pela casa** (aprovação do modo autônomo pelo Papai em 2026-12-09; auditoria Voynich/Kryptos). Isto substitui a exigência de TLS do Adendo 9 item 1 **somente para esta rota**; nenhum outro contorno do proxy e nenhum `-k`. A leitura continua só por HTTP Range (206), com as regras de parada do item 8.
*Integridade* (fatias Range não podem ser conferidas contra o md5 do arquivo inteiro):
- (a) o `Content-Length` do HEAD tem de ser igual ao tamanho listado pelo Archive (`data/blc1/FILES_BLC1.tsv`);
- (b) o cabeçalho .fil (primeiros 4 KB) tem de ser lido sem erro e bater com os metadados do Archive (nchans, tsamp, fch1, foff, tstart);
- (c) cada fatia é baixada **duas vezes, de forma independente**, e os dois sha256 têm de coincidir;
- (d) se qualquer um destes falhar, **PARAR**.
O md5 do Archive só é conferido onde um arquivo inteiro é baixado (os dois arquivos de 1 integração, 134 MB cada, do teste de intermodulação, Adendo 9 item 7d).

**9b.4 Licença dos dados.**
- https://seti.berkeley.edu/blc1/ (acesso em 2026-12-09): "Our open data archive provides access to the datasets used in the three papers, Smith et al. (2021) - Nature Astronomy, Sheikh et al. (2021a), - Nature Astronomy, and Sheikh et al. (2021b) - RNAAS and those with technical skills can analyze them using tools such as blimpy, a tool for loading filterbank, hdf5, and raw format data files, and turboSETI, a tool for performing Doppler drift searches."
- https://breakthroughinitiatives.org/news/25 (acesso em 2026-12-09): "Breakthrough Listen strives to make as much data as possible available to the public, so that the astronomical community, deep learning experts, and anyone else so inclined can download and examine the results from its observations."
Nenhum texto de licença por escrito foi encontrado. Por isso só produtos derivados e os sha256 das leituras são publicados, nunca dados brutos.

**Portão de auditoria.** Continua valendo o portão do Adendo 9: nenhum byte espectral de BLC1 é lido até que as auditoras registrem "AUDITADO" em NOTES.md com o sha do adendo auditado. Este 9b registra o conteúdo da auditoria da Voynich; ele não substitui esse registro.

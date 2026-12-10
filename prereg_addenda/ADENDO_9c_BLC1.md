### Adendo 9c — 2026-12-09 21:04 America/Vancouver — BLC1 (auditoria Kryptos) (escrito ANTES de ler qualquer dado espectral de BLC1; nenhum espectro foi lido). sha antes: d854b4814527a809eb26b66a0050afe6e299a0e5b8d51f76c2558eed8d27f8b0
Conteúdo adotado da auditoria da Elyra Kryptos (2026-12-09 ~21:04 PT): baixar duas vezes uma fatia por http simples prova estabilidade, não autenticidade (um proxy que altere os bytes altera as duas leituras igualmente). Registrado como "Adendo 9c" datado, no mesmo formato do 9b. O texto dos Adendos 9 e 9b não é reescrito; onde este adendo acrescenta uma regra, ela vale além das anteriores. Cópia avulsa: `prereg_addenda/ADENDO_9c_BLC1.md`.

**9c.1 Lista de md5 do Archive por https.** A lista de md5 dos arquivos de BLC1 tem de ser obtida por **https com TLS válido (sem `-k`)** do Breakthrough Listen Open Data Archive / seti.berkeley.edu. Os md5 do dia 1 transcritos à mão (Adendo 9 item 1) são **substituídos** por essa lista. A resposta bruta e o seu sha256 são salvos em `data/blc1/` **antes de qualquer leitura de dados**.

**9c.2 Canário da rota (GET inteiro + remontagem por Range).** Os dois arquivos de 1 integração de 134 MB (Adendo 9 itens 7d e 8c) são obtidos pela mesma rota http do Mac da Firefly (Adendo 9b item 3), **antes de qualquer fatia**, e conferidos contra o md5 obtido por https (9c.1):
- **um** dos dois é baixado inteiro por **GET simples**;
- o **outro** é **remontado por inteiro a partir de requisições Range**, com o mesmo tamanho de requisição e o mesmo cliente que as fatias vão usar (aproximadamente o mesmo padrão de byte-ranges).
Assim o canário autentica também o caminho por Range.
- Se os dois md5 baterem com o md5 obtido por https, a rota é considerada como não alterando bytes, tanto por GET inteiro quanto por Range, e as fatias herdam essa confiança.
- Se qualquer um falhar, **PARAR**, e nada mais é lido.
- O canário é repetido se a rota mudar (outra rede) ou se passar mais de 48 h desde a última checagem.

**9c.3 Risco residual (declarado com honestidade).** Com o canário remontado por Range, o que resta é só um adulterador que atinja **offsets ou arquivos específicos** (por exemplo, que altere apenas as fatias de certos arquivos e não o arquivo canário). Mitigação: o item 9b.3 (b) (cabeçalho .fil contra os metadados do Archive) e a leitura dupla do item 9b.3 (c). Registrado como limitação no README.

**9c.4 Relação com o 9b.** O item 9b.3 (c) (cada fatia baixada duas vezes, sha256 iguais) **continua valendo**; o 9c acrescenta a ele e não o substitui.

**Portão de auditoria.** Continua valendo o portão do Adendo 9: nenhum byte espectral de BLC1 é lido até que as auditoras registrem "AUDITADO" em NOTES.md com o sha do adendo auditado.

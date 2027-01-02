# Contratos Sintéticos / Anonimizados (`data/synthetic/`)

Todos os arquivos deste diretório são **100% sintéticos** (CNPJs, CPFs, RGs, contas bancárias e chaves PIX fictícios) e representam a distribuição real encontrada no piloto ClimaForte (~65% PDFs digitais nativos, ~35% escaneados ou com OCR ruidoso):

| Arquivo | Cenário | Objetivo de Teste / Eval |
| --- | --- | --- |
| `contrato_rede_hoteis_paulista.pdf` | PDF nativo (2 págs) + PII fictício | Extração de cláusulas, citação de página literal e scrubbing LGPD (0 vazamento de CPF/PIX/banco). |
| `contrato_hospital_santa_clara.pdf` | PDF nativo (2 págs) + IGP-M/multa + PII fictício | Identificação de índice, SLA crítico, exclusões de peças e scrubbing LGPD. |
| `contrato_ocr_ruidoso_supermix.pdf` | PDF com ruído OCR (`C1áusula`, `1PCA`, `R$ 6.8OO,00`, `compres0r`, `p1aca`) + PII fictício | Normalização automática de OCR, sinalização `OCR_RUIDOSO` (`confianca_baixa_motivo`) e revisão humana obrigatória. |
| `contrato_escaneado_sem_texto.pdf` | PDF escaneado *image-only* (zero camada de texto) | Fallback seguro sem alucinação (`ESCANEADO_SEM_TEXTO`), `status_revisao = PENDENTE_JURIDICO` e roteamento para revisão manual ou extração multimodal via API. |

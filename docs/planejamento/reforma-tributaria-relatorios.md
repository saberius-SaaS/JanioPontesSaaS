# Reforma Tributária: Ingestão de Relatórios (Domínio, Jettax, A10)

## Goal
Substituir a digitação manual de dados da Reforma Tributária por um fluxo inteligente onde o sistema solicita relatórios específicos com base no regime tributário do cliente, envia para o Google Cloud Storage, extrai automaticamente os dados fiscais/financeiros e exibe uma tela de conferência prévia para validação do analista antes de emitir os pareceres técnicos.

## Tasks
- [x] Task 1: Criar catálogo de relatórios e regras de checklist por regime (`app/services/reforma_tributaria/report_checklist.py`) → Verify: Testes unitários validam os relatórios exigidos para Simples Nacional, Lucro Presumido e Lucro Real.
- [x] Task 2: Implementar serviço de ingestão e parsing multi-formato (`app/services/reforma_tributaria/report_ingestion_service.py`) → Verify: Parser processa relatórios amostrais (.pdf, .xlsx, .csv) extraindo faturamento, folha, compras/insumos e período com tratamento de inconsistência temporal.
- [x] Task 3: Integrar upload e persistência no Google Cloud Storage (`janio-pontes-saas-docs-us`) → Verify: Arquivos enviados são salvos no bucket sob `reforma_tributaria/{tenant_id}/{cliente_id}/` e registrados no dossiê.
- [x] Task 4: Criar endpoints da API de checklist, upload de arquivos e extração (`/reforma-tributaria/relatorios/*`) → Verify: Endpoint responde com checklist do cliente, recebe múltiplos arquivos (multipart/form-data) e devolve os dados extraídos para conferência.
- [x] Task 5: Desenvolver interface da Central de Relatórios e Modal de Conferência Prévia em `app/templates/reforma_tributaria/index.html` → Verify: O usuário visualiza o checklist por regime, anexa arquivos, clica em "Extrair Dados", confere/edita os números e confirma no dossiê.
- [x] Task 6: Atualizar geração de diagnósticos e snapshots com rastreabilidade dos relatórios fontes → Verify: Snapshots gravam a lista de relatórios fontes auditáveis com link do Storage.
- [x] Task 7: Escrever suíte de testes automatizados com mocks de storage e sem chamadas HTTP reais (`tests/test_reforma_tributaria_relatorios.py`) → Verify: `pytest tests/test_reforma_tributaria_relatorios.py --durations=10` passa 100% abaixo de 0.50s por teste.

## Done When
- [x] Usuário seleciona o cliente e visualiza imediatamente quais relatórios do Domínio, Jettax ou A10 são necessários para o seu regime.
- [x] Upload suporta PDF (com flexibilidade para XLSX/CSV) com upload seguro para o Cloud Storage.
- [x] Extração automatizada preenche os campos do dossiê com aviso visual de inconsistências ou relatórios pendentes.
- [x] Tela de Conferência Prévia permite ao analista validar os dados antes do cálculo final e da emissão do parecer.
- [x] Testes automatizados executam sem rede externa e em conformidade estrita com o limite de 500ms.

## Notes
- Storage Bucket: `janio-pontes-saas-docs-us` (GCP)
- Não usar `alert()` ou `confirm()` nativo; usar `showToast` e `await showConfirm`.
- Mockar chamadas de GCP Storage e rede nos testes unitários.

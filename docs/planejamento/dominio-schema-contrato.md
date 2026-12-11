# Contrato Técnico de Schema & Extração: Domínio Sistemas (`bethadba` / SQL Anywhere 17)

> **Status:** Validado em Produção Read-Only (`11/12/2026`) — Marco 0  
> **Documento Pai:** [`planejamento-integracao-dominio.md`](planejamento-integracao-dominio.md)  
> **SGBD:** `SAP SQL Anywhere 17.0.11.7312` (`ENG=dmcontabil`, `DBN=contabil`, `192.168.0.3:2638`)  
> **Usuário Read-Only:** `INTEGRA_SAAS` (credencial cifrada via Windows DPAPI + Credential Manager fora do Git/Drive)

---

## 1. Descoberta Crítica de Arquitetura: CDC Nativo via `audados`

A introspecção de `SYS.SYSCOLUMN` confirmou que as tabelas transacionais principais (`efentradas`, `efsaidas`, `efservicos`, `efmvepro`, `efmvspro`, `ctlancto`) **não possuem coluna nativa de `updated_at`**. Em contrapartida, o mecanismo nativo de auditoria do Domínio (`bethadba.audados`) **está ativo em tempo real** com índice PK em `sequencial` e monitora **todas as 10 tabelas-núcleo** mapeadas em `bethadba.autabelas` / `aufiltrotabelas`:

| `table_id` (`autabelas`) | Tabela (`bethadba`) | Módulo | Papel na Integração |
| :---: | :--- | :--- | :--- |
| `1000` | `geempre` | Geral | Empresas, CNPJ, status, flags de módulos |
| `2175` | `EFPARAMETRO_VIGENCIA` | Escrita Fiscal | Regimes tributários vigentes e parâmetros fiscais |
| `2047` | `efentradas` | Escrita Fiscal | Notas fiscais de entrada (cabeçalho) |
| `2049` | `efmvepro` | Escrita Fiscal | Itens/produtos das entradas (CFOP, CST, ICMS/PIS/COFINS) |
| `2056` | `efsaidas` | Escrita Fiscal | Notas fiscais de saída (inclui colunas IBS/CBS/IS) |
| `2058` | `efmvspro` | Escrita Fiscal | Itens/produtos das saídas |
| `2070` | `efservicos` | Escrita Fiscal | Notas de serviços e retenções |
| `3021` | `foempregados` | Folha | Vínculos de empregados, admissão, pró-labore, eSocial |
| `2010` | `ctcontas` | Contabilidade | Plano de contas (`codi_cta`, `clas_cta`, `tipo_cta`, DRE/DLPA) |
| `2003` | `ctlancto` | Contabilidade | Lançamentos contábeis (`cdeb_lan`, `ccre_lan`, `vlor_lan`) |

### Estratégia Oficial de Extração Incremental
1. **Sensor CDC em Tempo Real (`audados`):** Consultar `WHERE sequencial > :ultimo_seq` (PK indexada) para detectar quais `(codi_emp, table_id)` sofreram inclusão, edição ou exclusão, aplicando *Settle Window* (10–15 min) contra *dirty reads*.
2. **Reconciliação Periódica por Hash de Partição (`codi_emp` + `competência`):** Validação agregada (`COUNT(*)`, `SUM(valor)`, `MAX(pk)`) usando os índices compostos de data para garantir consistência de 100% mesmo após reimportações ou exclusões em massa.
3. **Paginação por Keyset:** Sempre filtrar pelas PKs ou índices compostos descobertos (nunca usar `OFFSET` em tabelas milionárias como `ctlancto` ou `efsaidas`).

---

## 2. Dicionário Verificado por Domínio Funcional

### 2.1 Cadastro & Regimes Tributários
* **`bethadba.geempre`** (`316` linhas | PK: `[codi_emp]` | Índice CNPJ: `idx_cnpj_emp[cgce_emp]`):
  * Identificação: `codi_emp`, `nome_emp`, `apel_emp`, `cgce_emp`, `iest_emp`, `imun_emp`, `tins_emp`, `i_cnae20`, `cnae_emp`, `ramo_emp`.
  * Status (`stat_emp`): `A` (Ativa: 261), `I` (Inativa: 52), `M` (Baixada/Mesclada ou Especial: 3 — validar amostras no Marco 1), além de `dina_emp`, `dcad_emp`, `dtinicio_emp`, `dttermino_emp`.
  * Módulos habilitados: `ucta_emp` (Contábil), `uefi_emp` (Fiscal), `uhon_emp` (Honorários), `upat_emp` (Patrimônio), `ufol_emp` (Folha).
* **`bethadba.GEEMPRE_ALTERACAO`** (`1.854` linhas): histórico de alterações cadastrais (`CODI_EMP`, `DATA_ALTERACAO`, `CAMPO`, `DE`, `PARA`).
* **`bethadba.EFPARAMETRO_VIGENCIA`** (`826` linhas | PK: `[CODI_EMP, VIGENCIA_PAR]`):
  * Decodificação confirmada cruzando com `CTSPED_ECF_OD.FORMA_TRIBUTACAO` e `FOVIGENCIA_REGIME`:

| `RFED_PAR` | `SIMPLESN_OPTANTE_PAR` | `SIMPLESN_MEI_PAR` | Regime Mapeado no SaaS | Empresas Ativas (11/12/2026) |
| :---: | :---: | :---: | :--- | :---: |
| `2` | `S` | `N` | **SIMPLES NACIONAL** | 103 |
| `2` | `S` | `S` | **MEI** | 2 |
| `5` | `N` | `N` | **LUCRO PRESUMIDO** *(confirmado SPED ECF = 5)* | 61 |
| `1` | `N` | `N` | **LUCRO REAL** *(confirmado SPED ECF = 1)* | 27 |
| `8` | `N` | `N` | **IMUNE / SEM FINS LUCRATIVOS / PRODUTOR RURAL** | 22 |
| `9` | `N` | `N` | **ISENTA / REGIME ESPECIAL (PARTIDO POLÍTICO)** | 1 |

*(Nota: 45 empresas ativas em `geempre` não possuem vigência fiscal em `EFPARAMETRO_VIGENCIA` e devem cruzar também `bethadba.FOVIGENCIA_REGIME` e presença de movimento).*

### 2.2 Escrita Fiscal, Apurações, Monofásicos & Declarações
* **Cabeçalhos de Notas:**
  * `efentradas` (`314.655` | PK: `[codi_emp, codi_ent]` | Índice data: `IDX_DATA_ENT[codi_emp, dent_ent]` | Chave NF-e: `IDX_CHAVE_NFE_ENT[chave_nfe_ent]`): `dent_ent`, `ddoc_ent`, `vcon_ent`, `situ_ent`, `codi_acu`, `codi_nat`.
  * `efsaidas` (`1.307.259` | PK: `[codi_emp, codi_sai]` | Índice data: `IDX_DATA_SAI[codi_emp, dsai_sai]` | Chave NF-e: `IDX_CHAVE_NFE_SAI[chave_nfe_sai]`): `dsai_sai`, `ddoc_sai`, `vcon_sai`, `cancelada_sai`, `situ_sai`, `VALOR_TOTAL_IBS`, `VALOR_TOTAL_CBS`, `VALOR_IS_SAI`, `VALOR_TOTAL_IBS_MONOFASICO`, `VALOR_TOTAL_CBS_MONOFASICO`.
  * `efservicos` (`497.028` | PK: `[codi_emp, codi_ser]`): `dser_ser`, `ddoc_ser`, `vcon_ser`, `cancelada_ser`, `fatocrf_ser`, `fatoirrf_ser`, `cfps_ser`, `chave_eletronica`.
* **Itens e Impostos (Base da Auditoria Analítica):**
  * `efmvspro` (`3.454.807` | PK: `[codi_emp, codi_sai, nume_msp]` | Índice data: `IDX_EFMVSPRO_DATA_MSP[codi_emp, data_msp]`): `codi_pdi`, `cfop_msp`, `cst_msp`, `bcal_msp`, `bicms_msp`, `valor_icms_msp`, `bicmsst_msp`, `valor_subtri_msp`, `cst_pis_msp`, `bc_pis_msp`, `valor_pis_msp`, `cst_cofins_msp`, `bc_cofins_msp`, `valor_cofins_msp`, `VALOR_CONTABIL_MSP`.
  * `efmvepro` (`810.082` | PK: `[codi_emp, codi_ent, nume_mep]` | Índice data: `IDX_EFMVEPRO_DATA_MEP[codi_emp, data_mep]`): estrutura espelho de entrada (`cfop_mep`, `cst_mep`, PIS/COFINS/ICMS/ST).
  * `efprodutos` (`266.198` | PK: `[codi_pdi, codi_emp]`): `cncm_pdi` (NCM), `cst_pdi`, `aicms_pdi`, `GERA_SCANC_MONOFASICO_ICMS_PDI`.
  * `efimpsai` (`1.371.405`), `efimpent` (`311.127`), `efimpser` (`509.232`): impostos por documento (`codi_imp`, `bcal_*`, `aliq_*`, `vlor_*`, retenções `apiscrfop_*`/`vpiscrfop_*`/`airpjcrfop_*`/`vlorinss_*`).
  * `EFMVSPRO_SIMPLES_NACIONAL_MONOFASICO` (`93.059` | PK: `[CODI_EMP, CODI_SAI, NUME_MSP, ...]`): marcação oficial do Domínio para itens monofásicos no Simples Nacional.
* **Apurações, Guias & Obrigações Acessórias (Tabelas + Views Nativas):**
  * `efapuracao` (`10.284` | PK: `[codi_emp, data_apu]`): `PERIODO_APURADO`, flags de apuração.
  * `efsdoimp_simples_nacional` (`10.267` | PK: `[codi_emp, codi_imp, data_sim, ...]`) e `EFIMPOSTO` (catálogo de códigos de imposto).
  * `EFD_REINF_ENVIO_ARQUIVOS` (`11.707` | PK: `[CODI_EMP, I_FILIAL, I_ENVIO]`): `COMPETENCIA`, `I_EVENTO`, `SITUACAO`, `NUMERO_RECIBO`, `DATA_ENVIO`, `VALIDACAO_ENVIO`.
  * `GEDCTF_WEB_PAGAMENTO` (`134`) e views **`EFVIMPOSTOS_A_PAGAR`**, **`EFVDARF_IRRF`** (saldos devedores, vencimentos, códigos de receita e status em aberto).

### 2.3 Folha de Pagamento, eSocial & Guias Previdenciárias
* **`foempregados`** (`9.530` | PK: `[codi_emp, i_empregados]`): vínculos, `admissao`, `evento_prolabore`, `STATUS_ESOCIAL` *(PII como `cpf`/`salario` NÃO será extraído nos Marcos 1–3; apenas contagens e indicadores agregados)*.
* **`fomovtoserv`** (`1.220.337` | Índice: `idx_eventos[codi_emp, data, tipo_proces, i_eventos]`): bases e eventos calculados (`valor_cal`, `prov_desc`) para agregação de folha e Fator R.
* **`forescisoes`** (`7.382`) e **`FOFERIAS_GOZO`** (`13.236`): gatilhos dinâmicos de obrigações trabalhistas no DP.
* **`FOESOCIAL_CONTROLE_PERIODOS`** (`8.493` | PK: `[CODI_EMP, COMPETENCIA, TIPO_PROCESSO]`): status de fechamento/envio do eSocial por competência.
* **`GEGUIA_CONTRIBUICAO_PREVIDENCIARIA`** (`4.348`) e view **`FOVGUIAINSS`** / **`FOVMOVTOBASES`**.

### 2.4 Contabilidade (Balancetes, DRE & Auditoria Cruzada)
* **`ctcontas`** (`51.939` | PK: `[codi_emp, codi_cta]` | Índice classificação: `idx_clas_cta[codi_emp, clas_cta]`): `nome_cta`, `clas_cta`, `tipo_cta` (Analítica/Sintética), `grdre_cta`, `dlpa_cta`, `EBITDA_CTA`, `SITUACAO_CTA`.
* **`ctlancto`** (`3.886.628` | PK: `[codi_emp, nume_lan]` | Índices: `IDX_CDEB_LAN`, `IDX_CCRE_LAN`, `IDX_CTLANCTO_RELBAL`): `data_lan`, `vlor_lan`, `cdeb_lan`, `ccre_lan`, `codi_lote`, `orig_lan`, `fili_lan`. *(Sempre agregado no SQL Anywhere por `codi_emp + mes + conta` com filtro de intervalo de data — nunca puxar linhas individuais sem escopo!)*

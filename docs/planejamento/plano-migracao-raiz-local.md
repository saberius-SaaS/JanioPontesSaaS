# Plano de Migração Segura: Raiz do Projeto (`G:\` → `C:\`) com Espelho no Google Drive (`robocopy`)

**Objetivo:** Mover a raiz ativa de desenvolvimento e deploy de `G:\Meu Drive\JanioPontesSaas` para o disco local `C:\Projetos\JanioPontesSaaS`, mantendo `G:\Meu Drive\JanioPontesSaas` como espelho de backup automático via `robocopy` (sem `venv`, `.git` e caches).

---

## 1. Diagnóstico Atual (Pré-Requisitos Verificados)

- **Workspace atual (`G:\Meu Drive\JanioPontesSaas`):**
  - Branch `main` limpa no commit `68c1976` (`17/12/2026`).
  - Contém arquivos ignorados pelo Git que **não** estão no GitHub e precisam ser preservados na migração:
    - `.env`
    - `credentials.json`
    - `firebase.json`
    - `gas/appsscript.json`
    - `package.json` e `package-lock.json`
    - `scripts/gcs_lifecycle.json`
- **Área local existente (`C:\Projetos\JanioPontesSaaS`):**
  - Encontra-se desatualizada (commit `09cff9d` de `09/07/2026`).
  - Possui `agent_dominio/` e `scripts/dominio_service_setup.ps1` como arquivos não rastreados (que já foram incorporados e commitados no repositório de `G:\`).
  - **Não** possui `.env`.

---

## 2. Fase 1 — Backup e Congelamento de Segurança (Antes de Mexer)

1. Confirmar que não há alterações pendentes em `G:\Meu Drive\JanioPontesSaas`:
   ```powershell
   cd "G:\Meu Drive\JanioPontesSaas"
   git status
   ```
   *(Se houver qualquer alteração pendente, commitar e fazer `git push origin main` antes de continuar.)*
2. Fazer uma cópia de segurança rápida dos arquivos sensíveis/ignorados de `G:\` (ex.: `.env` e `credentials.json`) para uma pasta temporária fora do projeto, apenas por precaução.

---

## 3. Fase 2 — Atualização Limpa de `C:\Projetos\JanioPontesSaaS`

1. Limpar o estado antigo e sincronizar o Git em `C:\Projetos\JanioPontesSaaS` com o `origin/main`:
   ```powershell
   cd "C:\Projetos\JanioPontesSaaS"
   git fetch origin
   git reset --hard origin/main
   git clean -fd
   ```
   > **Nota:** O `git clean -fd` removerá os antigos `agent_dominio/` e `scripts/dominio_service_setup.ps1` não rastreados para que o `reset --hard origin/main` traga as versões atuais sem conflito. (Não remove arquivos ignorados pelo `.gitignore`, como `venv/`.)

2. Copiar os arquivos não versionados (`.env`, credenciais e configs locais) de `G:\` para `C:\`:
   ```powershell
   $origem = "G:\Meu Drive\JanioPontesSaas"
   $destino = "C:\Projetos\JanioPontesSaaS"

   Copy-Item "$origem\.env" "$destino\.env" -Force
   Copy-Item "$origem\credentials.json" "$destino\credentials.json" -Force
   Copy-Item "$origem\firebase.json" "$destino\firebase.json" -Force
   Copy-Item "$origem\package.json" "$destino\package.json" -Force
   Copy-Item "$origem\package-lock.json" "$destino\package-lock.json" -Force
   Copy-Item "$origem\gas\appsscript.json" "$destino\gas\appsscript.json" -Force
   Copy-Item "$origem\scripts\gcs_lifecycle.json" "$destino\scripts\gcs_lifecycle.json" -Force
   ```

3. Atualizar (ou recriar) o ambiente virtual local `venv` em `C:\Projetos\JanioPontesSaaS`:
   ```powershell
   cd "C:\Projetos\JanioPontesSaaS"
   .\venv\Scripts\activate.ps1
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```
   *(Se o `venv` antigo apresentar qualquer erro, remova a pasta `venv` e recrie com `python -m venv venv`.)*

---

## 4. Fase 3 — Validação em Isolamento no Disco Local

Executar a validação completa diretamente em `C:\Projetos\JanioPontesSaaS` (sem ainda alterar nada no Drive):

```powershell
cd "C:\Projetos\JanioPontesSaaS"
.\venv\Scripts\activate.ps1
python .agents/scripts/audit_module_sizes.py --check
pytest tests/ -q --tb=short --durations=10
```

- **Critério de aprovação:** Auditoria arquitetural (`audit_module_sizes.py`) OK, 100% dos testes passando e tempos individuais bem abaixo de `0.50s`.

---

## 5. Fase 4 — Configuração do Espelho Automático (`C:\` → `G:\`) com `robocopy`

Criar o script `C:\Projetos\JanioPontesSaaS\scripts\sync_to_drive.ps1` com o comando abaixo:

```powershell
$ErrorActionPreference = "Stop"

$Origem  = "C:\Projetos\JanioPontesSaaS"
$Destino = "G:\Meu Drive\JanioPontesSaas"

if (-not (Test-Path $Origem)) {
    Write-Host "Origem local nao encontrada: $Origem" -ForegroundColor Red
    exit 1
}

if (-not (Test-Path $Destino)) {
    Write-Host "Google Drive indisponivel no momento ($Destino). Backup adiado." -ForegroundColor Yellow
    exit 0
}

Write-Host "Sincronizando C:\Projetos\JanioPontesSaaS -> Google Drive..." -ForegroundColor Cyan

# /MIR : espelha adicoes, alteracoes e exclusoes no destino
# /FFT : tolerancia de 2s para timestamps (essencial para Google Drive File Stream)
# /XD  : exclui venv, .git e caches pesados para nao travar o Drive
# /XF  : exclui bancos temporarios, bytecode e atalhos nativos do Drive
robocopy $Origem $Destino /MIR /FFT /R:2 /W:2 /NP `
    /XD "venv" ".git" ".pytest_cache" "__pycache__" ".ruff_cache" "node_modules" `
    /XF "test.db" "*.pyc" "Quotas dos modelos.gsheet"

# Robocopy retorna codigos 0..7 para sucesso (8+ indica erro)
if ($LASTEXITCODE -ge 8) {
    Write-Host "Falha no robocopy (ExitCode: $LASTEXITCODE)." -ForegroundColor Red
    exit $LASTEXITCODE
}

Write-Host "Espelho no Google Drive atualizado com sucesso!" -ForegroundColor Green
```

### Observações importantes sobre o `robocopy`:
- **Uso de `/MIR` vs `/E`:**
  - `/MIR` mantém o Google Drive 100% fiel à estrutura local (incluindo arquivos movidos ou removidos em refatorações).
  - Se preferir nunca apagar nada no Drive automaticamente, troque `/MIR` por `/E`.
- **Dry-run obrigatório na primeira execução:**
  - Antes de rodar de verdade pela primeira vez, teste com `/L` (lista o que seria copiado/apagado sem alterar nada):
    ```powershell
    robocopy "C:\Projetos\JanioPontesSaaS" "G:\Meu Drive\JanioPontesSaas" /MIR /FFT /L /XD "venv" ".git" ".pytest_cache" "__pycache__" ".ruff_cache" "node_modules" /XF "test.db" "*.pyc" "Quotas dos modelos.gsheet"
    ```
- **Gatilhos recomendados:**
  1. **No `deploy.ps1`:** Adicionar uma etapa final opcional `[6/6]` chamando `.\scripts\sync_to_drive.ps1` após o deploy no Cloud Run.
  2. **Agendador de Tarefas do Windows (opcional):** Rodar `sync_to_drive.ps1` diariamente (ex.: 18:30) para garantir backup mesmo em dias sem deploy.

---

## 6. Fase 5 — Virada de Chave e Atualização de Documentação

1. Fechar o projeto em `G:\Meu Drive\JanioPontesSaas` no editor/Antigravity e abrir **`C:\Projetos\JanioPontesSaaS`** como workspace oficial.
2. Atualizar as referências de caminho em:
   - `.agents/AGENTS.md` (seção de importação resiliente / ambiente local)
   - `.agents/memory/MEMORY.md` (item `[ambiente-local-drive]`)
3. Executar `.\deploy.ps1` a partir de `C:\Projetos\JanioPontesSaaS` para validar o ciclo completo (auditoria + `pytest` + `git push` + Cloud Run + espelho `robocopy`).

---

## Checklist Rápido para o Fim de Semana

- [ ] `git status` limpo em `G:\` e tudo no GitHub
- [ ] `git fetch` + `git reset --hard origin/main` + `git clean -fd` em `C:\`
- [ ] Arquivos ignorados (`.env`, `credentials.json`, etc.) copiados de `G:\` para `C:\`
- [ ] `venv` atualizado em `C:\` com `pip install -r requirements.txt`
- [ ] `audit_module_sizes.py --check` e `pytest tests/` passando em `C:\`
- [ ] Dry-run (`/L`) do `robocopy` conferido sem surpresas
- [ ] Script `scripts/sync_to_drive.ps1` criado e testado
- [ ] Workspace reaberto em `C:\Projetos\JanioPontesSaaS` e `.agents/` atualizado

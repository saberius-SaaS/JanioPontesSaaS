#!/usr/bin/env python3
"""
Auditoria de Tamanho e Modularizacao de Arquivos (Anti-Monolito)
==============================================================

Verifica se os arquivos Python do projeto respeitam os limites de arquitetura:
- Ideal: <= 300 linhas (Responsabilidade Unica / SRP)
- Atencao: 301 a 500 linhas (Alerta de modularizacao)
- Critico: > 500 linhas (Teto Rigido)

Regras de Bloqueio (exit code 1):
1. Nenhum NOVO arquivo pode ultrapassar 500 linhas.
2. Nenhum arquivo legado registrado na baseline pode crescer alem do tamanho catalogado.

Uso:
    python .agents/scripts/audit_module_sizes.py
    python .agents/scripts/audit_module_sizes.py --check
    python .agents/scripts/audit_module_sizes.py --update-baseline
"""

import sys
import json
import argparse
from pathlib import Path
from typing import Dict, List, Tuple

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
BASELINE_FILE = PROJECT_ROOT / ".agents" / "config" / "module_size_baseline.json"
MAX_LINES = 500
IDEAL_LINES = 300

class Colors:
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    CYAN = '\033[96m'
    BOLD = '\033[1m'
    ENDC = '\033[0m'

def load_baseline() -> Dict[str, int]:
    if not BASELINE_FILE.exists():
        return {}
    try:
        data = json.loads(BASELINE_FILE.read_text(encoding='utf-8'))
        return data.get("legacy_files", {})
    except Exception as e:
        print(f"{Colors.RED}Erro ao ler baseline: {e}{Colors.ENDC}")
        return {}

def save_baseline(legacy_files: Dict[str, int]):
    BASELINE_FILE.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "description": "Baseline de arquivos legados que excedem o teto de seguranca de 500 linhas. Nao e permitido que esses arquivos crescam. Conforme forem refatorados para <= 500 linhas, sao removidos desta lista.",
        "max_allowed_lines_per_new_file": MAX_LINES,
        "legacy_files": dict(sorted(legacy_files.items()))
    }
    BASELINE_FILE.write_text(json.dumps(payload, indent=2), encoding='utf-8')
    print(f"{Colors.GREEN}Baseline atualizada com sucesso em {BASELINE_FILE}{Colors.ENDC}")

def scan_files(target_dir: Path) -> List[Tuple[str, int]]:
    results = []
    for f in target_dir.rglob("*.py"):
        if any(part in f.parts for part in [".git", ".venv", "venv", "__pycache__", ".pytest_cache", "build", "dist"]):
            continue
        rel = f.relative_to(PROJECT_ROOT).as_posix()
        try:
            lines = len(f.read_text(encoding='utf-8', errors='ignore').splitlines())
            results.append((rel, lines))
        except Exception:
            continue
    results.sort(key=lambda x: x[1], reverse=True)
    return results

def main():
    parser = argparse.ArgumentParser(description="Audita tamanho dos arquivos Python do sistema")
    parser.add_argument("project_path", nargs="?", default=".", help="Caminho raiz do projeto")
    parser.add_argument("--check", action="store_true", help="Falha com codigo 1 se houver violacao")
    parser.add_argument("--update-baseline", action="store_true", help="Atualiza a baseline com o estado atual")
    parser.add_argument("--dir", default="app", help="Diretorio a ser auditado (padrao: app)")
    parser.add_argument("--json", action="store_true", help="Exporta resultado em formato JSON")
    args = parser.parse_args()

    root = Path(args.project_path).resolve() if args.project_path != "." else PROJECT_ROOT
    target_dir = root / args.dir
    if not target_dir.exists():
        target_dir = root  # se dir app nao existir dentro, tenta o proprio root

    if not target_dir.exists():
        print(f"{Colors.RED}Diretorio nao encontrado: {target_dir}{Colors.ENDC}")
        sys.exit(1)

    file_stats = scan_files(target_dir)
    total_files = len(file_stats)
    if total_files == 0:
        print(f"{Colors.YELLOW}Nenhum arquivo Python encontrado em {target_dir}{Colors.ENDC}")
        sys.exit(0)

    baseline = load_baseline()

    if args.update_baseline:
        new_legacy = {rel: lines for rel, lines in file_stats if lines > MAX_LINES}
        save_baseline(new_legacy)
        sys.exit(0)

    green = [f for f in file_stats if f[1] <= IDEAL_LINES]
    yellow = [f for f in file_stats if IDEAL_LINES < f[1] <= MAX_LINES]
    red = [f for f in file_stats if f[1] > MAX_LINES]

    violations = []
    refactored_success = []

    # Verificar novas violacoes ou inchaco de legados
    for rel, lines in red:
        if rel not in baseline:
            violations.append((rel, lines, f"NOVO arquivo acima de {MAX_LINES} linhas ({lines} lin). Proibido! Quebre em pacote modular."))
        elif lines > baseline[rel]:
            diff = lines - baseline[rel]
            violations.append((rel, lines, f"INCHACO DE LEGADO: era {baseline[rel]} lin, agora tem {lines} lin (+{diff} lin). Nao e permitido expandir arquivos ja acima do teto!"))

    # Verificar se algum arquivo da baseline foi refatorado e reduziu para <= 500 linhas
    for rel, base_lines in baseline.items():
        curr = next((f[1] for f in file_stats if f[0] == rel), None)
        if curr is not None and curr <= MAX_LINES:
            refactored_success.append((rel, base_lines, curr))

    if args.json:
        payload = {
            "total_files": total_files,
            "green_count": len(green),
            "yellow_count": len(yellow),
            "red_count": len(red),
            "violations": [{"file": v[0], "lines": v[1], "reason": v[2]} for v in violations],
            "refactored": [{"file": r[0], "previous": r[1], "current": r[2]} for r in refactored_success]
        }
        print(json.dumps(payload, indent=2))
        sys.exit(1 if (args.check and violations) else 0)

    print(f"\n{Colors.BOLD}{Colors.CYAN}{'='*65}{Colors.ENDC}")
    print(f"{Colors.BOLD}{Colors.CYAN} AUDITORIA DE ARQUITETURA E TAMANHO DE MODULOS (ANTI-MONOLITO) {Colors.ENDC}")
    print(f"{Colors.BOLD}{Colors.CYAN}{'='*65}{Colors.ENDC}\n")

    print(f"Diretorio auditado: {Colors.BOLD}{args.dir}/{Colors.ENDC}")
    print(f"Total de arquivos Python: {Colors.BOLD}{total_files}{Colors.ENDC}\n")

    pct_green = (len(green) / total_files) * 100
    pct_yellow = (len(yellow) / total_files) * 100
    pct_red = (len(red) / total_files) * 100

    print(f"{Colors.GREEN}[*] IDEAL (<= {IDEAL_LINES} lin):      {len(green):3d} arquivos ({pct_green:5.1f}%){Colors.ENDC}")
    print(f"{Colors.YELLOW}[!] ATENCAO (301-{MAX_LINES} lin):   {len(yellow):3d} arquivos ({pct_yellow:5.1f}%){Colors.ENDC}")
    print(f"{Colors.RED}[X] CRITICO (> {MAX_LINES} lin):     {len(red):3d} arquivos ({pct_red:5.1f}%){Colors.ENDC}\n")

    if refactored_success:
        print(f"{Colors.BOLD}{Colors.GREEN}--- VITORIAS DE REFATORACAO (Prontos para sair da baseline) ---{Colors.ENDC}")
        for rel, old_l, new_l in refactored_success:
            print(f"  {Colors.GREEN}+ {rel}: {old_l} lin -> {new_l} lin (Meta alcancada!){Colors.ENDC}")
        print()

    if red:
        print(f"{Colors.BOLD}{Colors.RED}--- ARQUIVOS NA ZONA CRITICA (> 500 linhas) ---{Colors.ENDC}")
        for rel, lines in red:
            status_tag = f"{Colors.YELLOW}(Baseline legado: {baseline.get(rel, '?')} lin){Colors.ENDC}" if rel in baseline else f"{Colors.RED}[VIOLACAO NOVA]{Colors.ENDC}"
            print(f"  {lines:4d} linhas: {rel} {status_tag}")
        print()

    if violations:
        print(f"{Colors.BOLD}{Colors.RED}================================================================={Colors.ENDC}")
        print(f"{Colors.BOLD}{Colors.RED} FALHA DE GOVERNANCA DETECTADA ({len(violations)} violacoes):{Colors.ENDC}")
        for v in violations:
            print(f"  {Colors.RED}- {v[0]}: {v[2]}{Colors.ENDC}")
        print(f"{Colors.BOLD}{Colors.RED}================================================================={Colors.ENDC}\n")
        sys.exit(1)
    else:
        print(f"{Colors.BOLD}{Colors.GREEN}[OK] Governanca em conformidade: nenhuma nova violacao ou inchaco detectado.{Colors.ENDC}\n")
        sys.exit(0)


if __name__ == "__main__":
    main()

"""
Teste de Governança Arquitetural Anti-Monólito.
Valida estritamente se:
1. Nenhum arquivo novo em app/ ultrapassa 500 linhas;
2. Nenhum arquivo legado catalogado na baseline sofreu inchaço.
Execução 100% síncrona, isolada de rede e tempo < 0.05s.
"""
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BASELINE_FILE = PROJECT_ROOT / ".agents" / "config" / "module_size_baseline.json"
MAX_ALLOWED_LINES = 500


def test_module_sizes_conformity():
    """Garante conformidade com o teto de 500 linhas e controle de inchaço na baseline."""
    assert BASELINE_FILE.exists(), f"Baseline não encontrada em {BASELINE_FILE}"
    baseline_data = json.loads(BASELINE_FILE.read_text(encoding="utf-8"))
    legacy_files = baseline_data.get("legacy_files", {})

    app_dir = PROJECT_ROOT / "app"
    violations = []

    for f in app_dir.rglob("*.py"):
        if any(part in f.parts for part in [".git", ".venv", "venv", "__pycache__", ".pytest_cache", "build", "dist"]):
            continue
        rel = f.relative_to(PROJECT_ROOT).as_posix()
        lines = len(f.read_text(encoding="utf-8", errors="ignore").splitlines())

        if lines > MAX_ALLOWED_LINES:
            if rel not in legacy_files:
                violations.append(
                    f"NOVO ARQUIVO ACIMA DO TETO: {rel} possui {lines} linhas (teto máximo permitido: {MAX_ALLOWED_LINES})"
                )
            elif lines > legacy_files[rel]:
                diff = lines - legacy_files[rel]
                violations.append(
                    f"INCHAÇO DE LEGADO: {rel} cresceu de {legacy_files[rel]} para {lines} linhas (+{diff} lin)"
                )

    assert not violations, "Violações arquiteturais detectadas:\n" + "\n".join(violations)

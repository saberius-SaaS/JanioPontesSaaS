"""
Ponto de entrada do Windows Service (JP Domínio Sync Agent) e modo CLI para homologação.
"""
import argparse
import ctypes
import os
import sys
import time

from agent_dominio.cloud_client import DominioCloudClient
from agent_dominio.local_spooler import LocalSpooler
from agent_dominio.safety_guard import SybaseSafetyGuard
from agent_dominio.sybase_reader import SybaseReader
from agent_dominio.sync_runner import DominioSyncRunner


def set_below_normal_priority() -> bool:
    """Define prioridade BELOW_NORMAL no Windows para não competir com o ERP."""
    if sys.platform != "win32":
        return False
    try:
        below_normal = 0x00004000
        handle = ctypes.windll.kernel32.GetCurrentProcess()
        return bool(ctypes.windll.kernel32.SetPriorityClass(handle, below_normal))
    except Exception:
        return False


def build_runner_from_env() -> DominioSyncRunner:
    base_url = os.getenv("JP_SAAS_BASE_URL", "https://app.janiopontes.com.br")
    agent_id = os.getenv("DOMINIO_AGENT_ID", "")
    hmac_secret = os.getenv("DOMINIO_AGENT_HMAC_SECRET", "")
    spool_path = os.getenv(
        "DOMINIO_SPOOL_DB",
        os.path.join(os.getenv("LOCALAPPDATA", "."), "JanioPontesSaaS", "dominio_spool.db"),
    )

    guard = SybaseSafetyGuard(
        max_latency_ms=int(os.getenv("DOMINIO_MAX_LATENCY_MS", "800")),
        cooldown_seconds=int(os.getenv("DOMINIO_COOLDOWN_SECONDS", "300")),
        throttle_seconds=float(os.getenv("DOMINIO_THROTTLE_SECONDS", "0.75")),
    )
    reader = SybaseReader(
        host=os.getenv("SYBASE_HOST", "192.168.0.3"),
        port=int(os.getenv("SYBASE_PORT", "2638")),
        server_name=os.getenv("SYBASE_SERVER", "dmcontabil"),
        db_name=os.getenv("SYBASE_DB", "contabil"),
        uid=os.getenv("SYBASE_UID", "INTEGRA_SAAS"),
        pwd=os.getenv("SYBASE_PWD", ""),
        safety_guard=guard,
    )
    spooler = LocalSpooler(spool_path)
    client = DominioCloudClient(base_url=base_url, agent_id=agent_id, hmac_secret=hmac_secret)
    return DominioSyncRunner(
        reader=reader,
        spooler=spooler,
        client=client,
        safety_guard=guard,
        bootstrap_cdc_on_zero=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="JP Domínio Sync Agent")
    parser.add_argument("--once", action="store_true", help="Executa apenas 1 ciclo e encerra.")
    parser.add_argument("--interval", type=int, default=60, help="Intervalo em segundos entre ciclos.")
    args = parser.parse_args()

    set_below_normal_priority()
    runner = build_runner_from_env()
    if args.once:
        print(runner.run_cycle())
        return

    while True:
        try:
            runner.run_cycle()
        except Exception as exc:
            print(f"[AGENT] Erro no ciclo: {exc}")
        time.sleep(args.interval)


if __name__ == "__main__":
    main()

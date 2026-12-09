"""Script local SOMENTE-LEITURA para inspecionar o banco MySQL legado e exportar dados de 2026.

Uso:
  1) Inspecionar tabelas e colunas (gera estrutura_mysql_legado.json):
     python scripts/inspecionar_mysql_legado.py --host localhost --user root --password SUA_SENHA --database NOME_DB --inspecionar

  2) Exportar usando um arquivo de mapeamento JSON (gera CSVs prontos para preview no SaaS):
     python scripts/inspecionar_mysql_legado.py --host localhost --user root --password SUA_SENHA --database NOME_DB --mapear mapa_legado.json --saida ./export_2026
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path


def _conectar_mysql(args):
    try:
        import pymysql  # type: ignore
    except ImportError:
        try:
            import mysql.connector as mc  # type: ignore
            return mc.connect(
                host=args.host,
                port=args.port,
                user=args.user,
                password=args.password,
                database=args.database,
                charset="utf8mb4",
            ), "mysql.connector"
        except ImportError:
            print(
                "Instale um driver MySQL local (ex.: pip install pymysql) na sua máquina antes de rodar este script.",
                file=sys.stderr,
            )
            sys.exit(1)

    conn = pymysql.connect(
        host=args.host,
        port=args.port,
        user=args.user,
        password=args.password,
        database=args.database,
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
    )
    return conn, "pymysql"


def inspecionar_estrutura(conn, driver: str, database: str, destino: str) -> None:
    cur = conn.cursor(dictionary=True) if driver == "mysql.connector" else conn.cursor()
    cur.execute(
        """
        SELECT TABLE_NAME, TABLE_ROWS
        FROM INFORMATION_SCHEMA.TABLES
        WHERE TABLE_SCHEMA = %s
        ORDER BY TABLE_NAME
        """,
        (database,),
    )
    tabelas = cur.fetchall()
    estrutura = {}
    for tb in tabelas:
        nome = tb["TABLE_NAME"]
        cur.execute(
            """
            SELECT COLUMN_NAME, DATA_TYPE, IS_NULLABLE
            FROM INFORMATION_SCHEMA.COLUMNS
            WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s
            ORDER BY ORDINAL_POSITION
            """,
            (database, nome),
        )
        cols = cur.fetchall()
        col_names = [c["COLUMN_NAME"] for c in cols]
        amostras_entidade = {}
        for c in cols:
            cn = c["COLUMN_NAME"].lower()
            if any(k in cn for k in ("empresa", "titular", "pessoa", "entidade", "cnpj", "pf_pj", "tipo_pessoa", "conta_banc", "banco")):
                try:
                    cur.execute(
                        f"SELECT DISTINCT `{c['COLUMN_NAME']}` AS val FROM `{nome}` "
                        f"WHERE `{c['COLUMN_NAME']}` IS NOT NULL LIMIT 20"
                    )
                    vals = [str(r["val"]) for r in cur.fetchall() if r.get("val") is not None]
                    if vals:
                        amostras_entidade[c["COLUMN_NAME"]] = vals
                except Exception:
                    pass

        # Se for uma tabela de cadastro de empresas/contas, captura as primeiras 30 linhas de referência
        nome_low = nome.lower()
        registros_ref = []
        if any(k in nome_low for k in ("empresa", "conta", "banco", "pessoa", "entidade", "plano")):
            try:
                cur.execute(f"SELECT * FROM `{nome}` LIMIT 30")
                registros_ref = [
                    {k: (str(v) if v is not None else None) for k, v in row.items()}
                    for row in cur.fetchall()
                ]
            except Exception:
                pass

        estrutura[nome] = {
            "linhas_estimadas": int(tb.get("TABLE_ROWS") or 0),
            "colunas": [
                {"nome": c["COLUMN_NAME"], "tipo": c["DATA_TYPE"], "nulo": c["IS_NULLABLE"]}
                for c in cols
            ],
            "discriminadores_encontrados": amostras_entidade,
            "amostra_referencia": registros_ref,
        }
    Path(destino).write_text(json.dumps(estrutura, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[OK] Estrutura de {len(estrutura)} tabelas salva em: {destino}")


def exportar_por_mapeamento(conn, driver: str, mapa_path: str, pasta_saida: str) -> None:
    mapa = json.loads(Path(mapa_path).read_text(encoding="utf-8"))
    out_dir = Path(pasta_saida)
    out_dir.mkdir(parents=True, exist_ok=True)
    cur = conn.cursor(dictionary=True) if driver == "mysql.connector" else conn.cursor()

    for nome_alvo, cfg in mapa.items():
        sql = cfg.get("sql")
        if not sql or not sql.strip().lower().startswith("select"):
            print(f"[IGNORADO] '{nome_alvo}': apenas consultas SELECT são permitidas.")
            continue
        cur.execute(sql)
        rows = cur.fetchall()
        arq = out_dir / f"{nome_alvo}.csv"
        if not rows:
            arq.write_text("", encoding="utf-8")
            print(f"[OK] {nome_alvo}: 0 registros")
            continue
        headers = list(rows[0].keys())
        with arq.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=headers, delimiter=";")
            writer.writeheader()
            writer.writerows(rows)
        print(f"[OK] {nome_alvo}: {len(rows)} registros exportados para {arq}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspetor somente-leitura do MySQL legado")
    parser.add_argument("--host", default=os.getenv("LEGADO_MYSQL_HOST", "localhost"))
    parser.add_argument("--port", type=int, default=int(os.getenv("LEGADO_MYSQL_PORT", "3306")))
    parser.add_argument("--user", required=True)
    parser.add_argument("--password", default="")
    parser.add_argument("--database", required=True)
    parser.add_argument("--inspecionar", action="store_true")
    parser.add_argument("--estrutura-out", default="estrutura_mysql_legado.json")
    parser.add_argument("--mapear", help="Caminho do JSON com consultas SELECT de exportação 2026")
    parser.add_argument("--saida", default="./export_legado_2026")
    args = parser.parse_args()

    conn, driver = _conectar_mysql(args)
    try:
        if args.inspecionar or not args.mapear:
            inspecionar_estrutura(conn, driver, args.database, args.estrutura_out)
        if args.mapear:
            exportar_por_mapeamento(conn, driver, args.mapear, args.saida)
    finally:
        conn.close()


if __name__ == "__main__":
    main()

"""Migração segura em lote de códigos de grupo no Plano de Contas (financeiro_plano_contas).

Uso:
    Dry-run (padrão, não altera nada):
        python scripts/migrar_plano_contas_grupo.py

    Aplicar alterações:
        python scripts/migrar_plano_contas_grupo.py --apply

    Opções:
        --origem 1         Prefixo de origem (padrão: "1")
        --destino 4        Prefixo de destino (padrão: "4")
        --tenant-id <uuid> Restringe a um tenant específico (opcional)
"""
import argparse
import os
import sys
from urllib.parse import quote_plus

from dotenv import load_dotenv
from sqlalchemy import create_engine, text


def build_engine():
    load_dotenv(override=True)
    pwd = quote_plus(os.getenv("DB_PASSWORD", ""))
    host = os.getenv("DB_HOST")
    port = os.getenv("DB_PORT")
    name = os.getenv("DB_NAME")
    user = os.getenv("DB_USER")
    if not all([user, host, port, name]):
        raise RuntimeError("Variáveis de ambiente de banco (DB_USER, DB_HOST, DB_PORT, DB_NAME) incompletas.")
    url = f"postgresql://{user}:{pwd}@{host}:{port}/{name}"
    return create_engine(url)


def main():
    parser = argparse.ArgumentParser(description="Migra prefixo de grupo em financeiro_plano_contas.")
    parser.add_argument("--origem", default="1", help="Prefixo de origem (ex: 1).")
    parser.add_argument("--destino", default="4", help="Prefixo de destino (ex: 4).")
    parser.add_argument("--tenant-id", default=None, help="Filtrar por tenant_id (UUID).")
    parser.add_argument("--apply", action="store_true", help="Aplica as alterações no banco.")
    args = parser.parse_args()

    origem = args.origem.strip()
    destino = args.destino.strip()
    if not origem or not destino or origem == destino:
        print("ERRO: --origem e --destino devem ser não vazios e diferentes.")
        sys.exit(1)

    engine = build_engine()
    with engine.begin() as conn:
        params = {"prefixo": f"{origem}%"}
        filtro_tenant = ""
        if args.tenant_id:
            filtro_tenant = "AND tenant_id = :tenant_id"
            params["tenant_id"] = args.tenant_id

        contas = conn.execute(
            text(
                f"""
                SELECT id, tenant_id, codigo, nome, tipo, aceita_lancamento, ativa
                FROM financeiro_plano_contas
                WHERE codigo LIKE :prefixo
                {filtro_tenant}
                ORDER BY tenant_id, codigo
                """
            ),
            params,
        ).fetchall()

        if not contas:
            print(f"Nenhuma conta encontrada com prefixo '{origem}'.")
            return

        plano_migracao = []
        conflitos = []
        for c in contas:
            novo_codigo = destino + c.codigo[len(origem):]
            existente = conn.execute(
                text(
                    """
                    SELECT id, codigo, nome
                    FROM financeiro_plano_contas
                    WHERE tenant_id = :tenant_id
                      AND codigo = :novo_codigo
                      AND id <> :id
                    """
                ),
                {"tenant_id": c.tenant_id, "novo_codigo": novo_codigo, "id": c.id},
            ).fetchone()

            if existente:
                conflitos.append((c, novo_codigo, existente))
            else:
                qtd_mov = conn.execute(
                    text("SELECT count(*) FROM financeiro_movimentacoes WHERE plano_conta_id = :id"),
                    {"id": c.id},
                ).scalar()
                qtd_rat = conn.execute(
                    text("SELECT count(*) FROM financeiro_movimentacoes_classificacoes WHERE plano_conta_id = :id"),
                    {"id": c.id},
                ).scalar()
                qtd_tit = conn.execute(
                    text("SELECT count(*) FROM financeiro_titulos WHERE plano_conta_id = :id"),
                    {"id": c.id},
                ).scalar()
                plano_migracao.append((c, novo_codigo, qtd_mov, qtd_rat, qtd_tit))

        print(f"=== MIGRAÇÃO PLANO DE CONTAS: '{origem}*' -> '{destino}*' ===")
        print(f"Contas encontradas: {len(contas)} | Conflitos: {len(conflitos)}")
        print("-" * 80)
        for c, novo_codigo, qtd_mov, qtd_rat, qtd_tit in plano_migracao:
            tipo_c = "ANL" if c.aceita_lancamento else "SIN"
            print(
                f"[{tipo_c}] {c.codigo} -> {novo_codigo} | {c.nome} "
                f"(mov={qtd_mov}, rat={qtd_rat}, tit={qtd_tit})"
            )

        if conflitos:
            print("\n=== CONFLITOS DETECTADOS (MIGRAÇÃO ABORTADA) ===")
            for c, novo_codigo, ex in conflitos:
                print(f"CONFLITO: {c.codigo} -> {novo_codigo} já existe (id={ex.id}, nome='{ex.nome}')")
            sys.exit(1)

        if not args.apply:
            print("\n[DRY-RUN] Nenhuma alteração foi feita. Execute com --apply para efetivar.")
            return

        for c, novo_codigo, _, _, _ in plano_migracao:
            conn.execute(
                text(
                    """
                    UPDATE financeiro_plano_contas
                    SET codigo = :novo_codigo, atualizado_em = NOW()
                    WHERE id = :id AND tenant_id = :tenant_id
                    """
                ),
                {"novo_codigo": novo_codigo, "id": c.id, "tenant_id": c.tenant_id},
            )

        print(f"\n[SUCESSO] {len(plano_migracao)} conta(s) atualizada(s) em transação única.")


if __name__ == "__main__":
    main()

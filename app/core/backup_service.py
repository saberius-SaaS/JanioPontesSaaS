"""
Backup do banco PostgreSQL para o Google Drive.
Exporta todas as tabelas como CSV, compacta em ZIP e faz upload
na pasta BACKUPS_SISTEMA do Drive corporativo.
"""
from app.core.timezone import agora_br
import io
import csv
import zipfile
import logging

from sqlalchemy import text, inspect
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

BACKUP_FOLDER_ID = "1gFvKQhakxFtEWQTv5vzeI92wegeGfmdj"

TABELAS_SISTEMA = [
    "tenants", "usuarios", "usuarios_equipes",
    "clientes", "regras_obrigacoes", "tarefas",
    "historico_tarefas", "protocolos", "equipes",
]


def gerar_backup_zip(db: Session) -> tuple[bytes, str]:
    """
    Exporta as tabelas do banco como CSVs e retorna
    um ZIP em memória com todos os arquivos.
    """
    try:
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    except Exception:
        pass

    agora = agora_br()
    nome_arquivo = f"backup_jpsaas_{agora.strftime('%Y%m%d_%H%M%S')}.zip"

    zip_buffer = io.BytesIO()

    with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zf:
        inspector = inspect(db.bind)
        tabelas_existentes = inspector.get_table_names()

        for tabela in TABELAS_SISTEMA:
            if tabela not in tabelas_existentes:
                logger.warning(f"[BACKUP] Tabela '{tabela}' nao existe, pulando.")
                continue

            try:
                result = db.execute(text(f"SELECT * FROM {tabela}"))
                colunas = list(result.keys())
                linhas = result.fetchall()

                csv_buffer = io.StringIO()
                writer = csv.writer(csv_buffer)
                writer.writerow(colunas)
                for linha in linhas:
                    writer.writerow(list(linha))

                zf.writestr(f"{tabela}.csv", csv_buffer.getvalue())
                logger.info(f"[BACKUP] {tabela}: {len(linhas)} registros exportados.")
            except Exception as e:
                logger.error(f"[BACKUP] Erro ao exportar '{tabela}': {e}")
                zf.writestr(f"{tabela}_ERRO.txt", str(e))

        # Metadados do backup
        meta = f"Data: {agora.isoformat()}\nTabelas: {', '.join(TABELAS_SISTEMA)}\n"
        zf.writestr("_meta.txt", meta)

    zip_buffer.seek(0)
    return zip_buffer.getvalue(), nome_arquivo


def upload_backup_gcs(zip_bytes: bytes, nome_arquivo: str) -> str:
    """
    Faz upload do ZIP de backup para o bucket jp-saas-backups-producao no GCS.
    """
    from app.core.storage_service import storage_service
    
    try:
        client = storage_service._get_client()
        bucket = client.bucket("jp-saas-backups-producao")
        
        # Salva o backup na pasta core-saas
        file_path = f"core-saas/{nome_arquivo}"
        blob = bucket.blob(file_path)
        
        blob.upload_from_string(zip_bytes, content_type="application/zip")
        
        # Link interno/referência do GCS (não assinado, pois não necessita de acesso público)
        gcs_link = f"gs://jp-saas-backups-producao/{file_path}"
        logger.info(f"[BACKUP] Upload GCS concluído: {nome_arquivo} -> {gcs_link}")
        return gcs_link
    except Exception as e:
        logger.error(f"[BACKUP] Falha no upload para o GCS: {e}")
        raise e


def limpar_backups_antigos(dias_retencao: int = 30):
    """
    Delegação de limpeza para políticas de ciclo de vida do GCS.
    Mantido apenas como stub para retrocompatibilidade de rotas.
    """
    logger.info("[BACKUP] Limpeza de backups antigos delegada às regras de ciclo de vida do GCS.")
    return 0

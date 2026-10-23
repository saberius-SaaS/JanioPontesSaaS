import httpx
from sqlalchemy import text
from app.database import SessionLocal
from app.models.cliente import Cliente
from app.models.reforma_tributaria import ClienteDossieReforma
from app.services.reforma_tributaria.report_ingestion_service import ReportIngestionService

db = SessionLocal()
try:
    db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    c = db.query(Cliente).filter(Cliente.cliente.ilike("%Marcos%")).first()
    d = db.query(ClienteDossieReforma).filter(ClienteDossieReforma.cliente_id == c.id).first()
    for rel in d.relatorios_anexados:
        if "Balancete" in rel.get("nome_arquivo", ""):
            url = rel.get("storage_path")
            print("BAIXANDO BALANCETE DA URL:", url[:80])
            with httpx.Client(timeout=15.0) as client:
                resp = client.get(url)
                if resp.status_code == 200:
                    texto = ReportIngestionService.extrair_texto_arquivo(resp.content, rel.get("nome_arquivo"))
                    linhas = [line for line in texto.split("\n") if any(term in line.upper() for term in ["RECEITA", "FATURAMENTO", "CUSTO", "DESPESA", "TOTAL"])]
                    print(f"TOTAL LINHAS COM PALAVRAS CHAVE: {len(linhas)}")
                    for l in linhas[:30]:
                        print("  L:", l[:120])
                else:
                    print("ERRO DOWNLOAD:", resp.status_code)
finally:
    db.close()

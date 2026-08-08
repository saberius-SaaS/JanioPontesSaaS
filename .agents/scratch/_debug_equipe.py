from app.database import SessionLocal
from app.models import Protocolo, Usuario, UsuarioEquipe, Equipe
from sqlalchemy import text, extract

db = SessionLocal()
db.execute(text("SET LOCAL app.bypass_rls = 'on';"))

protocolos = db.query(Protocolo.responsavel).filter(
    extract('month', Protocolo.data) == 7,
    extract('year', Protocolo.data) == 2026
).distinct().limit(20).all()
print("=== Protocolo.responsavel (Jul/2026) ===")
for p in protocolos:
    print(f"  '{p[0]}'")

equipes = db.query(Usuario.email, Equipe.nome).join(
    UsuarioEquipe, Usuario.id == UsuarioEquipe.usuario_id
).join(
    Equipe, UsuarioEquipe.equipe_id == Equipe.id
).all()
print("\n=== Mapa email -> equipe ===")
for email, nome in equipes:
    print(f"  '{email}' -> '{nome}'")

db.close()

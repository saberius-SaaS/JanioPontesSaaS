from sqlalchemy import text, extract
from app.database import SessionLocal
from app.models import Protocolo, Usuario, Equipe, UsuarioEquipe

db = SessionLocal()
db.execute(text("SET LOCAL app.bypass_rls = 'on'"))

q_equipes = db.query(Usuario.nome, Equipe.nome).join(
    UsuarioEquipe, Usuario.id == UsuarioEquipe.usuario_id
).join(
    Equipe, UsuarioEquipe.equipe_id == Equipe.id
).all()

mapa_equipes = {}
for nome_usuario, nome_equipe in q_equipes:
    if nome_usuario:
        mapa_equipes[nome_usuario.strip()] = nome_equipe
        mapa_equipes[nome_usuario.split()[0].strip()] = nome_equipe

protocolos = db.query(Protocolo.responsavel).filter(
    extract('month', Protocolo.data) == 6,
    extract('year', Protocolo.data) == 2026
).all()

print(f"Total protocolos: {len(protocolos)}")
sem_equipe_count = 0
for p in protocolos:
    if p.responsavel:
        resp_nome = p.responsavel.split(',')[0].strip()
        equipe = mapa_equipes.get(resp_nome, mapa_equipes.get(resp_nome.split()[0], "Sem Equipe"))
        if equipe == "Sem Equipe":
            print(f"FALHA MAO: '{resp_nome}' / '{resp_nome.split()[0]}'")
            sem_equipe_count += 1
    else:
        sem_equipe_count += 1

print(f"Total Sem Equipe: {sem_equipe_count}")
db.close()

import os
import sys
import re

# Garantir que a raiz do projeto está no PYTHONPATH
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.database import SessionLocal
from app import models

def sanitizar_responsavel(texto: str | None) -> str | None:
    if not texto: return None
    t = texto.strip().strip('-').strip()
    return t if t else None

def validar_e_sanitizar_emails(emails_str: str | None) -> str | None:
    if not emails_str: return None
    partes = re.split(r'[;,\n\r]+', emails_str)
    limpos = []
    for parte in partes:
        p = parte.strip().strip('-').strip()
        if not p: continue
        if re.match(r'^[\w\.-]+@[\w\.-]+\.\w+$', p):
            limpos.append(p.lower())
        else:
            print(f"  [AVISO] E-mail inválido removido: '{p}'")
    return ", ".join(limpos) if limpos else None

def run_cleanup():
    db = SessionLocal()
    try:
        from sqlalchemy import text
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
        clientes = db.query(models.Cliente).all()
        modificados = 0
        for c in clientes:
            original = {
                "resp": c.responsavel,
                "em": c.email,
                "ef": c.email_fiscal,
                "ec": c.email_contabil,
                "ep": c.email_pessoal,
                "es": c.email_societario
            }
            
            c.responsavel = sanitizar_responsavel(c.responsavel)
            c.email = validar_e_sanitizar_emails(c.email)
            c.email_fiscal = validar_e_sanitizar_emails(c.email_fiscal)
            c.email_contabil = validar_e_sanitizar_emails(c.email_contabil)
            c.email_pessoal = validar_e_sanitizar_emails(c.email_pessoal)
            c.email_societario = validar_e_sanitizar_emails(c.email_societario)
            
            if (c.responsavel != original["resp"] or 
                c.email != original["em"] or 
                c.email_fiscal != original["ef"] or 
                c.email_contabil != original["ec"] or 
                c.email_pessoal != original["ep"] or 
                c.email_societario != original["es"]):
                
                modificados += 1
                print(f"Cliente corrigido: '{c.cliente}'")
                
        db.commit()
        print(f"\nConcluído! {modificados} clientes foram sanitizados e atualizados no banco de dados.")
    except Exception as e:
        print(f"Erro: {e}")
        db.rollback()
    finally:
        db.close()

if __name__ == "__main__":
    print("Iniciando varredura e sanitização de dados...")
    run_cleanup()

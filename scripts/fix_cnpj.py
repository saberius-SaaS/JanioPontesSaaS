import os
import sys
import re

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.database import SessionLocal
from app.models import Cliente


def sanitizar(cnpj: str) -> str:
    return re.sub(r'\D', '', cnpj.strip())


def main():
    db = SessionLocal()
    db.info['bypass_rls'] = True

    clientes = db.query(Cliente).filter(Cliente.cnpj.isnot(None), Cliente.cnpj != '').all()

    total = 0
    alterados = 0

    for c in clientes:
        total += 1
        limpo = sanitizar(c.cnpj)
        if limpo != c.cnpj:
            print(f"  {c.cliente}: '{c.cnpj}' -> '{limpo}'")
            c.cnpj = limpo
            alterados += 1

    db.commit()
    db.close()

    print(f"\nTotal de clientes com CNPJ: {total}")
    print(f"CNPJs normalizados: {alterados}")


if __name__ == '__main__':
    main()

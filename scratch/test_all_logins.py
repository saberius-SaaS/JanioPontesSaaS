import os
import psycopg2
import json
import re
from datetime import timedelta
from dotenv import load_dotenv
load_dotenv()

from app.core.timezone import agora_br
from jose import jwt
from app.core.config import settings

conn = psycopg2.connect(
    dbname=os.getenv('DB_NAME'), user=os.getenv('DB_USER'),
    password=os.getenv('DB_PASSWORD'), host=os.getenv('DB_HOST'),
    port=os.getenv('DB_PORT', '5432')
)
cur = conn.cursor()

try:
    cur.execute("SET LOCAL app.bypass_rls = 'on'")
    cur.execute("SELECT id, cliente, cnpj, chaves_acesso, tenant_id FROM clientes WHERE status = 'ATIVO'")
    clientes = cur.fetchall()
    
    print(f"Total de clientes ativos: {len(clientes)}")
    
    for c_id, c_nome, c_cnpj, c_chaves, c_tenant in clientes:
        if not c_cnpj:
            continue
        limpo = re.sub(r'[^0-9]', '', c_cnpj)
        if not limpo:
            continue
        padded_input = limpo.zfill(11) if len(limpo) == 11 else limpo.zfill(14)
        
        # Testar parsing do chaves_acesso
        try:
            chaves_map = json.loads(c_chaves) if c_chaves else {}
        except Exception as e:
            print(f"Erro ao parsear chaves_acesso para {c_nome}: {e}")
            continue
            
        for email, info in chaves_map.items():
            # Simular token_data generation
            try:
                expires = timedelta(days=30)
                expire = agora_br() + expires
                token_data = {
                    "exp": expire,
                    "cliente": c_nome,
                    "cliente_id": str(c_id),
                    "tenant_id": str(c_tenant),
                    "email_usuario": email
                }
                token = jwt.encode(token_data, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
            except Exception as e:
                print(f"Erro ao gerar JWT para {c_nome} ({email}): {e}")
                
except Exception as e:
    print(f"Erro geral: {e}")
finally:
    conn.close()

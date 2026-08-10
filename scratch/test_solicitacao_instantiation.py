import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.database import SessionLocal
from app.models.tarefa import Solicitacao
from app.core.timezone import agora_br

db = SessionLocal()
try:
    s = Solicitacao(
        tenant_id="fb5a8b2d-be4a-43b9-b72e-2b1d080e3c2e",
        id_legado="TEST-123",
        data=agora_br(),
        cliente="Teste",
        cliente_id="fb5a8b2d-be4a-43b9-b72e-2b1d080e3c2e",
        email="test@example.com",
        pedido="Test",
        id_tarefa="AVULSA",
        status="PENDENTE"
    )
    print("Success!")
except Exception as e:
    print("Failed with:", type(e), str(e))
finally:
    db.close()

import logging
import re
from fastapi.templating import Jinja2Templates
from app.core.timezone import formatar_brasilia

logger = logging.getLogger(__name__)

templates = Jinja2Templates(directory="app/templates")
templates.env.filters["brasilia"] = formatar_brasilia
templates.env.globals["max"] = max
templates.env.globals["min"] = min

meses_pt = {
    1: "Janeiro", 2: "Fevereiro", 3: "Março", 4: "Abril",
    5: "Maio", 6: "Junho", 7: "Julho", 8: "Agosto",
    9: "Setembro", 10: "Outubro", 11: "Novembro", 12: "Dezembro"
}

def validar_documento(doc: str) -> str:
    """Valida CPF (11 digitos) ou CNPJ (14 digitos) e retorna apenas os digitos."""
    limpo = re.sub(r'[^0-9]', '', doc)
    if len(limpo) == 11:
        if limpo == limpo[0] * 11:
            raise ValueError("CPF invalido")
        soma = sum(int(limpo[i]) * (10 - i) for i in range(9))
        d1 = (soma * 10) % 11
        if d1 >= 10:
            d1 = 0
        if int(limpo[9]) != d1:
            raise ValueError("CPF invalido")
        soma = sum(int(limpo[i]) * (11 - i) for i in range(10))
        d2 = (soma * 10) % 11
        if d2 >= 10:
            d2 = 0
        if int(limpo[10]) != d2:
            raise ValueError("CPF invalido")
        return limpo
    elif len(limpo) == 14:
        if limpo == limpo[0] * 14:
            raise ValueError("CNPJ invalido")
        pesos1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
        soma = sum(int(limpo[i]) * pesos1[i] for i in range(12))
        d1 = 11 - (soma % 11)
        if d1 >= 10:
            d1 = 0
        if int(limpo[12]) != d1:
            raise ValueError("CNPJ invalido")
        pesos2 = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
        soma = sum(int(limpo[i]) * pesos2[i] for i in range(13))
        d2 = 11 - (soma % 11)
        if d2 >= 10:
            d2 = 0
        if int(limpo[13]) != d2:
            raise ValueError("CNPJ invalido")
        return limpo
    else:
        raise ValueError("Documento invalido")


def is_cliente_mei(db, cliente_id) -> bool:
    """Verifica se o cliente é MEI pelo campo regime ou perfis_ativos."""
    from app import models
    try:
        cli = db.query(models.Cliente).filter(models.Cliente.id == cliente_id).first()
        if not cli:
            return False
        regime = (cli.regime or "").upper()
        perfis = (cli.perfis_ativos or "").upper()
        return "MEI" in regime or "MEI" in perfis
    except Exception:
        return False

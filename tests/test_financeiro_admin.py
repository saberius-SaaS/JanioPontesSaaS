"""Testes unitários isolados para o Painel Financeiro Admin (100% mockados, síncronos)."""
import asyncio
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

from app.routers.financeiro_admin import painel_financeiro, sincronizar_clientes_omie


def test_painel_financeiro_passa_user_para_template():
    admin_mock = MagicMock()
    admin_mock.tenant_id = uuid.uuid4()
    admin_mock.email = "admin@janiopontes.com.br"
    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.scalar.return_value = 0
    db_mock.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = []
    db_mock.query.return_value.order_by.return_value.limit.return_value.all.return_value = []
    request_mock = MagicMock()

    with patch("app.routers.financeiro_admin.templates.TemplateResponse") as mock_resp:
        asyncio.run(painel_financeiro(request=request_mock, db=db_mock, current_user=admin_mock))

    context = mock_resp.call_args.kwargs["context"]
    assert context["user"] is admin_mock


def test_sincronizar_clientes_omie_chama_service_com_admin():
    admin_mock = MagicMock()
    admin_mock.tenant_id = uuid.uuid4()
    admin_mock.email = "admin@janiopontes.com.br"
    db_mock = MagicMock()

    with patch("app.routers.financeiro_admin.OmieSyncService") as mock_service_cls:
        mock_instance = mock_service_cls.return_value
        mock_instance.vincular_clientes_por_documento = AsyncMock(
            return_value={"vinculados": 3, "ignorados": 1}
        )
        resultado = asyncio.run(sincronizar_clientes_omie(db=db_mock, current_user=admin_mock))

    assert resultado == {"status": "ok", "vinculados": 3, "ignorados": 1}
    mock_instance.vincular_clientes_por_documento.assert_awaited_once_with(
        db=db_mock,
        tenant_id=admin_mock.tenant_id,
        executado_por="admin@janiopontes.com.br",
    )

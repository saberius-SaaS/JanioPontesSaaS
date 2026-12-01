import asyncio
from unittest.mock import AsyncMock, patch

from app.models.usuario import Usuario


def test_listar_respostas_rapidas_empty(client):
    response = client.get("/api/central/respostas-rapidas")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert "respostas" in data


def test_criar_e_deletar_resposta_rapida(client):
    payload = {
        "atalho": "bomdia",
        "titulo": "Saudação Inicial",
        "conteudo": "Olá! Bom dia, como posso te ajudar hoje?",
    }
    resp_create = client.post("/api/central/respostas-rapidas", json=payload)
    assert resp_create.status_code == 200
    data_create = resp_create.json()
    assert data_create["status"] == "success"
    item = data_create["resposta"]
    assert item["atalho"] == "/bomdia"
    assert item["titulo"] == "Saudação Inicial"

    qr_id = item["id"]

    payload_update = {
        "atalho": "/bomdia_alterado",
        "titulo": "Saudação Alterada",
        "conteudo": "Conteúdo modificado",
    }
    resp_update = client.put(f"/api/central/respostas-rapidas/{qr_id}", json=payload_update)
    assert resp_update.status_code == 200
    assert resp_update.json()["status"] == "success"

    resp_delete = client.delete(f"/api/central/respostas-rapidas/{qr_id}")
    assert resp_delete.status_code == 200
    assert resp_delete.json()["status"] == "success"


def test_executar_disparo_multiplo_sucesso(db):
    """Valida o serviço Disparo Múltiplo de templates Meta via broadcast_service sem requisições HTTP reais."""
    from app.schemas.central_atendimento import DestinatarioDisparoMultiplo, DisparoMultiploRequest
    from app.services.central_atendimento.broadcast_service import broadcast_service

    mock_user = Usuario(id="admin-broadcast", nome="Gestor", email="gestor@empresa.com", nivel="ADMIN", ativo=True)

    payload = DisparoMultiploRequest(
        area="DIRETORIA",
        template_name="primeiro_contato",
        template_params=["{nome}"],
        destinatarios=[
            DestinatarioDisparoMultiplo(contato_id="c1", nome="Empresa Alpha", telefone="+5534999990001"),
            DestinatarioDisparoMultiplo(contato_id="c2", nome="Empresa Beta", telefone="+5534999990002"),
            DestinatarioDisparoMultiplo(contato_id="c3", nome="Sem Telefone", telefone=""),
        ],
    )

    with patch("app.services.central_atendimento.broadcast_service.outbound_service.iniciar_conversa_outbound", new_callable=AsyncMock) as mock_outbound, \
         patch("asyncio.sleep", new_callable=AsyncMock):

        mock_outbound.side_effect = [
            {"status": "success", "conversation_id": 1001, "message": "Enviado com sucesso"},
            {"status": "success", "conversation_id": 1002, "message": "Enviado com sucesso"},
        ]

        res = asyncio.run(broadcast_service.executar_disparo_multiplo(
            data=payload,
            user=mock_user,
            db=db,
        ))

        assert res["status"] == "success"
        assert res["total"] == 3
        assert res["sucesso"] == 2
        assert res["falha"] == 1
        assert len(res["detalhes"]) == 3
        assert mock_outbound.call_count == 2


def test_rota_api_disparo_multiplo(client):
    """Valida a rota HTTP POST /api/central/disparo-multiplo com mock de broadcast_service."""
    with patch("app.routers.central_atendimento.contacts.broadcast_service.executar_disparo_multiplo", new_callable=AsyncMock) as mock_broadcast:
        mock_broadcast.return_value = {
            "status": "success",
            "total": 1,
            "sucesso": 1,
            "falha": 0,
            "detalhes": [{"contato_id": "1", "nome": "Cliente", "telefone": "123", "status": "enviado"}],
        }

        response = client.post(
            "/api/central/disparo-multiplo",
            json={
                "area": "COMERCIAL",
                "template_name": "primeiro_contato",
                "template_params": ["{nome}"],
                "destinatarios": [
                    {"contato_id": "1", "nome": "Cliente", "telefone": "123"}
                ],
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "success"
        assert data["total"] == 1
        assert data["sucesso"] == 1

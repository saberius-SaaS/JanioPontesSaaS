import os

# 1. Update app/routers/cliente.py
router_path = r'g:\Meu Drive\JanioPontesSaas\app\routers\cliente.py'
with open(router_path, 'r', encoding='utf-8') as f:
    content = f.read()

start_str = '@router.get("/api/clientes/{cliente_id}/panorama")'

if start_str in content:
    idx = content.find(start_str)
    new_func = '''@router.get("/api/clientes/{cliente_id}/panorama")
async def get_cliente_panorama(
    cliente_id: UUID,
    dias: int = Query(30, ge=0),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin)
):
    cliente = db.query(models.Cliente).filter(models.Cliente.id == cliente_id).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente nao encontrado")

    nome = cliente.cliente
    from app.core.timezone import agora_br
    hoje = agora_br()
    data_limite = None
    if dias > 0:
        data_limite = (hoje - datetime.timedelta(days=dias)).date()

    def formata_dt(dt):
        if not dt: return "N/A"
        if isinstance(dt, str): return dt
        return dt.strftime('%d/%m/%Y %H:%M')

    eventos = []

    # Tarefas
    q_tarefas = db.query(models.Tarefa).filter(models.Tarefa.cliente == nome)
    if data_limite:
        q_tarefas = q_tarefas.filter(models.Tarefa.vencimento >= data_limite)
    for t in q_tarefas.all():
        data_evento = datetime.datetime.combine(t.vencimento, datetime.time.min) if t.vencimento else hoje.replace(tzinfo=None)
        
        detalhes = [
            {"label": "Status", "valor": t.status, "cor": "blue"},
            {"label": "Depto", "valor": t.departamento, "cor": "slate"},
        ]
        if t.responsavel: detalhes.append({"label": "Responsável", "valor": t.responsavel, "cor": "slate"})
        if t.acao: detalhes.append({"label": "Ação", "valor": t.acao, "cor": "slate"})
        if t.protocolo: detalhes.append({"label": "Protocolo", "valor": t.protocolo, "cor": "purple"})

        eventos.append({
            "tipo": "tarefa",
            "data": data_evento.isoformat(),
            "titulo": f"Tarefa: {t.obrigacao}",
            "detalhes": detalhes,
            "cor": "bg-blue-500",
            "icone": "fa-list-check"
        })

    # Historico
    q_hist = db.query(models.HistoricoTarefa).filter(models.HistoricoTarefa.cliente == nome)
    if data_limite:
        q_hist = q_hist.filter(models.HistoricoTarefa.vencimento >= data_limite)
    for h in q_hist.all():
        data_evento = datetime.datetime.combine(h.vencimento, datetime.time.min) if h.vencimento else hoje.replace(tzinfo=None)
        
        detalhes = [
            {"label": "Status", "valor": h.status, "cor": "emerald"},
        ]
        if h.status_envio: detalhes.append({"label": "Envio", "valor": h.status_envio, "cor": "slate"})
        if h.conf_recto: detalhes.append({"label": "Recebido", "valor": formata_dt(h.conf_recto), "cor": "indigo"})
        if h.protocolo: detalhes.append({"label": "Protocolo", "valor": h.protocolo, "cor": "purple"})

        eventos.append({
            "tipo": "historico",
            "data": data_evento.isoformat(),
            "titulo": f"Concluída: {h.obrigacao}",
            "detalhes": detalhes,
            "cor": "bg-emerald-500",
            "icone": "fa-check-double"
        })

    # Protocolos
    q_prot = db.query(models.Protocolo).filter(models.Protocolo.cliente == nome)
    if data_limite:
        q_prot = q_prot.filter(models.Protocolo.data >= data_limite)
    for p in q_prot.all():
        dt = p.data if p.data else hoje
        
        detalhes = [
            {"label": "Obrigação", "valor": p.obrigacao, "cor": "slate"},
            {"label": "Status", "valor": p.status_envio, "cor": "purple"},
            {"label": "Destino", "valor": p.email, "cor": "slate"},
        ]
        if p.conf_recto: detalhes.append({"label": "Lido em", "valor": formata_dt(p.conf_recto), "cor": "indigo"})
        if p.wpp_notif: detalhes.append({"label": "WPP", "valor": formata_dt(p.wpp_notif), "cor": "emerald"})
        if p.responsavel: detalhes.append({"label": "Resp", "valor": p.responsavel, "cor": "slate"})

        eventos.append({
            "tipo": "protocolo",
            "data": dt.isoformat(),
            "titulo": f"Protocolo: {p.protocolo}",
            "detalhes": detalhes,
            "cor": "bg-purple-500",
            "icone": "fa-paper-plane"
        })

    # Solicitacoes
    q_sol = db.query(models.Solicitacao).filter(models.Solicitacao.cliente == nome)
    if data_limite:
        q_sol = q_sol.filter(models.Solicitacao.data >= data_limite)
    for s in q_sol.all():
        dt = s.data if s.data else hoje
        
        detalhes = [
            {"label": "Status", "valor": s.status, "cor": "amber"},
            {"label": "Avisos", "valor": str(s.qtd_avisos), "cor": "slate"},
        ]
        if s.data_envio: detalhes.append({"label": "Enviado", "valor": formata_dt(s.data_envio), "cor": "indigo"})
        if s.ultima_cobranca: detalhes.append({"label": "Última Cobrança", "valor": formata_dt(s.ultima_cobranca), "cor": "slate"})
        if s.responsavel: detalhes.append({"label": "Resp", "valor": s.responsavel, "cor": "slate"})

        eventos.append({
            "tipo": "solicitacao",
            "data": dt.isoformat(),
            "titulo": f"Solicitação: {s.id_legado or 'N/A'}",
            "detalhes": detalhes,
            "cor": "bg-amber-500",
            "icone": "fa-file-signature"
        })

    eventos.sort(key=lambda x: x["data"], reverse=True)

    return {"ok": True, "cliente": nome, "eventos": eventos}
'''
    new_content = content[:idx] + new_func
    with open(router_path, 'w', encoding='utf-8') as f:
        f.write(new_content)

# 2. Update app/templates/clientes.html to render details as badges
html_path = r'g:\Meu Drive\JanioPontesSaas\app\templates\clientes.html'
with open(html_path, 'r', encoding='utf-8') as f:
    html_content = f.read()

# We need to replace the JS block `const div = document.createElement('div');`
old_js = '''
                const div = document.createElement('div');
                div.className = 'relative pl-8 pb-6 group';
                div.innerHTML = `
                    <div class="absolute left-[-15px] top-1 w-8 h-8 rounded-full ${ev.cor} text-white flex items-center justify-center border-4 border-slate-50 shadow-sm z-10">
                        <i class="fa-solid ${ev.icone} text-[11px]"></i>
                    </div>
                    <div class="bg-white border border-slate-100 rounded-xl p-4 shadow-sm hover:shadow-md transition-shadow">
                        <div class="flex justify-between items-start mb-1">
                            <h4 class="font-bold text-jp-navy text-sm">${ev.titulo}</h4>
                            <span class="text-[10px] text-slate-400 font-medium whitespace-nowrap ml-2 bg-slate-100 px-2 py-0.5 rounded-full">${dataFormatada}</span>
                        </div>
                        <p class="text-xs text-slate-500">${ev.detalhe}</p>
                    </div>
                `;
                container.appendChild(div);
'''

new_js = '''
                const div = document.createElement('div');
                div.className = 'relative pl-8 pb-6 group';
                
                let badgesHtml = '';
                if (ev.detalhes && Array.isArray(ev.detalhes)) {
                    badgesHtml = '<div class="flex flex-wrap gap-2 mt-2">';
                    ev.detalhes.forEach(det => {
                        badgesHtml += `<span class="inline-flex items-center px-2 py-1 rounded-md text-[10px] font-medium bg-${det.cor}-50 text-${det.cor}-600 border border-${det.cor}-100">
                            <span class="font-bold mr-1 opacity-70">${det.label}:</span> ${det.valor}
                        </span>`;
                    });
                    badgesHtml += '</div>';
                } else if (ev.detalhe) {
                    badgesHtml = `<p class="text-xs text-slate-500 mt-1">${ev.detalhe}</p>`;
                }

                div.innerHTML = `
                    <div class="absolute left-[-15px] top-1 w-8 h-8 rounded-full ${ev.cor} text-white flex items-center justify-center border-4 border-slate-50 shadow-sm z-10">
                        <i class="fa-solid ${ev.icone} text-[11px]"></i>
                    </div>
                    <div class="bg-white border border-slate-100 rounded-xl p-4 shadow-sm hover:border-indigo-100 transition-colors">
                        <div class="flex justify-between items-start">
                            <h4 class="font-bold text-jp-navy text-sm">${ev.titulo}</h4>
                            <span class="text-[10px] text-slate-500 font-medium whitespace-nowrap ml-2 bg-slate-100 px-2 py-0.5 rounded-full"><i class="fa-regular fa-clock mr-1"></i>${dataFormatada}</span>
                        </div>
                        ${badgesHtml}
                    </div>
                `;
                container.appendChild(div);
'''

if old_js in html_content:
    html_content = html_content.replace(old_js, new_js)
    with open(html_path, 'w', encoding='utf-8') as f:
        f.write(html_content)
    print("UI and Router Updated!")
else:
    print("Could not find old JS block. Might already be updated or structured differently.")

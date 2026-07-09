import os
import re

# 1. Update app/routers/cliente.py
router_path = r'g:\Meu Drive\JanioPontesSaas\app\routers\cliente.py'
with open(router_path, 'r', encoding='utf-8') as f:
    router_content = f.read()

panorama_route = '''
@router.get("/api/clientes/{cliente_id}/panorama")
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

    eventos = []

    # Tarefas
    q_tarefas = db.query(models.Tarefa).filter(models.Tarefa.cliente == nome)
    if data_limite:
        q_tarefas = q_tarefas.filter(models.Tarefa.vencimento >= data_limite)
    for t in q_tarefas.all():
        data_evento = datetime.datetime.combine(t.vencimento, datetime.time.min) if t.vencimento else hoje.replace(tzinfo=None)
        eventos.append({
            "tipo": "tarefa",
            "data": data_evento.isoformat(),
            "titulo": f"Tarefa: {t.obrigacao}",
            "detalhe": f"Status: {t.status} - Depto: {t.departamento}",
            "cor": "bg-blue-500",
            "icone": "fa-list-check"
        })

    # Historico
    q_hist = db.query(models.HistoricoTarefa).filter(models.HistoricoTarefa.cliente == nome)
    if data_limite:
        q_hist = q_hist.filter(models.HistoricoTarefa.vencimento >= data_limite)
    for h in q_hist.all():
        data_evento = datetime.datetime.combine(h.vencimento, datetime.time.min) if h.vencimento else hoje.replace(tzinfo=None)
        eventos.append({
            "tipo": "historico",
            "data": data_evento.isoformat(),
            "titulo": f"Concluída: {h.obrigacao}",
            "detalhe": f"Status: {h.status}",
            "cor": "bg-emerald-500",
            "icone": "fa-check-double"
        })

    # Protocolos
    q_prot = db.query(models.Protocolo).filter(models.Protocolo.cliente == nome)
    if data_limite:
        q_prot = q_prot.filter(models.Protocolo.data >= data_limite)
    for p in q_prot.all():
        dt = p.data if p.data else hoje
        eventos.append({
            "tipo": "protocolo",
            "data": dt.isoformat(),
            "titulo": f"Protocolo: {p.protocolo}",
            "detalhe": f"Obg: {p.obrigacao} - Enviado p/: {p.email}",
            "cor": "bg-purple-500",
            "icone": "fa-paper-plane"
        })

    # Solicitacoes
    q_sol = db.query(models.Solicitacao).filter(models.Solicitacao.cliente == nome)
    if data_limite:
        q_sol = q_sol.filter(models.Solicitacao.data >= data_limite)
    for s in q_sol.all():
        dt = s.data if s.data else hoje
        eventos.append({
            "tipo": "solicitacao",
            "data": dt.isoformat(),
            "titulo": f"Solicitação: {s.id_legado or 'N/A'}",
            "detalhe": f"Status: {s.status}",
            "cor": "bg-amber-500",
            "icone": "fa-file-signature"
        })

    eventos.sort(key=lambda x: x["data"], reverse=True)

    return {"ok": True, "cliente": nome, "eventos": eventos}
'''
if 'def get_cliente_panorama' not in router_content:
    with open(router_path, 'a', encoding='utf-8') as f:
        f.write('\n' + panorama_route + '\n')

# 2. Update app/templates/partials/clientes_table.html
table_path = r'g:\Meu Drive\JanioPontesSaas\app\templates\partials\clientes_table.html'
with open(table_path, 'r', encoding='utf-8') as f:
    table_content = f.read()

table_content = table_content.replace(
    '<tr class="border-b border-slate-100 hover:bg-slate-50 transition-colors group">',
    '<tr class="border-b border-slate-100 hover:bg-slate-50 transition-colors group cursor-pointer" onclick="abrirPanorama(\'{{ c.id }}\', \'{{ c.cliente | escape }}\')">'
)
table_content = table_content.replace('onclick="abrirEdicaoCliente(', 'onclick="event.stopPropagation(); abrirEdicaoCliente(')
with open(table_path, 'w', encoding='utf-8') as f:
    f.write(table_content)

# 3. Update app/templates/clientes.html
html_path = r'g:\Meu Drive\JanioPontesSaas\app\templates\clientes.html'
with open(html_path, 'r', encoding='utf-8') as f:
    html_content = f.read()

modal_panorama = '''
<!-- Modal Panorama Cliente -->
<div id="modal-panorama" class="hidden fixed inset-0 bg-slate-900/60 backdrop-blur-sm z-50 flex items-center justify-center p-4 transition-all">
    <div class="bg-white rounded-2xl shadow-2xl w-full max-w-3xl overflow-hidden flex flex-col max-h-[90vh]">
        <!-- Header -->
        <div class="p-5 border-b border-slate-100 flex justify-between items-center bg-gradient-to-r from-slate-50 to-indigo-50/30">
            <div class="flex items-center gap-3">
                <div class="w-10 h-10 rounded-xl bg-indigo-100 text-indigo-600 flex items-center justify-center">
                    <i class="fa-solid fa-chart-pie text-lg"></i>
                </div>
                <div>
                    <h3 id="titulo-panorama" class="font-bold text-jp-navy text-lg leading-tight">Visão Sistêmica</h3>
                    <p class="text-[11px] text-slate-400 mt-0.5">Acompanhamento 360º de ações do cliente</p>
                </div>
            </div>
            <button onclick="fecharPanorama()" class="w-8 h-8 rounded-lg hover:bg-red-50 text-slate-400 hover:text-red-500 transition-all flex items-center justify-center">
                <i class="fa-solid fa-xmark text-lg"></i>
            </button>
        </div>
        
        <!-- Controls -->
        <div class="px-6 py-3 border-b border-slate-100 bg-slate-50 flex justify-between items-center">
            <select id="panorama-periodo" onchange="recarregarPanorama()" class="glass-input text-xs">
                <option value="30">Últimos 30 Dias</option>
                <option value="90">Últimos 90 Dias</option>
                <option value="180">Últimos 6 meses</option>
                <option value="0">Todo o Histórico</option>
            </select>
        </div>

        <!-- Body / Timeline -->
        <div class="p-6 overflow-y-auto custom-scrollbar flex-1 bg-slate-50">
            <div id="panorama-loading" class="text-center py-10 hidden">
                <i class="fa-solid fa-spinner animate-spin text-3xl text-indigo-500 mb-3"></i>
                <p class="text-sm text-slate-500">Carregando visão sistêmica...</p>
            </div>
            <div class="relative ml-4" id="panorama-timeline">
                <!-- Timeline inject here -->
            </div>
        </div>
    </div>
</div>

<script>
let currentPanoramaId = null;

function fecharPanorama() {
    document.getElementById('modal-panorama').classList.add('hidden');
}

async function abrirPanorama(id, nome) {
    currentPanoramaId = id;
    document.getElementById('titulo-panorama').textContent = nome;
    document.getElementById('modal-panorama').classList.remove('hidden');
    document.getElementById('panorama-periodo').value = '30';
    await carregarDadosPanorama(30);
}

async function recarregarPanorama() {
    const dias = document.getElementById('panorama-periodo').value;
    await carregarDadosPanorama(dias);
}

async function carregarDadosPanorama(dias) {
    const container = document.getElementById('panorama-timeline');
    const loader = document.getElementById('panorama-loading');
    
    container.innerHTML = '';
    loader.classList.remove('hidden');
    
    try {
        const response = await fetch('/api/clientes/' + currentPanoramaId + '/panorama?dias=' + dias);
        const data = await response.json();
        
        loader.classList.add('hidden');
        
        if (data.eventos && data.eventos.length > 0) {
            // Linha vertical
            const linha = document.createElement('div');
            linha.className = 'absolute left-0 top-0 bottom-0 w-0.5 bg-slate-200';
            container.appendChild(linha);
            
            data.eventos.forEach(ev => {
                const dataFormatada = new Date(ev.data).toLocaleDateString('pt-BR') + ' ' + new Date(ev.data).toLocaleTimeString('pt-BR', {hour: '2-digit', minute:'2-digit'});
                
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
            });
        } else {
            container.innerHTML = '<div class="text-center py-10"><i class="fa-solid fa-folder-open text-3xl text-slate-300 mb-3"></i><p class="text-sm text-slate-500">Nenhum evento encontrado no período selecionado.</p></div>';
        }
    } catch (err) {
        loader.classList.add('hidden');
        container.innerHTML = '<div class="text-center py-10 text-red-500"><i class="fa-solid fa-triangle-exclamation text-3xl mb-3"></i><p class="text-sm">Erro ao carregar os dados.</p></div>';
    }
}
</script>
'''

if 'id="modal-panorama"' not in html_content:
    html_content = html_content.replace('<script>', modal_panorama + '\n<script>', 1)
    with open(html_path, 'w', encoding='utf-8') as f:
        f.write(html_content)
    print("Update complete")

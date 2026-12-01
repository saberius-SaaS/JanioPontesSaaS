// ==========================================
// TOAST SYSTEM (substitui alerts nativos)
// ==========================================
let _toastTimer = null;
function mostrarToast(titulo, mensagem, tipo = 'info') {
    const el = document.getElementById('portal-toast');
    const iconMap = {
        info:    '<i class="fa-solid fa-info-circle text-lg text-sky-500"></i>',
        warning: '<i class="fa-solid fa-triangle-exclamation text-lg text-amber-500"></i>',
        success: '<i class="fa-solid fa-check-circle text-lg text-emerald-500"></i>',
        error:   '<i class="fa-solid fa-circle-exclamation text-lg text-red-500"></i>'
    };
    document.getElementById('toast-icon').innerHTML = iconMap[tipo] || iconMap.info;
    document.getElementById('toast-title').textContent = titulo;
    document.getElementById('toast-msg').textContent = mensagem;
    el.classList.remove('hidden');
    if (_toastTimer) clearTimeout(_toastTimer);
    _toastTimer = setTimeout(fecharToast, 5000);
}
function fecharToast() {
    document.getElementById('portal-toast').classList.add('hidden');
}

// ==========================================
// BUSCA ULTRA-RÁPIDA (Filtro Client-Side)
// ==========================================
function filtrarDocumentos() {
    const termo = document.getElementById('searchInput').value.toLowerCase();
    const grupos = document.querySelectorAll('.doc-group');
    let encontrouAlgum = false;

    grupos.forEach(grupo => {
        const itens = grupo.querySelectorAll('.doc-item');
        let grupoVisivel = false;

        itens.forEach(item => {
            const nome = item.getAttribute('data-nome') || '';
            const prot = item.getAttribute('data-prot') || '';
            const comp = item.getAttribute('data-competencia') || '';
            
            if (nome.includes(termo) || prot.includes(termo) || comp.includes(termo)) {
                item.style.display = 'block';
                grupoVisivel = true;
                encontrouAlgum = true;
            } else {
                item.style.display = 'none';
            }
        });

        grupo.style.display = grupoVisivel ? 'block' : 'none';
    });

    document.getElementById('noResults').style.display = encontrouAlgum || grupos.length === 0 ? 'none' : 'flex';
}

// ==========================================
// VISUALIZADOR SPLIT-VIEW E MODAL MOBILE
// ==========================================
function abrirVisualizador(el) {
    const id_protocolo = el.dataset.id;
    const url = el.dataset.url;
    const titulo = el.dataset.titulo;
    const acao = el.dataset.acao;
    const mensagem = el.dataset.mensagem;
    const data_doc = el.dataset.data;

    const viewerEmpty = document.getElementById('viewerEmpty');
    const viewerToolbar = document.getElementById('viewerToolbar');
    const viewerMessage = document.getElementById('viewerMessage');
    const iframe = document.getElementById('docFrame');
    const loader = document.getElementById('viewerLoader');
    const isMobile = window.innerWidth < 1024 || /Android|webOS|iPhone|iPad|iPod|BlackBerry|IEMobile|Opera Mini/i.test(navigator.userAgent);

    // === COMUNICAR: exibir mensagem no painel ===
    if (acao === 'COMUNICAR') {
        viewerEmpty.classList.add('opacity-0', 'pointer-events-none');
        viewerToolbar.classList.add('opacity-0');
        viewerMessage.classList.remove('hidden');
        iframe.src = 'about:blank';
        iframe.classList.remove('opacity-100');

        document.getElementById('msgContent').innerHTML = mensagem || "Nenhuma mensagem fornecida.";
        
        if (document.getElementById('msgDateBadge')) {
            document.getElementById('msgDateBadge').innerHTML = `<i class="fa-regular fa-calendar mr-1.5"></i> <span>${data_doc || 'Recente'}</span>`;
        }

        marcarComoLido(el, id_protocolo);

        if (isMobile) {
            viewerMessage.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
        return;
    }

    // === ARQUIVO: verificar URL ===
    if (!url || url === 'None' || url.trim() === '') {
        mostrarToast('Arquivo Indisponível', 'Este documento não possui um anexo digital no momento.', 'warning');
        return;
    }

    const count = parseInt(el.dataset.count || '1', 10);
    let links = [];
    try { links = JSON.parse(el.dataset.links || '[]'); } catch(e) { links = url ? [url] : []; }

    // === NO CELULAR: ABRIR DIRETAMENTE NO MODAL FULLSCREEN ===
    if (isMobile) {
        if (count > 1 && links.length > 0) {
            // Abrir primeiro arquivo ou listar
            const firstLink = links[0];
            const isPdf = firstLink.toLowerCase().includes('.pdf');
            const isImg = /\.(png|jpe?g|webp|gif)/i.test(firstLink);
            openDashPreview(firstLink, isPdf, isImg, titulo || '1');
        } else {
            const isPdf = url.toLowerCase().includes('.pdf');
            const isImg = /\.(png|jpe?g|webp|gif)/i.test(url);
            openDashPreview(url, isPdf, isImg, titulo || 'Documento');
        }
        marcarComoLido(el, id_protocolo);
        return;
    }

    viewerEmpty.classList.add('opacity-0', 'pointer-events-none');
    viewerMessage.classList.add('hidden');

    // === MÚLTIPLOS ARQUIVOS (DESKTOP): painel de seleção ===
    if (count > 1) {
        viewerToolbar.classList.add('opacity-0');
        iframe.src = 'about:blank';
        iframe.classList.remove('opacity-100');
        loader.classList.add('hidden');

        const multiPanel = document.getElementById('viewerMulti');
        const multiGrid  = document.getElementById('viewerMultiGrid');
        multiGrid.innerHTML = '';

        links.forEach((lnk, i) => {
            const isPdf = lnk.toLowerCase().includes('.pdf');
            const isImg = /\.(png|jpe?g|webp|gif)/i.test(lnk);
            const typeLabel = isPdf ? 'PDF' : isImg ? 'Imagem' : 'Documento';

            const card = document.createElement('div');
            card.className = 'group relative rounded-2xl border border-slate-200 bg-white hover:border-indigo-300 hover:shadow-lg transition-all duration-200 overflow-hidden';

            let previewHtml;
            if (isPdf) {
                previewHtml = `<iframe src="${lnk}" class="w-full h-full border-0 pointer-events-none" title="PDF ${i+1}"></iframe>`;
            } else if (isImg) {
                previewHtml = `<img src="${lnk}" alt="Arquivo ${i+1}" class="h-full w-full object-cover" onerror="this.parentElement.innerHTML='<i class=\'fa-solid fa-image text-4xl text-slate-300\'></i>'">`;
            } else {
                previewHtml = '<i class="fa-solid fa-file text-4xl text-slate-400"></i>';
            }

            card.innerHTML = `
                <div class="h-44 flex items-center justify-center bg-gradient-to-br from-slate-50 to-slate-100 relative overflow-hidden">
                    ${previewHtml}
                </div>
                <div class="px-3 py-2.5 flex items-center justify-between">
                    <div>
                        <p class="text-xs font-bold text-slate-700">Arquivo ${i + 1}</p>
                        <p class="text-[10px] text-slate-400 uppercase">${typeLabel}</p>
                    </div>
                    <a href="${lnk}" target="_blank"
                       class="flex items-center gap-1 bg-indigo-600 hover:bg-indigo-700 text-white text-[10px] font-bold px-2.5 py-1.5 rounded-lg transition-colors" onclick="event.stopPropagation()">
                        <i class="fa-solid fa-cloud-arrow-down"></i> Baixar
                    </a>
                </div>`;

            multiGrid.appendChild(card);
        });

        multiPanel.classList.remove('hidden');
        marcarComoLido(el, id_protocolo);
        return;
    }

    // === ARQUIVO ÚNICO (DESKTOP): exibir no iframe ===
    document.getElementById('viewerMulti').classList.add('hidden');
    viewerToolbar.classList.remove('opacity-0');
    document.getElementById('viewerTitle').textContent = titulo;
    document.getElementById('btnExternal').href = url;
    document.getElementById('btnDownload').href = url;

    iframe.classList.remove('opacity-100');
    loader.classList.remove('hidden');
    iframe.src = url;

    iframe.onload = () => {
        loader.classList.add('hidden');
        iframe.classList.add('opacity-100');
    };

    marcarComoLido(el, id_protocolo);
}

function marcarComoLido(el, id_protocolo) {
    if (el) {
        const badge = el.querySelector('.pulse-badge');
        if (badge) {
            badge.style.transition = 'opacity 0.3s';
            badge.style.opacity = '0';
            setTimeout(() => badge.remove(), 300);
        }
    }
    if (id_protocolo) {
        fetch(`/acesso/${id_protocolo}`, { method: 'GET' }).catch(() => {});
    }
}

function openDashPreview(url, isPdf, isImg, idx) {
    const modal    = document.getElementById('dash-preview-modal');
    const iframe   = document.getElementById('dash-preview-iframe');
    const img      = document.getElementById('dash-preview-img');
    const fallback = document.getElementById('dash-preview-fallback');
    const title    = document.getElementById('dash-preview-title');
    const icon     = document.getElementById('dash-preview-icon');
    const dl       = document.getElementById('dash-preview-dl');
    const fbDl     = document.getElementById('dash-preview-fallback-dl');

    iframe.classList.add('hidden');   iframe.src = '';
    img.classList.add('hidden');      img.src = '';
    fallback.classList.add('hidden'); fallback.classList.remove('flex');

    dl.href = url; fbDl.href = url;
    title.textContent = typeof idx === 'string' ? idx : ('Arquivo ' + idx);

    if (isPdf) {
        icon.innerHTML = '<i class="fa-solid fa-file-pdf text-red-400"></i>';
        iframe.src = url;
        iframe.classList.remove('hidden');
    } else if (isImg) {
        icon.innerHTML = '<i class="fa-solid fa-image text-sky-400"></i>';
        img.src = url;
        img.classList.remove('hidden');
    } else {
        icon.innerHTML = '<i class="fa-solid fa-file text-slate-300"></i>';
        fallback.classList.remove('hidden'); fallback.classList.add('flex');
    }

    modal.classList.remove('hidden');
    document.body.style.overflow = 'hidden';
}

function closeDashPreview() {
    document.getElementById('dash-preview-modal').classList.add('hidden');
    document.getElementById('dash-preview-iframe').src = '';
    document.getElementById('dash-preview-img').src = '';
    document.body.style.overflow = '';
}

document.addEventListener('keydown', e => { if (e.key === 'Escape') closeDashPreview(); });

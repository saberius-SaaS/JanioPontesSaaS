import os

html_path = r'g:\Meu Drive\JanioPontesSaas\app\templates\clientes.html'
with open(html_path, 'r', encoding='utf-8') as f:
    content = f.read()

# Update abrirPanorama
old_abrir = '''async function abrirPanorama(id, nome) {
    currentPanoramaId = id;
    document.getElementById('titulo-panorama').textContent = nome;'''

new_abrir = '''async function abrirPanorama(id, nome) {
    currentPanoramaId = id;
    const modal = document.getElementById('modal-panorama');
    if (modal.parentElement !== document.body) {
        document.body.appendChild(modal);
    }
    document.body.style.overflow = 'hidden';
    document.getElementById('titulo-panorama').textContent = nome;'''

# Update fecharPanorama
old_fechar = '''function fecharPanorama() {
    document.getElementById('modal-panorama').classList.add('hidden');
}'''

new_fechar = '''function fecharPanorama() {
    document.getElementById('modal-panorama').classList.add('hidden');
    document.body.style.overflow = '';
}'''

if old_abrir in content:
    content = content.replace(old_abrir, new_abrir)
    content = content.replace(old_fechar, new_fechar)
    with open(html_path, 'w', encoding='utf-8') as f:
        f.write(content)
    print("Modal scroll fix applied!")
else:
    print("Could not find the function strings.")

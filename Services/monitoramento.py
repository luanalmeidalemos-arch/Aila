import requests
from dotenv import load_dotenv
import os
from watchdog.observers import Observer 
from watchdog.events import FileSystemEventHandler
import time

load_dotenv()
OPENWEBUI_URL = os.getenv("OPENWEBUI_URL")
HEADERS = {"Authorization": f"Bearer {os.getenv('OPENWEBUI_TOKEN')}"}
PASTA_RAIZ = os.getenv("PASTA_RAIZ")
COLECOES = {
    "CONHECIMENTO-IA":  os.getenv("COLLECTION_CONHECIMENTO"),
    "REGISTROS":        os.getenv("COLLECTION_REGISTROS"),
    "PROCESSAMENTO":    os.getenv("COLLECTION_PROCESSAMENTO"),
    "RECURSOS":         os.getenv("COLLECTION_RECURSOS"),
    "INPUT":            os.getenv("COLLECTION_INPUT"),
}
arquivos_enviados = {} # Dicionário para rastrear arquivos enviados: chave = caminho relativo, valor = file_id no Open WebUI
DELAY_INICIO  = 10  # segundos para esperar o Docker subir

# ══════════════════════════════════════════════════════════
# WATCHDOG — sincronização Obsidian → Open WebUI
# ════════════════════════════════════════════════
def aguarda_openwebui():
    print(f"⏳ Aguardando {DELAY_INICIO}s para o Docker iniciar...")
    time.sleep(DELAY_INICIO)
    print("🔄 Verificando se o Open WebUI está disponível...")
    while True:
        try:
            r = requests.get(f"{OPENWEBUI_URL}/api/v1/auths", timeout=5)
            if r.status_code in [200, 401, 403]:
                print("✅ Open WebUI disponível!")
                return
        except Exception:
            pass
        print("⏳ Tentando novamente em 10s...")
        time.sleep(10)


def resolve_colecao(caminho_arquivo):
    caminho_rel = os.path.relpath(caminho_arquivo, PASTA_RAIZ)
    partes = caminho_rel.split(os.sep)
    if len(partes) < 2:
        return None, None, None, None
    subpasta = partes[0]
    if subpasta not in COLECOES:
        return None, None, None, None
    partes_internas = partes[1:]
    nome_display = "__".join(partes_internas)
    return subpasta, COLECOES[subpasta], caminho_rel, nome_display


def upload_arquivo(caminho_arquivo, modificado=False):
    subpasta, collection_id, chave, nome_display = resolve_colecao(caminho_arquivo)
    if not collection_id:
        return
    if modificado and chave in arquivos_enviados:
        file_id_antigo = arquivos_enviados[chave]
        requests.post(
            f"{OPENWEBUI_URL}/api/v1/knowledge/{collection_id}/file/remove",
            headers=HEADERS, json={"file_id": file_id_antigo}
        )
        requests.delete(
            f"{OPENWEBUI_URL}/api/v1/files/{file_id_antigo}",
            headers=HEADERS
        )
        print(f"🗑️  Versão antiga removida: {nome_display}")
    with open(caminho_arquivo, "rb") as f:
        r = requests.post(
            f"{OPENWEBUI_URL}/api/v1/files/",
            headers=HEADERS,
            files={"file": (nome_display, f, "text/plain")}
        )
    if r.status_code != 200:
        print(f"❌ Erro ao subir {nome_display}: {r.text}")
        return
    file_id = r.json().get("id")
    arquivos_enviados[chave] = file_id
    print(f"✅ Enviado: {nome_display} (id: {file_id})")
    r2 = requests.post(
        f"{OPENWEBUI_URL}/api/v1/knowledge/{collection_id}/file/add",
        headers=HEADERS, json={"file_id": file_id}
    )
    if r2.status_code == 200:
        print(f"📚 Adicionado à coleção '{subpasta}': {nome_display}")
    else:
        print(f"❌ Erro ao adicionar à coleção: {r2.text}")


def deletar_arquivo(caminho_arquivo):
    subpasta, collection_id, chave, nome_display = resolve_colecao(caminho_arquivo)
    if not collection_id or chave not in arquivos_enviados:
        return
    file_id = arquivos_enviados[chave]
    requests.post(
        f"{OPENWEBUI_URL}/api/v1/knowledge/{collection_id}/file/remove",
        headers=HEADERS, json={"file_id": file_id}
    )
    r2 = requests.delete(
        f"{OPENWEBUI_URL}/api/v1/files/{file_id}", headers=HEADERS
    )
    if r2.status_code == 200:
        del arquivos_enviados[chave]
        print(f"🗑️  Deletado: {nome_display}")
    else:
        print(f"❌ Erro ao deletar {nome_display}: {r2.text}")


class MonitorObsidian(FileSystemEventHandler):
    def on_created(self, event):
        if not event.is_directory and event.src_path.endswith(".md"):
            print(f"\n📄 Novo arquivo: {event.src_path}")
            time.sleep(1)
            upload_arquivo(event.src_path, modificado=False)

    def on_modified(self, event):
        if not event.is_directory and event.src_path.endswith(".md"):
            print(f"\n✏️  Modificado: {event.src_path}")
            time.sleep(1)
            upload_arquivo(event.src_path, modificado=True)

    def on_deleted(self, event):
        if not event.is_directory and event.src_path.endswith(".md"):
            print(f"\n❌ Apagado: {event.src_path}")
            deletar_arquivo(event.src_path)


def iniciar_watchdog():
    aguarda_openwebui()
    print(f"\n👁️  Monitorando: {PASTA_RAIZ}")
    print(f"📂 Coleções: {', '.join(COLECOES.keys())}\n") 
    event_handler = MonitorObsidian()
    observer = Observer()
    observer.schedule(event_handler, path=PASTA_RAIZ, recursive=True)
    observer.start()
    try:
        while True:
            time.sleep(5)
    except KeyboardInterrupt:
        observer.stop()
    observer.join()
    
if __name__ == "__main__":
    iniciar_watchdog()
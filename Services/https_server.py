# ══════════════════════════════════════════════════════════
# HTTP SERVER — serve arquivos estáticos (ObsidianGraph)
# ══════════════════════════════════════════════════════════

import http.server
import os
import threading
import http.server
import socketserver
from dotenv import load_dotenv
load_dotenv()

HTTP_PASTA = os.getenv("HTTP_PASTA", "Interface/Obsidiangraph")
HTTP_PORT = int(os.getenv("HTTP_PORT", 8000))

class SilentHTTPHandler(http.server.SimpleHTTPRequestHandler):
    """Handler sem logs no terminal para não poluir o output."""
    def log_message(self, format, *args):
        pass  # silencia os logs

    def end_headers(self):
        # Adiciona CORS para permitir acesso do navegador
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        super().end_headers()
        
def iniciar_http():
    pasta = HTTP_PASTA
    if not os.path.isdir(pasta):
        print(f"⚠️  Pasta HTTP não encontrada: {pasta}")
        print(f"⚠️  Servidor HTTP não iniciado. Verifique HTTP_PASTA nas configurações.")
        return

    os.chdir(pasta)
    with socketserver.TCPServer(("", HTTP_PORT), SilentHTTPHandler) as httpd:
        print(f"🌐 HTTP Server rodando em http://localhost:{HTTP_PORT}")
        httpd.serve_forever()

import json
import os
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse

from google_auth_oauthlib.flow import Flow

CLIENT_ID = os.environ["GMAIL_MCP_CLIENT_ID"]
CLIENT_SECRET = os.environ["GMAIL_MCP_CLIENT_SECRET"]

REDIRECT_URI = os.getenv(
    "GMAIL_REDIRECT_URI",
    "http://localhost:3030/callback",
)

TOKEN_FILE = Path(os.getenv("GMAIL_TOKEN_FILE", "/data/token.json"))

# delete_email exige este escopo completo.
SCOPES = ["https://mail.google.com/",
          "https://www.googleapis.com/auth/calendar.readonly"]


def main():
    client_config = {
        "web": {
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [REDIRECT_URI],
        }
    }

    flow = Flow.from_client_config(
        client_config,
        scopes=SCOPES,
        redirect_uri=REDIRECT_URI,
    )

    authorization_url, state = flow.authorization_url(
        access_type="offline",
        prompt="consent",
    )

    parsed = urlparse(REDIRECT_URI)
    callback_path = parsed.path or "/"
    result = {}
    done = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            parsed_request = urlparse(self.path)

            if parsed_request.path != callback_path:
                self.send_response(404)
                self.end_headers()
                return

            result["url"] = (
                f"http://localhost:{parsed.port}{self.path}"
            )

            body = (
                "<html><body style='font-family:Arial;padding:32px'>"
                "<h2>Gmail autorizado para a AILA.</h2>"
                "<p>Você pode fechar esta aba.</p>"
                "</body></html>"
            ).encode("utf-8")

            self.send_response(200)
            self.send_header(
                "Content-Type",
                "text/html; charset=utf-8",
            )
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            done.set()

        def log_message(self, format, *args):
            return

    server = HTTPServer(
        ("0.0.0.0", parsed.port or 3030),
        Handler,
    )

    thread = threading.Thread(
        target=server.serve_forever,
        daemon=True,
    )
    thread.start()

    print("\nAbra esta URL no navegador:\n")
    print(authorization_url)
    print("\nAguardando autorização...\n")

    try:
        webbrowser.open(authorization_url)
    except Exception:
        pass

    if not done.wait(300):
        server.shutdown()
        raise TimeoutError("Tempo de autorização esgotado.")

    server.shutdown()
    server.server_close()

    flow.fetch_token(
        authorization_response=result["url"]
    )

    TOKEN_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )
    TOKEN_FILE.write_text(
        flow.credentials.to_json(),
        encoding="utf-8",
    )

    print(f"Autorização concluída. Token salvo em {TOKEN_FILE}")


if __name__ == "__main__":
    main()

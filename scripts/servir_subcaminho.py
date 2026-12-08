"""Serve uma pasta `dist` sob o mesmo subcaminho do GitHub Pages
(https://USUARIO.github.io/REPOSITORIO/), para testes locais.

Uso: python scripts/servir_subcaminho.py [dist] [porta] [/dinamicas-do-trabalho-piauiense/]
Qualquer caminho fora do subcaminho responde 404, como no GitHub Pages.
"""
import functools
import http.server
import sys
from pathlib import Path

dist = Path(sys.argv[1] if len(sys.argv) > 1 else "dist").resolve()
porta = int(sys.argv[2]) if len(sys.argv) > 2 else 4321
prefixo = sys.argv[3] if len(sys.argv) > 3 else "/dinamicas-do-trabalho-piauiense/"


class Manipulador(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):
        caminho = path.split("?", 1)[0].split("#", 1)[0]
        if not caminho.startswith(prefixo):
            return str(dist / "__inexistente__")
        return super().translate_path("/" + caminho[len(prefixo):])

    def log_message(self, *args):
        pass


http.server.ThreadingHTTPServer.allow_reuse_address = True
with http.server.ThreadingHTTPServer(("127.0.0.1", porta), functools.partial(Manipulador, directory=str(dist))) as s:
    print(f"Servindo {dist} em http://127.0.0.1:{porta}{prefixo}")
    s.serve_forever()

"""Servidor local da interface (http://127.0.0.1:porta). Só atende o próprio computador."""
from __future__ import annotations

import json
import threading
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import calculo, desenho, fluxo, memoria
from . import caso as C
from .otimizador import servico

INTERFACE = fluxo.RAIZ / "interface"
EXEMPLOS = fluxo.RAIZ / "exemplos"
TIPOS = {".html": "text/html", ".js": "text/javascript", ".css": "text/css"}
ESTADO = {"rodando": False, "log": [], "resultado": None, "erro": None}
TRAVA = threading.Lock()


def _rodar(bruto, com_geo5, pasta_exe):
    try:
        r = fluxo.executar(bruto, com_geo5, pasta_exe, log=lambda s: ESTADO["log"].append(str(s)))
        ESTADO["resultado"] = {"pasta": Path(r["pasta"]).name, "caminho": r["pasta"],
                               "geo": {k: v for k, v in r["geo"].items() if k != "fotos"} if r["geo"] else None}
    except Exception as e:  # noqa: BLE001
        ESTADO["erro"] = str(e)
        ESTADO["log"].append(traceback.format_exc())
    finally:
        ESTADO["rodando"] = False


def calcular(bruto):
    c = C.normalizar(bruto)
    r = calculo.calcular(c)
    from .plaxis import plano
    r["fundacao"]["reduzida"] = plano.fundacao_do_muro(bruto)
    svg, cotas = desenho.croqui(c)
    return {"croqui": svg, "cotas": cotas, "quadro": memoria.quadro(r), "aviso": memoria.aviso_fundacao(r["fundacao"]), "ok": r["ok"], "secao": desenho.secao(c, r), "diagrama": desenho.diagrama(r)}


class Tratador(BaseHTTPRequestHandler):
    pasta_exe = None

    def log_message(self, *a):
        pass

    def _enviar(self, corpo, tipo, cod=200):
        self.send_response(cod)
        self.send_header("Content-Type", tipo + "; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)

    def _json(self, obj, cod=200):
        self._enviar(json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json", cod)

    def _local(self):
        """Só o próprio computador e a própria página (recusa pedidos vindos de outros sites)."""
        host = (self.headers.get("Host") or "").split(":")[0]
        org = self.headers.get("Origin")
        return host in ("127.0.0.1", "localhost") and (not org or urlparse(org).hostname in ("127.0.0.1", "localhost"))

    def do_GET(self):
        if not self._local():
            return self.send_error(403)
        u = urlparse(self.path)
        nome = "index.html" if u.path == "/" else u.path[1:]
        if nome in ("index.html", "app.js", "terrenos.js", "otimizador.js", "cotas.js", "estilo.css"):
            return self._enviar((INTERFACE / nome).read_bytes(), TIPOS[Path(nome).suffix])
        if u.path.startswith("/otimizador/"):
            return servico.get(self, u.path)
        if u.path == "/slide_global.js":
            import slide_global                   # só aqui: o outro programa usa este servidor e não precisa do módulo
            return self._enviar(slide_global.tela(), "text/javascript")
        if u.path == "/api/exemplos":
            return self._json([{"nome": p.stem, "caso": json.loads(p.read_text(encoding="utf-8"))} for p in sorted(EXEMPLOS.glob("*.json"))])
        if u.path == "/api/estado":
            return self._json(ESTADO)
        if u.path == "/memoria":
            arq = (fluxo.RESULTADOS / parse_qs(u.query).get("pasta", [""])[0] / "memoria.html").resolve()
            if arq.is_relative_to(fluxo.RESULTADOS.resolve()) and arq.exists():
                return self._enviar(arq.read_bytes(), "text/html")
        self.send_error(404)

    def do_POST(self):
        if not self._local():
            return self.send_error(403)
        try:
            d = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            u = urlparse(self.path).path
            if u.startswith("/otimizador/"):
                return servico.post(self, u, d)
            if u == "/api/calcular":
                return self._json(calcular(d["caso"]))
            if u == "/api/slide_global":
                import slide_global
                from . import para_slide
                return self._json(slide_global.atender(d, para_slide, fluxo.RESULTADOS))
            if u == "/api/vista3d":
                return self._json({"svg": desenho.vista3d(C.normalizar(d["caso"]), float(d["yaw"]), float(d["pitch"]))})
            if u == "/api/rodar":
                C.normalizar(d["caso"])
                with TRAVA:
                    if ESTADO["rodando"]:
                        return self._json({"erro": "Já há um cálculo rodando."}, 409)
                    ESTADO.update(rodando=True, log=[], resultado=None, erro=None)
                threading.Thread(target=_rodar, args=(d["caso"], bool(d.get("geo5")), self.pasta_exe), daemon=True).start()
                return self._json({"ok": True})
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            return self._json({"erro": str(e)}, 400)
        self.send_error(404)


def servir(porta, abrir=True, pasta_exe=None):
    Tratador.pasta_exe = pasta_exe
    srv = ThreadingHTTPServer(("127.0.0.1", porta), Tratador)
    url = f"http://127.0.0.1:{porta}/"
    print(f"Muro de gabião · GEO5 2024: {url} (feche esta janela para encerrar)", flush=True)
    if abrir:
        webbrowser.open(url)
    srv.serve_forever()

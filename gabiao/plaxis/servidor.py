"""Interface do programa do PLAXIS: a mesma tela do muro, com os campos e os botões do PLAXIS."""
from __future__ import annotations

import json
import threading
import traceback
import webbrowser
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .. import calculo, desenho, memoria
from .. import caso as C
from ..otimizador import servico
from ..servidor import EXEMPLOS, INTERFACE, TIPOS, Tratador
from . import desenho as DP
from . import entrada, fluxo, modelo, verificar

ESTADO = {"rodando": False, "log": [], "resultado": None, "erro": None}
TRAVA = threading.Lock()


def _rodar(bruto, com_plaxis, con):
    try:
        r = fluxo.executar(bruto, com_plaxis, con, log=lambda s: ESTADO["log"].append(str(s)))
        v = r["v"]
        ESTADO["resultado"] = {"pasta": Path(r["pasta"]).name, "caminho": r["pasta"],
                               "quadro": verificar.quadro(entrada.normalizar(bruto), v) if v else None, "avisos": v["avisos"] if v else []}
    except Exception as e:  # noqa: BLE001
        ESTADO["erro"] = str(e)
        ESTADO["log"].append(traceback.format_exc())
    finally:
        ESTADO["rodando"] = False


def calcular(bruto):
    c = entrada.normalizar(bruto)
    r = calculo.calcular(c)
    svg, cotas = desenho.croqui(c)
    b = desenho.br
    calc = [[f"c'ref de {g['nome']}", b(g["c_ref"]) + " kPa",
             "valor informado" if g["informada"] else f"c + (Δσ3/2)·tan(45° + φ/2), com Δσ3 = {b(g['ds3'])} kPa vindo de Rt = {b(m["Rt"])} kN/m, εa = {b(g["ea"])} e d = {b(g['d'])} m"]
            for g, m in zip(c["gabioes"], c["materiais"])] if c["plaxis"]["modelo_gabiao"] == "Mohr-Coulomb" else []
    if calc:
        calc += [[f"Tensile strength de {g['nome']}", b(g["sigt"]) + " kPa", "valor informado" if g["sigt_informada"] else "mín(Rt/d; c'ref/tan φ): a tração que a tela dá ao bloco"] for g in c["gabioes"]]
    for m in c["camadas"]:
        calc.append([f"Rinter de {m['nome']}", b(m["Rinter"], 3), f"tan δ / tan φ' = tan {b(m['delta'], 1)}° / tan {b(m['phi'], 1)}°"])
        calc.append([f"ψ de {m['nome']}", b(m["psi"], 1) + "°", "valor informado" if m["psi_informado"] else "máx(φ' − 30°; 0), Bolton (1986)"])
    return {"croqui": svg, "cotas": cotas, "quadro": memoria.quadro(r), "ok": r["ok"], "secao": desenho.secao(c, r), "diagrama": desenho.diagrama(r),
            "modelo": DP.modelo(c, modelo.geometria(c)), "calculados": calc}


class TratadorPlaxis(Tratador):
    def do_GET(self):
        if not self._local():
            return self.send_error(403)
        u = urlparse(self.path)
        nome = "plaxis.html" if u.path == "/" else u.path[1:]
        if nome in ("plaxis.html", "app.js", "plaxis.js", "terrenos.js", "otimizador.js", "cotas.js", "estilo.css"):
            return self._enviar((INTERFACE / nome).read_bytes(), TIPOS[Path(nome).suffix])
        if u.path.startswith("/otimizador/"):
            return servico.get(self, u.path)
        if u.path == "/api/exemplos":
            return self._json([{"nome": p.stem, "caso": json.loads(p.read_text(encoding="utf-8"))} for p in sorted(EXEMPLOS.glob("*.json"))])
        if u.path == "/api/plaxis":
            return self._json({"campos": entrada.CAMPOS, "conexao": fluxo.CONEXAO})
        if u.path == "/api/estado":
            return self._json(ESTADO)
        if u.path == "/memoria":
            raiz = fluxo.RESULTADOS.resolve()
            arq = (raiz / parse_qs(u.query).get("pasta", [""])[0] / "memoria.html").resolve()
            if arq.is_relative_to(raiz) and arq.exists():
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
            if u == "/api/vista3d":
                return self._json({"svg": desenho.vista3d(C.normalizar(d["caso"]), float(d["yaw"]), float(d["pitch"]))})
            if u == "/api/abrir_plaxis":
                fluxo.abrir_plaxis(d.get("conexao") or {})
                return self._json({"ok": True})
            if u == "/api/rodar":
                entrada.normalizar(d["caso"])
                with TRAVA:
                    if ESTADO["rodando"]:
                        return self._json({"erro": "Já há um cálculo rodando."}, 409)
                    ESTADO.update(rodando=True, log=[], resultado=None, erro=None)
                threading.Thread(target=_rodar, args=(d["caso"], bool(d.get("plaxis")), d.get("conexao")), daemon=True).start()
                return self._json({"ok": True})
        except (ValueError, KeyError, TypeError, AttributeError, RuntimeError, OSError) as e:
            return self._json({"erro": str(e)}, 400)
        self.send_error(404)


class _Servidor(ThreadingHTTPServer):
    allow_reuse_address = False                          # no Windows, True deixaria dois programas na mesma porta


def servir(porta, abrir=True):
    for p in range(porta, porta + 20):
        try:
            srv = _Servidor(("127.0.0.1", p), TratadorPlaxis)
            break
        except OSError:
            continue
    else:
        raise SystemExit(f"Nenhuma porta livre entre {porta} e {porta + 19}.")
    url = f"http://127.0.0.1:{p}/"
    print(f"Muro de gabião · PLAXIS 2D: {url} (feche esta janela para encerrar)", flush=True)
    if abrir:
        webbrowser.open(url)
    srv.serve_forever()

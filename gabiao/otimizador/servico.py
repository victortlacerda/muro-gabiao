"""Rotas da aba do otimizador, iguais nos dois programas: /otimizador/campos, sugerir, buscar, estado, cancelar e relatorio."""
from __future__ import annotations

import threading
import traceback

from .. import caso as C
from . import busca, relatorio

VAZIO = {"rodando": False, "feito": 0, "total": 0, "etapa": "", "erro": None, "resultado": None}
ESTADO = dict(VAZIO)
TRAVA, PARAR = threading.Lock(), threading.Event()


def _rodar(bruto):
    def avisar(feito, total, etapa):
        ESTADO.update(feito=feito, total=total, etapa=etapa)
    try:
        r = busca.buscar(bruto, avisar, PARAR.is_set)
        for o in r["opcoes"]:
            o["desenho"] = relatorio.miniatura(bruto, o)
        r["atual"]["desenho"] = relatorio.miniatura(bruto, r["atual"])
        r["grafico"], r["avisos"], r["cobertura"] = relatorio.grafico(r), relatorio.avisos(r), relatorio.cobertura(r)
        ESTADO["resultado"] = r
    except (busca.Cancelado, ValueError) as e:
        ESTADO["erro"] = str(e)
    except Exception as e:  # noqa: BLE001
        traceback.print_exc()
        ESTADO["erro"] = f"O otimizador parou por um erro: {e}"
    finally:
        ESTADO["rodando"] = False


def get(tela, rota):
    if rota == "/otimizador/campos":
        return tela._json({"faixas": busca.FAIXAS, "campos": busca.CAMPOS, "porque": busca.PORQUE, "criterios": relatorio.CRITERIOS})
    if rota == "/otimizador/estado":
        return tela._json(ESTADO)
    if rota == "/otimizador/relatorio" and ESTADO["resultado"]:
        return tela._enviar(relatorio.gerar(ESTADO["resultado"]).encode("utf-8"), "text/html")
    return tela.send_error(404)


def post(tela, rota, d):
    if rota == "/otimizador/sugerir":
        c = C.normalizar(d["caso"])
        c["plaxis"] = d["caso"].get("plaxis") or {}
        return tela._json(busca.sugerir(c))
    if rota == "/otimizador/cancelar":
        PARAR.set()
        return tela._json({"ok": True})
    if rota == "/otimizador/buscar":
        c = C.normalizar(d["caso"])
        op = busca.ler(d["caso"].get("otimizador"), c)
        busca.gerar(round(sum(b["h"] for b in c["blocos"]), 6), op)      # erro de faixa aparece na hora
        with TRAVA:
            if ESTADO["rodando"]:
                return tela._json({"erro": "Já há uma busca rodando."}, 409)
            ESTADO.update(VAZIO, rodando=True)
            PARAR.clear()
        threading.Thread(target=_rodar, args=(d["caso"],), daemon=True).start()
        return tela._json({"ok": True})
    return tela.send_error(404)

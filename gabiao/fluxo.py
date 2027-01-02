"""Roda um caso: cálculo próprio, GEO5 (opcional), comparação e memória, tudo numa pasta de resultados/."""
from __future__ import annotations

import base64
import json
import re
import time
from pathlib import Path

from . import calculo, conferir, memoria
from . import caso as C

RAIZ = Path(__file__).resolve().parent.parent
RESULTADOS = RAIZ / "resultados"


def executar(bruto, com_geo5=True, pasta_exe=None, log=print):
    c = C.normalizar(bruto)
    r = calculo.calcular(c)
    from .plaxis import plano
    r["fundacao"]["reduzida"] = plano.fundacao_do_muro(bruto)
    limpo = re.sub(r"[^\w\-]+", "_", c["nome"]).strip("_")[:50] or "caso"
    dest = RESULTADOS / f"{time.strftime('%Y%m%d_%H%M%S')}_{limpo}"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "caso.json").write_text(json.dumps(bruto, ensure_ascii=False, indent=1), encoding="utf-8")
    geo = None
    if com_geo5:
        from .geo5 import gabion
        lido = gabion.rodar(c, dest / "geo5", pasta_exe=pasta_exe, log=log)
        geo = conferir.comparar(c, r, lido)
        geo["fotos"] = [(n, base64.b64encode(Path(a).read_bytes()).decode()) for n, a in lido["fotos"]]
        (dest / "conferencia.json").write_text(json.dumps({k: v for k, v in geo.items() if k != "fotos"},
                                                          ensure_ascii=False, indent=1), encoding="utf-8")
    html = dest / "memoria.html"
    html.write_text(memoria.gerar(c, r, geo), encoding="utf-8")
    log(f"Memória: {html}")
    return {"resultado": r, "geo": geo, "pasta": str(dest), "html": str(html)}

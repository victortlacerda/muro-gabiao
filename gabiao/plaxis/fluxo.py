"""Roda um caso no PLAXIS: cálculo analítico, modelo, leitura, verificações e memória, tudo numa pasta de resultados/."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from .. import calculo
from ..fluxo import RAIZ
from . import entrada, memoria, modelo, plano, verificar
from .api import ErroPlaxis, conectar, ler_senha

RESULTADOS = Path(os.environ.get("MURO_GABIAO_RESULTADOS") or RAIZ / "resultados")
PROGRAMA = r"C:\Program Files\Bentley\Plaxis2D\Plaxis2DXInput.exe"
PYTHON = r"C:\ProgramData\Seequent\PLAXIS Python Distribution V3\python\Lib\site-packages"
CONEXAO = {"porta": 10000, "exe": PROGRAMA, "python": PYTHON}


def _ligar(con):
    pasta = con.get("python") or PYTHON
    if Path(pasta).exists() and pasta not in sys.path:
        sys.path.append(pasta)
    try:
        porta = int(con.get("porta") or 10000)
    except (TypeError, ValueError):
        raise ErroPlaxis("A porta do PLAXIS tem de ser um número inteiro.") from None
    senha = ler_senha(con.get("senha"))
    try:
        s, g = conectar(porta, senha)
        s.connection.request_tokenizer(["point 0 0"])    # confere a senha; g.Phases daria erro sem projeto aberto
        ok = s.is_2d
    except ImportError:
        raise ErroPlaxis("Falta a biblioteca plxscripting: confira a pasta do Python do PLAXIS.") from None
    except Exception as e:  # noqa: BLE001
        raise ErroPlaxis(f"O PLAXIS não respondeu na porta {porta} ({type(e).__name__}). Abra o PLAXIS por este programa e confira a senha.") from e
    if not ok:
        raise ErroPlaxis(f"O programa na porta {porta} não é o PLAXIS 2D.")
    return s, g, senha


def abrir_plaxis(con):
    """Abre o PLAXIS Input com o servidor de scripts, fora da árvore deste programa (continua aberto se ele fechar)."""
    exe = Path(con.get("exe") or PROGRAMA)
    if not exe.exists():
        raise ValueError(f"Não achei o PLAXIS em {exe}")
    cmd = [str(exe), f"--AppServerPort={int(con.get('porta') or 10000)}", f"--AppServerPassword={ler_senha(con.get('senha'))}"]
    base = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    try:
        subprocess.Popen(cmd, creationflags=base | subprocess.CREATE_BREAKAWAY_FROM_JOB, close_fds=True)
    except OSError:
        subprocess.Popen(cmd, creationflags=base, close_fds=True)


def executar(bruto, com_plaxis=True, con=None, log=print):
    c = entrada.normalizar(bruto)
    r = calculo.calcular(c)
    geo = modelo.geometria(c)
    limpo = re.sub(r"[^\w\-]+", "_", c["nome"]).strip("_")[:50] or "caso"
    dest = RESULTADOS / f"{time.strftime('%Y%m%d_%H%M%S')}_{limpo}_plaxis"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "caso.json").write_text(json.dumps(bruto, ensure_ascii=False, indent=1), encoding="utf-8")
    info = lido = v = None
    if com_plaxis:
        from . import extrair
        log("Conectando no PLAXIS…")
        s, g, senha = _ligar(con or {})
        try:
            info = modelo.rodar(s, g, c, str(dest), log)
        except ErroPlaxis as e:
            pl = plano.calcular(c, geo)
            if not pl or pl["FS"] >= 1.05:
                raise
            raise ErroPlaxis(f"{e} A conta de apoio indica que o próprio gabião rompe: FS = {f"{pl['FS']:.2f}".replace('.', ',')} no plano inclinado que corta os blocos, "
                             "da face da frente às costas. Alargue os blocos de baixo ou use tela com Rt maior.") from e
        log(f"Fases calculadas em {info['tempo_s']:.0f} s. ΣMsf = {info['FS']}")
        lido = extrair.extrair(s, g, info, senha, str(dest), log)
        (dest / "resultados.json").write_text(json.dumps(lido, ensure_ascii=False, indent=1), encoding="utf-8")
        v = verificar.verificar(c, info, lido)
    html = dest / "memoria.html"
    html.write_text(memoria.gerar(c, r, geo, info, lido, v), encoding="utf-8")
    log(f"Memória: {html}")
    return {"pasta": str(dest), "html": str(html), "resultado": r, "info": info, "lido": lido, "v": v}

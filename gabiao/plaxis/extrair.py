"""Lê no PLAXIS 2D Output os deslocamentos da face, as tensões nos contatos, a curva ΣMsf e as imagens."""
from __future__ import annotations

import math
import os
import time
from pathlib import Path

from .api import conectar, nome_de, opcional, tentar, valor

IMAGENS = [("Utot", ("Utot",), "deslocamento total |u|"), ("Ux", ("Ux",), "deslocamento horizontal ux"),
           ("SigyyE", ("SigyyE", "EffSigyy"), "tensão vertical efetiva σ'yy")]


def _lista(x):
    x = valor(x)
    if isinstance(x, str):
        raise ValueError(f"o Output não devolveu números ({x[:60]!r})")
    return [float(valor(v)) for v in x]


def ultimo_passo(fase):
    """Pedida pela fase, a leitura devolve o passo que estiver carregado no Output, que pode não ser o último."""
    ps = list(fase.Steps)
    return ps[-1] if ps else fase


def _projetar(q, a, b):
    """(posição ao longo de a-b, distância à reta)."""
    L = math.dist(a, b)
    ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
    dx, dy = q[0] - a[0], q[1] - a[1]
    return dx * ux + dy * uy, abs(dx * uy - dy * ux)


def perfil_contato(pontos, a, b, tol=2e-3):
    """Pontos (x, y, σ'n, τ) do Output → [(s, σn compressão positiva, τ)] ordenado, com média nos nós repetidos."""
    L, grupos = math.dist(a, b), []
    for x, y, sn, tau in pontos:
        s, d = _projetar((x, y), a, b)
        if d <= tol and -tol <= s <= L + tol:
            grupos.append((s, -sn, tau))
    grupos.sort()
    out = []
    for s, sn, tau in grupos:
        if out and s - out[-1][0][0] < 1e-4:
            out[-1].append((s, sn, tau))
        else:
            out.append([(s, sn, tau)])
    return [tuple(sum(v[i] for v in g) / len(g) for i in range(3)) for g in out]


class Leitor:
    def __init__(self, g_o, log):
        self.g, self.log, self.R = g_o, log, g_o.ResultTypes

    def solo(self, fase, tipo):
        fase = ultimo_passo(fase)
        return _lista(self.g.getresults(fase, getattr(self.R.Soil, tipo), "node"))

    def interface(self, objs, fase):
        """Todos os nós de uma Interface na fase: [(x, y, σ'n, τ)]."""
        I, out, fase = self.R.Interface, [], ultimo_passo(fase)
        for o in objs:
            cols = [_lista(self.g.getresults(o, fase, getattr(I, t), "node"))
                    for t in ("X", "Y", "InterfaceEffectiveNormalStress", "InterfaceShearStress")]
            out += list(zip(*cols))
        return out

    def interfaces(self):
        """nome no Input → objetos no Output (o PLAXIS divide e renomeia: X_1 vira X_1_1, X_1_2)."""
        itens = []
        for col in ("Interfaces", "PositiveInterfaces"):
            try:
                itens = [(nome_de(i), i) for i in getattr(self.g, col)]
            except Exception:  # noqa: BLE001
                continue
            if itens:
                break
        return itens


def guardados(passos, pasta):
    """O PLAXIS lista todos os passos, mas só guarda alguns (arquivos data.NNN do projeto); nos outros a leitura falha."""
    tem = {int(q.suffix[1:]) for d in Path(pasta).glob("*.p2dxdat") for q in d.glob("data.*") if q.suffix[1:].isdigit()}
    return [s for s in passos if int(nome_de(s).rsplit("_", 1)[1]) in tem] if tem else passos


def curva_msf(leitor, fase, ponto, pasta, limite_s=90):
    """[(deslocamento total do topo em mm, ΣMsf)] por passo guardado. O fim da curva é lido primeiro: mostra se há patamar."""
    g, log, out = leitor.g, leitor.log, []
    passos = guardados(list(fase.Steps), pasta)
    t0, falhas, n = time.time(), 0, max(len(passos) - 6, 0)
    for i in [*range(len(passos) - 1, n - 1, -1), *range(0, n, 3), *range(1, n, 3), *range(2, n, 3)]:
        if falhas > 4 or time.time() - t0 > limite_s:
            log.append(f"curva ΣMsf interrompida com {len(out)} de {len(passos)} passos")
            break
        try:
            u = float(g.getsingleresult(passos[i], leitor.R.Soil.Utot, ponto))
            out.append((i, abs(u) * 1000, float(valor(tentar(log, "ΣMsf do passo", lambda: passos[i].Reached.SumMsf, lambda: passos[i].Info.SumMsf)))))
            falhas = 0
        except Exception:  # noqa: BLE001 - passo não guardado
            falhas += 1
    return [q[1:] for q in sorted(out)]


def extrair(s_i, g_i, info, senha, pasta, avisar=print):
    log, geo = [], info["geo"]
    out = {"FS": info["FS"], "face": [], "contatos": {}, "faltou": [], "prints": []}
    g_i.gotostages()
    avisar("Lendo os resultados no PLAXIS Output…")
    porta = int(valor(g_i.view(list(g_i.Phases)[-1])))
    _, g_o = conectar(porta, senha)
    ler = Leitor(g_o, log)
    fases = {str(valor(f.Identification)).split(" [")[0].strip(): f for f in g_o.Phases}
    nomes = [f["fase"] for f in info["fases"]]
    obras, seguranca = nomes[1:-1], nomes[-1]
    itens = ler.interfaces()

    def tenta(rot, fn):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001
            out["faltou"].append(f"{rot}: {type(e).__name__}: {str(e)[:200]}")
            return None
    # deslocamentos da face da frente, por fase
    for nome in obras:
        def face(nome=nome):
            f, d = fases[nome], []
            X, Y, UX, UY = (ler.solo(f, t) for t in ("X", "Y", "Ux", "Uy"))
            for b in geo["blocos"]:
                p, q = b[0], b[3]
                xa, xb = min(p[0], q[0]) - 2e-3, max(p[0], q[0]) + 2e-3
                for x, y, ux, uy in zip(X, Y, UX, UY):
                    if xa <= x <= xb and p[1] - 2e-3 <= y <= q[1] + 2e-3 and _projetar((x, y), p, q)[1] < 2e-3:
                        d.append((round(y, 4), ux * 1000, uy * 1000))
            return sorted(set(d))
        v = tenta(f"deslocamento da face, {nome}", face)
        if v:
            out["face"].append({"fase": nome, "pontos": v})
    # tensões nos contatos, no fim da obra
    fim = fases[obras[-1]]
    for i, (q, n) in enumerate(zip(geo["contatos"], info["nomes"]["contatos"])):
        def contato(q=q, n=n):
            objs = [o for nome, o in itens if any(nome == k or nome.startswith(k + "_") for k in n)]
            if not objs:
                raise RuntimeError(f"Interface {', '.join(n)} não encontrada no Output")
            r = perfil_contato(ler.interface(objs, fim), q["a"], q["b"])
            if len(r) < 2 or r[0][0] > 0.02 or r[-1][0] < math.dist(q["a"], q["b"]) - 0.02:
                raise RuntimeError(f"Interface {', '.join(n)}: os nós lidos não cobrem o contato inteiro")
            return r
        r = tenta(f"contato {i + 1} ({q['tipo']})", contato)
        if r:
            out["contatos"][str(i)] = r
    topo = geo["blocos"][-1]
    centro = (sum(p[0] for p in topo) / 4, sum(p[1] for p in topo) / 4)
    out["curva"] = tenta("curva ΣMsf", lambda: curva_msf(ler, fases[seguranca], centro, pasta)) or []
    out["prints"] = tenta("imagens do Output", lambda: imagens(ler, fases, nomes, pasta, log)) or []
    out["log_api"] = log
    return out


def escala(ler, plot, passo, rt):
    """Escala de cores com o mínimo e o máximo deste passo. A automática fica presa à de outra fase e a figura sai em branco ou toda azul."""
    v = _lista(tentar(ler.log, "valores do gráfico", lambda: ler.g.getresults(passo, rt, "node", True), lambda: ler.g.getresults(passo, rt, "node")))
    a, b = min(v), max(v)
    if a >= -1e-3 * b:                                   # grandeza de um sinal só: a escala parte de zero
        a = min(0.0, b)
    if b <= -1e-3 * a:
        b = 0.0
    if b > a:
        q = plot.LegendSettings
        q.Autoscale, q.MinValue, q.MaxValue = False, a, b


def imagens(ler, fases, nomes, pasta, log):
    """PNG do próprio Output: deslocamentos e tensões no fim da obra e o mecanismo na fase Safety."""
    plot = tentar(log, "gráfico do Output", lambda: ler.g.Plots[-1], lambda: list(ler.g.Plots)[0])
    pedidos = [(nomes[-2], *i) for i in IMAGENS]
    if len(nomes) > 4:                                   # uma etapa no meio da construção
        pedidos.insert(0, (nomes[(len(nomes) - 1) // 2], *IMAGENS[0]))
    pedidos.append((nomes[-1], "mecanismo", ("dUtot", "IncrementalUtot", "Utot"), "incremento de deslocamento |Δu| (superfície de ruptura)"))
    out = []
    for i, (fase, chave, tipos, rot) in enumerate(pedidos, 1):
        arq = os.path.join(pasta, f"plaxis_{i}_{chave}.png")

        def um():
            passo = ultimo_passo(fases[fase])
            tentar(log, "Phase", lambda: setattr(plot, "Phase", fases[fase]))
            opcional(log, "Step", lambda: setattr(plot, "Step", passo))
            rt = tentar(log, "ResultType", *[lambda t=t: getattr(ler.R.Soil, t) for t in tipos])
            tentar(log, "ResultType do gráfico", lambda: setattr(plot, "ResultType", rt))
            opcional(log, "escala de cores", lambda: escala(ler, plot, passo, rt))
            tentar(log, "export", lambda: plot.export(arq, 1600, 1000))
            if not os.path.exists(arq):
                raise RuntimeError("o Output não gravou a imagem")
            return True
        if opcional(log, f"imagem {fase}", um):
            out.append({"arquivo": arq, "legenda": f"Fase {fase}: {rot}"})
    return out

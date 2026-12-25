"""Figuras do programa do PLAXIS em SVG: o modelo (clusters, contatos e fases) e os gráficos dos resultados."""
from __future__ import annotations

import html

from ..desenho import CINZA, CORES, _poli, _svg, br

COR_CONTATO = {"base": "#b91c1c", "junta": "#1d4ed8", "costas": "#0f766e"}
SERIES = ["#1d4ed8", "#b91c1c", "#0f766e", "#7c3aed", "#d97706", "#0891b2", "#be185d", "#4d7c0f", "#475569", "#92400e"]


def modelo(c, geo):
    """O modelo como vai para o PLAXIS: contorno, clusters com o número da fase em que entram, Interfaces e Line load."""
    x0, y0, x1, y1 = geo["contorno"]
    W, m = 760, 46
    e = min((W - 2 * m) / (x1 - x0), 420 / (y1 - y0))
    W, topo = (x1 - x0) * e + 2 * m, m + (18 if geo["cargas"] else 0)
    alt = topo + (y1 - y0) * e + 28 + 18 * (len(c["camadas"]) + 2)

    def X(x):
        return m + (x - x0) * e

    def Y(y):
        return topo + (y1 - y) * e
    o = ['<defs><marker id="setaq" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0L10 5L0 10z" fill="#7c3aed"/></marker></defs>',
         f'<rect x="{X(x0):.1f}" y="{Y(y1):.1f}" width="{(x1 - x0) * e:.1f}" height="{(y1 - y0) * e:.1f}" fill="none" stroke="#6b7280" stroke-dasharray="5 4"/>']
    for r in geo["regioes"]:
        o.append(_poli(r["pts"], X, Y, CINZA if r["tipo"] == "bloco" else CORES[r["mat"] % len(CORES)], "#6b7280", .6))
    for r in geo["regioes"]:
        if r["tipo"] == "bloco" or r["fase"]:
            cx = sum(p[0] for p in r["pts"]) / len(r["pts"]) if r["tipo"] == "bloco" else max(p[0] for p in r["pts"]) - 1.2 * geo["H"] / 6 * (1 + r["mat"] % 2)
            cy = sum(p[1] for p in r["pts"]) / len(r["pts"]) if r["tipo"] == "bloco" else (min(p[1] for p in r["pts"]) + max(p[1] for p in r["pts"])) / 2
            o.append(f'<text x="{X(cx):.1f}" y="{Y(cy) + 4:.1f}" text-anchor="middle" font-size="10">F{r["fase"]:02d}</text>')
    for q in geo["contatos"]:
        o.append(f'<line x1="{X(q["a"][0]):.1f}" y1="{Y(q["a"][1]):.1f}" x2="{X(q["b"][0]):.1f}" y2="{Y(q["b"][1]):.1f}" stroke="{COR_CONTATO[q["tipo"]]}" stroke-width="2"/>')
    for a, b in geo["cargas"]:
        n = max(2, round((b[0] - a[0]) * e / 26))
        for k in range(n + 1):
            x, y = a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n
            o.append(f'<line x1="{X(x):.1f}" x2="{X(x):.1f}" y1="{Y(y) - 17:.1f}" y2="{Y(y) - 1:.1f}" stroke="#7c3aed" marker-end="url(#setaq)"/>')
    if geo["cargas"]:
        o.append(f'<text x="{X(x1):.1f}" y="{Y(geo["terreno"][-1][1]) - 22:.1f}" text-anchor="end" fill="#7c3aed">q = {br(c["q"])} kPa</text>')
    yb = Y(y0)
    o.append(f'<text x="{X(x0):.1f}" y="{yb + 14:.1f}">x = {br(x0)} m</text><text x="{X(x1):.1f}" y="{yb + 14:.1f}" text-anchor="end">x = {br(x1)} m</text>'
             f'<text x="{(X(x0) + X(x1)) / 2:.1f}" y="{yb + 14:.1f}" text-anchor="middle">y = {br(y0)} m (fundo); topo y = {br(y1)} m</text>')
    y = yb + 34
    for i, cm in enumerate(c["camadas"]):
        o.append(f'<rect x="{m}" y="{y - 10:.1f}" width="14" height="11" fill="{CORES[i % len(CORES)]}" stroke="#555"/><text x="{m + 20}" y="{y:.1f}">{html.escape(cm["nome"])}</text>')
        y += 18
    x = m
    for t, n in (("base", "Interface da base"), ("junta", "Interfaces das juntas"), ("costas", "Interfaces das costas")):
        o.append(f'<line x1="{x}" x2="{x + 18}" y1="{y - 4:.1f}" y2="{y - 4:.1f}" stroke="{COR_CONTATO[t]}" stroke-width="3"/><text x="{x + 23}" y="{y:.1f}">{n}</text>')
        x += 165
    o.append(f'<text x="{m}" y="{y + 18:.1f}">F01, F02…: fase em que o cluster é ativado; sem número: já existe na Initial phase.</text>')
    return _svg(W, alt, o)


def grafico(series, xrot, yrot, maximos=True, casas=1, W=560, Hh=360, xzero=True):
    """series: [(nome, [(x, y), ...])]. Legenda embaixo, fora das curvas; ponto e valor no maior |x| de cada curva.
    maximos = "y": no maior y; "fim": no último ponto."""
    xs, ys = [p[0] for _, s in series for p in s], [p[1] for _, s in series for p in s]
    a, b = min(xs + ([0] if xzero else [])), max(xs + ([0] if xzero else []))
    c, d = min(ys), max(ys)
    b, d = (b if b > a else a + 1), (d if d > c else c + 1)
    m, ml = 26, 62

    def X(x):
        return ml + (W - ml - 30) * (x - a) / (b - a)

    def Y(y):
        return m + (Hh - m - 44) * (d - y) / (d - c)
    o = []
    for k in range(6):
        x, y = a + (b - a) * k / 5, c + (d - c) * k / 5
        o.append(f'<path d="M{ml} {Y(y):.1f}H{W - 30}M{X(x):.1f} {m}V{Hh - 44}" stroke="#e5e7eb"/><text x="{ml - 6}" y="{Y(y) + 4:.1f}" text-anchor="end">{br(y)}</text>'
                 f'<text x="{X(x):.1f}" y="{Hh - 30}" text-anchor="middle">{br(x, casas)}</text>')
    o.append(f'<text x="{(ml + W - 30) / 2:.0f}" y="{Hh - 12}" text-anchor="middle">{xrot}</text><text x="4" y="14">{yrot}</text>')
    yl = Hh + 8
    for i, (nome, s) in enumerate(series):
        cor = SERIES[i % len(SERIES)]
        o.append('<polyline fill="none" stroke="' + cor + '" stroke-width="1.8" points="' + " ".join(f"{X(x):.1f},{Y(y):.1f}" for x, y in s) + '"/>')
        t = html.escape(nome)
        if maximos:
            p = s[-1] if maximos == "fim" else max(s, key=lambda q: q[1] if maximos == "y" else abs(q[0]))
            o.append(f'<circle cx="{X(p[0]):.1f}" cy="{Y(p[1]):.1f}" r="3.5" fill="{cor}"/>')
            t += (f": último passo {br(p[1], 3)}" if maximos == "fim" else f": máx. {br(p[1])} a {br(p[0])} m" if maximos == "y" else
                  f": máx. {br(p[0], casas)} em {br(p[1])} m")
        o.append(f'<line x1="{ml}" x2="{ml + 20}" y1="{yl - 4}" y2="{yl - 4}" stroke="{cor}" stroke-width="3"/><text x="{ml + 26}" y="{yl}">{t}</text>')
        yl += 16
    return _svg(W, yl, o)


def face(lido):
    return grafico([(f["fase"], [(ux, y) for y, ux, _ in f["pontos"]]) for f in lido["face"]], "ux (mm); negativo = para fora do terreno", "y (m)")


def curva(lido):
    return grafico([("topo do muro", lido["curva"])], "deslocamento total |u| (mm)", "ΣMsf", maximos="fim")


def tensao(perfil, titulo):
    """Tensão normal e atrito ao longo de um contato, da frente para trás."""
    s = [("tensão normal σ'n", [(q[0], q[1]) for q in perfil]), ("atrito |τ|", [(q[0], abs(q[2])) for q in perfil])]
    return grafico(s, f"{titulo}: distância da frente (m)", "kPa", maximos="y", casas=2)


def plano(c, geo, pl):
    """Croqui do plano inclinado crítico e das forças na parte que se move."""
    bl, ter = geo["blocos"], geo["terreno"]
    H = max(p[1] for b in bl for p in b) - min(p[1] for b in bl for p in b)
    x0, x1 = min(p[0] for b in bl for p in b) - 0.35 * H, max(p[0] for b in bl for p in b) + 0.5 * H
    lin = [p for p in ter if p[0] < x1]
    seg = next(((a, b) for a, b in zip(ter, ter[1:]) if a[0] <= x1 <= b[0]), None)
    if seg:
        a, b = seg
        lin.append((x1, a[1] + (b[1] - a[1]) * (x1 - a[0]) / (b[0] - a[0])))
    yt = max([p[1] for p in lin] + [p[1] for b in bl for p in b]) + 0.12 * H
    yb = min(p[1] for b in bl for p in b) - 0.12 * H
    e = min(560 / (x1 - x0), 400 / (yt - yb))
    m = 20

    def X(x):
        return m + (x - x0) * e

    def Y(y):
        return m + (yt - y) * e
    (ax, ay), (bx, by) = pl["a"], pl["b"]
    ys = next((p[1] + (q[1] - p[1]) * (bx - p[0]) / (q[0] - p[0]) for p, q in zip(lin, lin[1:]) if p[0] <= bx <= q[0] and q[0] > p[0]), lin[0][1])
    o = ['<defs>' + "".join(f'<marker id="pl{i}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0L10 5L0 10z" fill="{cor}"/></marker>'
                            for i, cor in enumerate(("#1d4ed8", "#0f766e"))) + '</defs>']
    o += [_poli(b, X, Y, CINZA, "#374151", 1) for b in bl]
    o.append('<polyline fill="none" stroke="#92400e" stroke-width="2" points="' + " ".join(f"{X(x):.1f},{Y(y):.1f}" for x, y in lin) + '"/>')
    o.append(f'<line x1="{X(bx):.1f}" y1="{Y(by):.1f}" x2="{X(bx):.1f}" y2="{Y(ys):.1f}" stroke="#6b7280" stroke-dasharray="5 4"/>')
    o.append(f'<line x1="{X(ax):.1f}" y1="{Y(ay):.1f}" x2="{X(bx):.1f}" y2="{Y(by):.1f}" stroke="#b91c1c" stroke-width="3"/>')
    ye, xw = by + (ys - by) / 3, (ax + bx) / 2
    o.append(f'<line x1="{X(bx) + 60:.1f}" y1="{Y(ye):.1f}" x2="{X(bx) + 2:.1f}" y2="{Y(ye):.1f}" stroke="#0f766e" stroke-width="2.5" marker-end="url(#pl1)"/>'
             f'<text x="{X(bx) + 66:.1f}" y="{Y(ye) + 4:.1f}" fill="#0f766e">E = {br(pl["P"], 1)} kN/m</text>')
    yw = (ay + by) / 2 + 0.12 * H
    o.append(f'<line x1="{X(xw):.1f}" y1="{Y(yw + 0.2 * H):.1f}" x2="{X(xw):.1f}" y2="{Y(yw):.1f}" stroke="#1d4ed8" stroke-width="2.5" marker-end="url(#pl0)"/>')
    y = Y(yb) + 16
    for cor, t in (("#b91c1c", f'plano crítico: α = {br(pl["alfa"], 1)}°, L = {br(pl["L"])} m'), ("#1d4ed8", f'peso da parte que se move, com a sobrecarga: W = {br(pl["W"], 1)} kN/m'),
                   ("#0f766e", "empuxo ativo E, na vertical do ponto de saída"), ("#92400e", "terreno atrás do muro")):
        o.append(f'<line x1="{m}" x2="{m + 20}" y1="{y - 4:.1f}" y2="{y - 4:.1f}" stroke="{cor}" stroke-width="3"/><text x="{m + 26}" y="{y:.1f}">{t}</text>')
        y += 16
    return _svg(2 * m + (x1 - x0) * e, y, o)

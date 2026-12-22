"""Desenhos em SVG: seção com o perfil de solo e as forças, diagrama de empuxo e vista 3D.

A mesma função serve à tela e à memória, então as duas mostram sempre o mesmo muro.
"""
from __future__ import annotations

import html
import math

from . import calculo as K
from . import terreno as T

CORES = ["#f2d98b", "#d9b38c", "#c9cfa0", "#e0b7a0", "#bcc9d6", "#d6c3e0"]
CINZA, TELA = "#c4c8ce", "#6b7280"


def br(v, n=2):
    if v is None or math.isinf(v):
        return "–" if v is None else "∞"
    s = f"{v:.{n}f}"
    if float(s) == 0:
        s = s.lstrip("-")
    return s.replace(".", ",")


def cena(c):
    """Polígonos do desenho em metros: blocos, solo por camada, linha do terreno."""
    g = K.geometria(c)
    topo, H = g[-1]["pts"][2], g[-1]["pts"][2][1] - g[0]["pts"][1][1]
    rel = T.relativos(c["terreno"])[0]
    x1 = max(g[0]["pts"][1][0] + 0.7 * H, topo[0] + (rel[-1][0] if rel else 0) + 0.3 * H)
    x0, yb = -0.5 * H, g[0]["pts"][1][1] - 0.35 * H
    ter = [topo] + [(x, y + topo[1]) for x, y in T.perfil(c["terreno"], topo[0], x1)]
    yf = min(c["D_frente"], g[-1]["pts"][3][1])
    frente = []                                         # contorno da face, de cima para baixo
    for b in reversed(g):
        frente += [b["pts"][3], b["pts"][0]]
    corte = None
    for p, q in zip(frente, frente[1:]):
        if (p[1] - yf) * (q[1] - yf) <= 0 and abs(p[1] - q[1]) > 1e-9:
            f = (p[1] - yf) / (p[1] - q[1])
            corte = ((p[0] + f * (q[0] - p[0]), yf), frente.index(q))
            break
    corte = corte or (frente[-1], len(frente) - 1)
    costas = [p for b in g for p in (b["pts"][1], b["pts"][2])]
    solo = ter + [(x1, yb), (x0, yb), (x0, yf), corte[0]] + frente[corte[1]:] + costas[:-1]
    faixas = []
    for i, (z0, z1, cm) in enumerate(K.camadas_z(c)):
        p = solo if i == 0 else K._cortar(solo, topo[1] - z0, True)
        p = K._cortar(p, topo[1] - z1, False)
        if len(p) >= 3:
            faixas.append((cm["nome"], CORES[i % len(CORES)], p))
    return {"g": g, "H": H, "topo": topo, "ter": ter, "frente": [(x0, yf), corte[0]], "faixas": faixas,
            "x0": x0, "x1": x1, "yb": yb, "yt": max(y for _, y in ter)}


def _poli(pts, X, Y, fill, stroke="none", lw=1, extra=""):
    s = " ".join(f"{X(x):.1f},{Y(y):.1f}" for x, y in pts)
    return f'<polygon points="{s}" fill="{fill}" stroke="{stroke}" stroke-width="{lw}" stroke-linejoin="round" {extra}/>'


def _svg(W, H, corpo):
    return (f'<svg viewBox="0 0 {W:.0f} {H:.0f}" width="100%" style="max-width:{W:.0f}px" xmlns="http://www.w3.org/2000/svg" '
            f'font-family="Arial, sans-serif" font-size="11">{"".join(corpo)}</svg>')


VERDE = "#1b8a2e"
TRECHOS = {   # terreno: cotas de cada trecho depois da crista (rampa: ângulo e altura; horizontal: comprimento)
    T.INCLINADO: [("omega", None)], T.INCL_HORIZ: [("omega", "h_omega")], T.DESCENDO: [("omega", "h_omega")],
    T.HORIZ_INCL: ["terreno_a", ("omega", "h_omega")],
    T.BERMA: [("omega", "h_omega"), "berma_b", ("omega2", "h_omega2")]}
ROTULO = {"omega": "ω =", "omega2": "ω2 =", "h_omega": "h =", "h_omega2": "h2 =", "terreno_a": "a =", "berma_b": "b ="}


def _cotas(c, s, X, Y, o):
    """Traços de cota (em o) e lista das cotas editáveis: campo do formulário e posição no desenho."""
    q = []

    def linha(x1, y1, x2, y2):
        o.append(f'<path d="M{x1:.1f} {y1:.1f}L{x2:.1f} {y2:.1f}' + "".join(
            f'M{x - 4:.1f} {y + 4:.1f}l8 -8' for x, y in ((x1, y1), (x2, y2))) + f'" stroke="{VERDE}" fill="none"/>')

    def cota(campo, x, y, rot, un="m", alinha=""):
        q.append({"campo": campo, "x": round(x, 1), "y": round(y, 1), "rot": rot, "un": un, "alinha": alinha})
    xf = X(min(p[0] for b in s["g"] for p in b["pts"]))
    for i, b in enumerate(s["g"]):
        fe, te, tt, ft = b["pts"]                       # frente-base, costas-base, costas-topo, frente-topo
        ym = (Y(fe[1]) + Y(ft[1])) / 2
        linha(xf - 84, Y(fe[1]), xf - 84, Y(ft[1]))
        cota(f"blocos_{i}_h", xf - 90, ym, "h =", alinha="dir")
        cota(f"blocos_{i}_b", max(X(te[0]), X(tt[0])) + 5, ym, "b =", alinha="esq")
        if i:
            cota(f"blocos_{i}_a", min(X(fe[0]), X(ft[0])) - 5, ym, "a =", alinha="dir")
    p0, p1 = s["g"][0]["pts"][:2]
    cota("inclinacao", X((p0[0] + p1[0]) / 2), Y(min(p0[1], p1[1])) + 13, "α =", "°")
    cota("D_frente", X(s["frente"][1][0]) - 5, Y(s["frente"][0][1]) + 11, "D =", alinha="dir")
    if c["q"]:
        cota("q", X(s["x1"]), Y(s["ter"][-1][1]) - 30, "q =", "kPa", "dir")
    for t, a, b in zip(TRECHOS.get(c["terreno"]["terreno_tipo"], []), s["ter"], s["ter"][1:]):
        xm, ym = (X(a[0]) + X(b[0])) / 2, (Y(a[1]) + Y(b[1])) / 2
        if isinstance(t, str):
            linha(X(a[0]), Y(a[1]) - 26, X(b[0]), Y(a[1]) - 26)
            cota("terreno_" + t, xm, Y(a[1]) - 37, ROTULO[t])
            continue
        cota("terreno_" + t[0], xm + 4, ym + 14, ROTULO[t[0]], "°", "esq")
        if t[1]:
            linha(X(b[0]) + 14, Y(a[1]), X(b[0]) + 14, Y(b[1]))
            cota("terreno_" + t[1], X(b[0]) + 18, ym, ROTULO[t[1]], alinha="esq")
    for i, (z0, z1, _) in enumerate(K.camadas_z(c)[:-1]):
        ya, yb = s["topo"][1] - z0, max(s["topo"][1] - z1, s["yb"])
        if ya > yb:
            linha(X(s["x1"]) - 10, Y(ya), X(s["x1"]) - 10, Y(yb))
            cota(f"camadas_{i}_espessura", X(s["x1"]) - 16, (Y(ya) + Y(yb)) / 2, "", alinha="dir")
    return q


def croqui(c):
    """Seção com as cotas editáveis: (svg, cotas)."""
    return secao(c, cotas=True)


def secao(c, r=None, cotas=False):
    s = cena(c)
    W, m = 640, 34
    e = min((W - 2 * m) / (s["x1"] - s["x0"]), 420 / (s["yt"] - s["yb"]))
    Hh = (s["yt"] - s["yb"]) * e + 2 * m + (22 if c["q"] else 0) + 20 * len(s["faixas"])

    def X(x):
        return m + (x - s["x0"]) * e
    topo_px = m + (22 if c["q"] else 0)

    def Y(y):
        return topo_px + (s["yt"] - y) * e
    o = ['<defs><pattern id="tela" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
         f'<rect width="8" height="8" fill="{CINZA}"/><path d="M0 0H8M0 0V8" stroke="{TELA}" stroke-width=".7"/></pattern>'
         '<marker id="seta" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
         '<path d="M0 0L10 5L0 10z" fill="context-stroke"/></marker></defs>']
    for _, cor, p in s["faixas"]:
        o.append(_poli(p, X, Y, cor))
    for l in (s["ter"], s["frente"]):
        o.append('<polyline fill="none" stroke="#b91c1c" stroke-width="2" points="'
                 + " ".join(f"{X(x):.1f},{Y(y):.1f}" for x, y in l) + '"/>')
    for i, b in enumerate(s["g"], 1):
        o.append(_poli(b["pts"], X, Y, "url(#tela)", "#1f2937", 1.4))
        x, y = b["cg"]
        o.append(f'<circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="9" fill="#fff" stroke="#1f2937"/>'
                 f'<text x="{X(x):.1f}" y="{Y(y) + 4:.1f}" text-anchor="middle">{i}</text>')
    if c["q"]:
        for k in range(13):
            x = s["topo"][0] + (s["x1"] - s["topo"][0]) * k / 12
            y = next((a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0]) for a, b in zip(s["ter"], s["ter"][1:])
                      if b[0] > a[0] and a[0] - 1e-9 <= x <= b[0] + 1e-6), s["ter"][-1][1])
            o.append(f'<line x1="{X(x):.1f}" x2="{X(x):.1f}" y1="{Y(y) - 20:.1f}" y2="{Y(y) - 2:.1f}" stroke="#7c3aed" marker-end="url(#seta)"/>')
        if not cotas:
            o.append(f'<text x="{X(s["x1"]):.1f}" y="{Y(s["ter"][-1][1]) - 24:.1f}" text-anchor="end" fill="#7c3aed">q = {br(c["q"])} kPa</text>')
    xh = X(min(p[0] for b in s["g"] for p in b["pts"])) - (150 if cotas else 16)
    y1, y2 = Y(s["topo"][1]), Y(s["g"][0]["pts"][1][1])
    o.append(f'<path d="M{xh:.1f} {y1:.1f}V{y2:.1f}M{xh - 4:.1f} {y1:.1f}h8M{xh - 4:.1f} {y2:.1f}h8" stroke="#111"/>'
             + (f'<text x="{xh - 4:.1f}" y="{y1 - 8:.1f}">' if cotas else
                f'<text x="{xh - 6:.1f}" y="{(y1 + y2) / 2:.1f}" text-anchor="end">') + f'H = {br(s["H"])} m</text>')
    if r:
        em = r["empuxo"]
        o.append(f'<line x1="{X(em["topo"][0]):.1f}" y1="{Y(em["topo"][1]):.1f}" x2="{X(em["pe"][0]):.1f}" y2="{Y(em["pe"][1]):.1f}" '
                 'stroke="#0f766e" stroke-width="1.6" stroke-dasharray="6 4"/>')
        fm = max(math.hypot(f["Fh"], f["Fv"]) for f in r["forcas"])
        for f in r["forcas"]:
            L = max(70 * math.hypot(f["Fh"], f["Fv"]) / fm, 16)
            n = math.hypot(f["Fh"], f["Fv"])
            dx, dy = -f["Fh"] / n * L, f["Fv"] / n * L
            cor = "#1d4ed8" if "Peso" in f["nome"] else "#0f766e" if "ativo" in f["nome"] else "#7c3aed"
            o.append(f'<line x1="{X(f["x"]) - dx:.1f}" y1="{Y(f["y"]) - dy:.1f}" x2="{X(f["x"]):.1f}" y2="{Y(f["y"]):.1f}" '
                     f'stroke="{cor}" stroke-width="2.4" marker-end="url(#seta)"/><text x="{X(f["x"]) - dx + 4:.1f}" '
                     f'y="{Y(f["y"]) - dy - 3:.1f}" fill="{cor}" font-weight="bold">{br(n, 1)} kN/m</text>')
    y = Y(s["yb"]) + 16
    for nome, cor, _ in s["faixas"]:
        o.append(f'<rect x="{m}" y="{y - 10:.1f}" width="14" height="11" fill="{cor}" stroke="#555"/><text x="{m + 20}" y="{y:.1f}">{html.escape(nome)}</text>')
        y += 18
    if cotas:
        q = _cotas(c, s, X, Y, o)
        return _svg(W, Hh, o), q
    return _svg(W, Hh, o)


def diagrama(r):
    """Tensão no dorso × profundidade: solo e total com a sobrecarga; máximo marcado com valor e z."""
    tr, H = r["empuxo"]["trechos"], r["empuxo"]["H"]
    W, Hh, m = 420, 330, 48
    mx = max((v, z) for t in tr for v, z in ((t["t0"], t["z0"]), (t["t1"], t["z1"])))
    smax = mx[0] or 1

    def X(s):
        return m + (W - m - 90) * s / smax

    def Y(z):
        return 30 + (Hh - 70) * z / H
    o = []
    for k in range(6):
        z, v = H * k / 5, smax * k / 5
        o.append(f'<line x1="{m}" x2="{W - 90}" y1="{Y(z):.1f}" y2="{Y(z):.1f}" stroke="#e5e7eb"/>'
                 f'<text x="{m - 5}" y="{Y(z) + 4:.1f}" text-anchor="end">{br(z)}</text>'
                 f'<text x="{X(v):.1f}" y="22" text-anchor="middle">{br(v, 1)}</text>')
    for a, b, cor in (("t0", "t1", "#7c3aed"), ("s0", "s1", "#0f766e")):
        p = " ".join(f"{X(t[a]):.1f},{Y(t['z0']):.1f} {X(t[b]):.1f},{Y(t['z1']):.1f}" for t in tr)
        o.append(f'<polygon points="{X(0):.1f},{Y(0):.1f} {p} {X(0):.1f},{Y(H):.1f}" fill="{cor}" fill-opacity=".15" stroke="{cor}" stroke-width="1.8"/>')
    o.append(f'<circle cx="{X(mx[0]):.1f}" cy="{Y(mx[1]):.1f}" r="4" fill="#b91c1c"/><text x="{X(mx[0]) + 7:.1f}" y="{Y(mx[1]) - 4:.1f}" '
             f'fill="#b91c1c">{br(mx[0], 1)} kPa</text><text x="{X(mx[0]) + 7:.1f}" y="{Y(mx[1]) + 9:.1f}" fill="#b91c1c">z = {br(mx[1])} m</text>')
    o.append(f'<text x="{m}" y="10">σa (kPa)</text><text x="4" y="{Hh - 26}">z (m)</text>'
             f'<rect x="{m}" y="{Hh - 16}" width="12" height="10" fill="#0f766e"/><text x="{m + 16}" y="{Hh - 7}">solo</text>'
             f'<rect x="{m + 70}" y="{Hh - 16}" width="12" height="10" fill="#7c3aed"/><text x="{m + 86}" y="{Hh - 7}">solo + sobrecarga</text>')
    return _svg(W, Hh, o)


def vista3d(c, yaw=-38, pitch=24):
    """Muro e terreno extrudados. A câmera fica sempre do lado da frente do muro, o que permite pintar de trás para a
    frente sem erro: terreno de trás, blocos de baixo para cima, terreno da frente e, por fim, o corte."""
    s = cena(c)
    yaw = math.radians(max(-80, min(80, yaw)) or 1e-3)
    pitch = math.radians(max(3, min(80, pitch)))
    Z = max(1.1 * s["H"], 3)
    zc = 0 if yaw > 0 else Z                             # face do corte voltada para a câmera
    cy, sy, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)

    def P(x, y, z):
        fundo = x * cy + z * sy
        return (-x * sy + z * cy, y * cp + fundo * sp)
    faces = []

    def quad(a, b, cor, linha="#4b5563", lw=.7):
        faces.append(([P(*a, 0), P(*b, 0), P(*b, Z), P(*a, Z)], cor, linha, lw))

    def visivel(a, b, fora):
        """Face extrudada a-b, com normal externa `fora` (nx, ny), vista pela câmera."""
        return -fora[0] * cy * cp + fora[1] * sp > 1e-9
    ter = s["ter"]
    for a, b in reversed(list(zip(ter, ter[1:]))):
        if visivel(a, b, (-(b[1] - a[1]), b[0] - a[0])):
            quad(a, b, "#e7cf7a", "#b91c1c", 1.2)
    n = max(round(Z / 2), 1)
    for b in s["g"]:
        p = b["pts"]
        for u, v, cor in ((p[3], p[2], "#d8dbe0"), (p[0], p[3], "#aab0b8")):
            if not visivel(u, v, (-(v[1] - u[1]), v[0] - u[0])):
                continue
            quad(u, v, cor, "#1f2937", 1.1)
            for k in range(1, 4 * n):                    # tela e divisões das caixas
                z = Z * k / (4 * n)
                faces.append(([P(*u, z), P(*v, z)], None, "#1f2937" if k % 4 == 0 else TELA, 1 if k % 4 == 0 else .4))
            for k in range(1, 4):
                q = (u[0] + (v[0] - u[0]) * k / 4, u[1] + (v[1] - u[1]) * k / 4)
                faces.append(([P(*q, 0), P(*q, Z)], None, TELA, .4))
    quad(*s["frente"], "#e7cf7a", "#b91c1c", 1.2)
    yf = s["frente"][0][1]
    for z0, z1, cor in ((a, b, cor) for (a, b, _), cor in zip(K.camadas_z(c), CORES * 9)):
        a, b = min(s["topo"][1] - z0 if z0 else yf, yf), max(s["topo"][1] - z1, s["yb"])
        if a > b:
            quad((s["x0"], b), (s["x0"], a), cor, "#7a6a4a", .5)
    for _, cor, p in s["faixas"]:
        faces.append(([P(x, y, zc) for x, y in p], cor, "none", 0))
    for b in s["g"]:
        faces.append(([P(x, y, zc) for x, y in b["pts"]], "#8d949e", "#1f2937", 1.1))
    xs, ys = [q[0] for f in faces for q in f[0]], [q[1] for f in faces for q in f[0]]
    W, Hh, m = 560, 380, 12
    e = min((W - 2 * m) / (max(xs) - min(xs)), (Hh - 2 * m) / (max(ys) - min(ys)))
    ox, oy = (W - e * (max(xs) + min(xs))) / 2, (Hh + e * (max(ys) + min(ys))) / 2
    o = []
    for pts, cor, linha, lw in faces:
        t = " ".join(f"{ox + e * x:.1f},{oy - e * y:.1f}" for x, y in pts)
        o.append(f'<polyline points="{t}" stroke="{linha}" stroke-width="{lw}"/>' if cor is None else
                 f'<polygon points="{t}" fill="{cor}" stroke="{linha}" stroke-width="{lw}" stroke-linejoin="round"/>')
    return _svg(W, Hh, o)

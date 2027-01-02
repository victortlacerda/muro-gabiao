"""Conferências independentes do ΣMsf: plano dos gabiões (calcular), capacidade de carga da fundação (fundacao), juntas (juntas) e talude atrás do muro (talude).

Plano inclinado que corta os gabiões, por equilíbrio limite.

O plano sai da face da frente e chega às costas do muro. Acima dele andam os blocos, o reaterro sobre os degraus e a sobrecarga até a
vertical do ponto de saída; nessa vertical age o empuxo ativo horizontal, achado por cunhas de tentativa. O FS divide c e tan φ, como a
fase Safety. Com ψ < φ, c e tan φ são multiplicados pelo fator de Davis (1968): cos ψ · cos φ / (1 − sen φ · sen ψ).
"""
from __future__ import annotations

import math

import numpy as np
from shapely.geometry import LineString, Polygon, box

from .. import calculo as K


def davis(phi, psi):
    """(fator, tan φ reduzida), ângulos em graus."""
    f, s = math.radians(phi), math.radians(min(psi, phi))
    k = math.cos(s) * math.cos(f) / (1 - math.sin(f) * math.sin(s))
    return k, k * math.tan(f)


def _areas(regs, corte):
    return sum(p.intersection(corte).area * m for p, m, *_ in regs if p.intersects(corte))


def calcular(c, geo, n=24):
    """Menor FS: {"FS", "a", "b", "alfa", "W", "P", "N", "T", "c", "tan", "L"} ou None (gabião elástico não rompe)."""
    p = c["plaxis"]
    if p["modelo_gabiao"] != "Mohr-Coulomb":
        return None
    ff = geo["fases"].index("terra na frente do muro") + 1 if "terra na frente do muro" in geo["fases"] else -1
    gab, solos = [], []
    for r in geo["regioes"]:
        q = Polygon(r["pts"])
        if r["tipo"] == "bloco":
            m = c["materiais"][r["mat"]]
            k, t = davis(m["phi"], p["psi_gabiao"])
            gab.append((q, m["gamma"], k * c["gabioes"][r["mat"]]["c_ref"], t))
        elif r["fase"] not in (0, ff):
            m = c["camadas"][r["mat"]]
            k, t = davis(m["phi"], m["psi"])
            solos.append((q, m["gamma"], k * m["c_modelo"], t))
    bl = geo["blocos"]
    frente = LineString([q for b in bl for q in (b[0], b[3])])
    costas = LineString([q for b in bl for q in (b[1], b[2])])
    yt = geo["contorno"][3] + 1
    ts = np.radians(np.arange(26, 82, 2.0))

    def sobrecarga(xa, xb):
        return c["q"] * sum(max(min(b[0], xb) - max(a[0], xa), 0) for a, b in geo["cargas"])

    def empuxo(b):
        """Cunhas a partir de b: colunas W, c·L e L·tan φ para cada ângulo."""
        out = []
        for t in ts:
            L = (yt - b.y) / math.sin(t)
            f = (b.x + L * math.cos(t), yt)
            cunha = Polygon([(b.x, b.y), f, (b.x, yt)])
            raio = LineString([(b.x, b.y), f])
            ls = [(raio.intersection(q).length, cc, tt) for q, _, cc, tt in solos if q.intersects(raio)]
            comp = sum(x[0] for x in ls)
            if comp < 1e-3:
                continue
            out.append((t, _areas(solos, cunha) + sobrecarga(b.x, b.x + comp * math.cos(t)), sum(x[0] * x[1] for x in ls), sum(x[0] * x[2] for x in ls) / comp))
        return np.array(out)

    def ativo(cu, F):
        if not len(cu):
            return 0.0
        t, W, cL, tg = cu.T
        f = np.arctan(tg / F)
        return max(0.0, float(((W * np.sin(t - f) - cL / F * np.cos(f)) / np.cos(t - f)).max()))
    pb = [costas.interpolate(j / (2 * n), normalized=True) for j in range(2 * n + 1)]
    pb = [(b, empuxo(b)) for b in pb if b.y < bl[-1][2][1] - 0.2]
    melhor = None
    for i in range(n):
        a = frente.interpolate(i / n, normalized=True)
        for b, cu in pb:
            dx, dy = b.x - a.x, b.y - a.y
            if dx < 0.2 or dy < 0.05 * dx:               # as juntas são verificadas à parte
                continue
            seg = LineString([a, b])
            ls = [(seg.intersection(q).length, cc, tt) for q, _, cc, tt in gab if q.intersects(seg)]
            lb = sum(x[0] for x in ls)
            if lb < 0.95 * seg.length:                   # o plano tem de correr dentro dos gabiões
                continue
            corte = Polygon([(a.x, a.y), (b.x, b.y), (b.x, yt), (a.x - 50, yt), (a.x - 50, a.y)])
            W = _areas(gab, corte) + _areas(solos, corte.intersection(box(a.x, geo["contorno"][1], b.x, yt))) + sobrecarga(-1e9, b.x)
            cL, tg, al = sum(x[0] * x[1] for x in ls), sum(x[0] * x[2] for x in ls) / lb, math.atan2(dy, dx)
            lo, hi = 0.05, 20.0

            def sobra(F):
                P = ativo(cu, F)
                N, T = W * math.cos(al) - P * math.sin(al), W * math.sin(al) + P * math.cos(al)
                return (max(N, 0) * tg + cL) / F - T, P, N, T
            if melhor and sobra(melhor["FS"])[0] >= 0:
                continue
            for _ in range(40):
                F = (lo + hi) / 2
                lo, hi = (F, hi) if sobra(F)[0] > 0 else (lo, F)
            _, P, N, T = sobra(lo)
            melhor = {"FS": lo, "a": (a.x, a.y), "b": (b.x, b.y), "alfa": math.degrees(al), "W": W, "P": P, "N": N, "T": T, "cL": cL, "tan": tg, "L": lb}
    return melhor


def fundacao_do_muro(bruto):
    """FS da ruptura do solo sob a base com c e tan φ divididos pelo mesmo fator, para a tela e a memória do cálculo
    manual: a mesma conta do otimizador. None quando a conta não se aplica ao caso."""
    from ..otimizador import busca
    try:
        f = fundacao(*busca._para_reduzida(bruto))
    except Exception:          # noqa: BLE001  (caso que o modelo do PLAXIS não monta: fica só a verificação com R)
        return None
    if not f:
        return None
    return {"FS": f["FS"], "req": next(p for k, _, _, p, _ in busca.CAMPOS if k == "FS_red"), "qu": f.get("qu"),
            "Bl": f.get("Bl"), "solo": f.get("solo")}


def fundacao(c, geo):
    """FS que divide c e tan φ (com o fator de Davis) até a base romper o solo de fundação: EN 1997-1, anexo D, com carga inclinada e excêntrica.

    O empuxo ativo age na vertical do pé de trás, com o atrito δ da primeira camada. A terra da frente não conta."""
    s = K.solo_da_base(c, geo["H"])
    k, t = davis(s["phi"], s["psi"])
    cb, gb = k * s["c_modelo"], s["gamma"]
    ff = geo["fases"].index("terra na frente do muro") + 1 if "terra na frente do muro" in geo["fases"] else -1
    b0 = geo["blocos"][0]
    (ax, ay), (bx, by) = b0[0], b0[1]
    B, al, xb, yt = math.dist(b0[0], b0[1]), math.atan2(by - ay, bx - ax), max(q[0] for q in b0), geo["contorno"][3] + 1
    solos, W, Mw = [], 0.0, 0.0
    for r in geo["regioes"]:
        q = Polygon(r["pts"])
        if r["tipo"] == "bloco":
            peso, parte = c["materiais"][r["mat"]]["gamma"], q
        elif r["fase"] in (0, ff):
            continue
        else:
            m = c["camadas"][r["mat"]]
            kk, tt = davis(m["phi"], m["psi"])
            solos.append((q, m["gamma"], kk * m["c_modelo"], tt))
            peso, parte = m["gamma"], q.intersection(box(ax, by, xb, yt))
        if parte.area > 1e-9:
            W, Mw = W + parte.area * peso, Mw + parte.area * peso * (parte.centroid.x - ax)
    for a, b in geo["cargas"]:
        x1, x2 = max(a[0], ax), min(b[0], xb)
        if x2 > x1:
            W, Mw = W + c["q"] * (x2 - x1), Mw + c["q"] * (x2 - x1) * ((x1 + x2) / 2 - ax)
    ys, cunhas = np.linspace(by, geo["terreno"][0][1], 9)[:-1], []
    for y in ys:                                          # empuxo acumulado em várias profundidades: dá o braço
        cu = []
        for th in np.radians(np.arange(26, 82, 3.0)):
            f = (xb + (yt - y) / math.tan(th), yt)
            cunha, raio = Polygon([(xb, y), f, (xb, yt)]), LineString([(xb, y), f])
            ls = [(raio.intersection(q).length, cc, tt) for q, _, cc, tt in solos if q.intersects(raio)]
            comp = sum(x[0] for x in ls)
            if comp > 1e-6:
                w = _areas(solos, cunha) + c["q"] * sum(max(min(b[0], xb + comp * math.cos(th)) - max(a[0], xb), 0) for a, b in geo["cargas"])
                cu.append((th, w, sum(x[0] * x[1] for x in ls), sum(x[0] * x[2] for x in ls) / comp))
        cunhas.append(np.array(cu))
    dlt = davis(c["camadas"][0]["delta"], 0)[1]

    def estado(F):
        dl, Ps = math.atan(dlt / F), []
        for cu in cunhas:
            if not len(cu):
                Ps.append(0.0)
                continue
            th, w, cl, tg = cu.T
            f = np.arctan(tg / F)
            Ps.append(max(0.0, float(((w * np.sin(th - f) - cl / F * np.cos(f)) / np.cos(th - f - dl)).max())))
        P, yy, PP = Ps[0], [*ys, geo["terreno"][0][1]], [*Ps, 0.0]
        M = sum((PP[i] - PP[i + 1]) * ((yy[i] + yy[i + 1]) / 2 - ay) for i in range(len(Ps)))
        V, H = W + P * math.sin(dl), P * math.cos(dl)
        N, T = V * math.cos(al) - H * math.sin(al), V * math.sin(al) + H * math.cos(al)
        xr = (Mw + P * math.sin(dl) * (xb - ax) - M * math.cos(dl)) / N
        Bl = min(2 * xr, 2 * (B - xr))
        if Bl <= 0:
            return {"sobra": -1.0}
        tp, cc = max(t / F, 1e-4), cb / F
        f = math.atan(tp)
        Nq = math.exp(math.pi * tp) * math.tan(math.pi / 4 + f / 2) ** 2
        Nc, Ng = (Nq - 1) / tp, 2 * (Nq - 1) * tp
        r = max(0.0, 1 - T / (N + Bl * cc / tp))
        bq = (1 - abs(al) * tp) ** 2
        ic, bc = r ** 2 - (1 - r ** 2) / (Nc * tp), bq - (1 - bq) / (Nc * tp)
        qu = cc * Nc * ic * bc + 0.5 * gb * Bl * Ng * r ** 3 * bq
        return {"sobra": qu * Bl - N, "N": N, "T": T, "E": P, "W": W, "B": B, "e": B / 2 - xr, "Bl": Bl, "qu": qu, "Nc": Nc, "Ng": Ng,
                "ic": ic, "ig": r ** 3, "bc": bc, "bg": bq, "c": cc, "phi": math.degrees(f), "gamma": gb}
    lo, hi = 0.05, 20.0
    for _ in range(40):
        F = (lo + hi) / 2
        lo, hi = (F, hi) if estado(F)["sobra"] > 0 else (lo, F)
    e = estado(lo)
    return {"FS": lo, "solo": s["nome"], **e} if "N" in e else None


def juntas(c, geo):
    """Deslizamento em cada junta com o FS que divide c e tan φ, como na fase Safety: [{"junta", "FS", "N", "T", "E"}].

    O empuxo ativo age na vertical do ponto mais atrás da parte de cima, com o atrito δ da primeira camada; ψ = 0 na junta."""
    bl, yt = geo["blocos"], geo["contorno"][3] + 1
    ff = geo["fases"].index("terra na frente do muro") + 1 if "terra na frente do muro" in geo["fases"] else -1
    solos = []
    for r in geo["regioes"]:
        if r["tipo"] != "bloco" and r["fase"] not in (0, ff):
            m = c["camadas"][r["mat"]]
            k, t = davis(m["phi"], m["psi"])
            solos.append((Polygon(r["pts"]), m["gamma"], k * m["c_modelo"], t))
    dlt, out = davis(c["camadas"][0]["delta"], 0)[1], []
    for k in range(1, len(bl)):
        (ax, ay), (bx, by) = bl[k][0], bl[k][1]
        al, L, xb = math.atan2(by - ay, bx - ax), math.dist(bl[k][0], bl[k][1]), max(q[0] for b in bl[k:] for q in b)
        phi = c["gabioes"][c["blocos"][k - 1]["material"] - 1]["phi_junta"]
        kj, tj = davis(phi, 0)
        cj = kj * c["plaxis"]["c_junta"]
        W = sum(Polygon(b).area * c["materiais"][z["material"] - 1]["gamma"] for b, z in zip(bl[k:], c["blocos"][k:]))
        W += _areas(solos, box(ax, by, xb, yt)) + c["q"] * sum(max(min(b[0], xb) - max(a[0], ax), 0) for a, b in geo["cargas"])
        cu = []
        for th in np.radians(np.arange(20, 84, 2.0)):
            f = (xb + (yt - by) / math.tan(th), yt)
            cunha, raio = Polygon([(xb, by), f, (xb, yt)]), LineString([(xb, by), f])
            ls = [(raio.intersection(q).length, cc, tt) for q, _, cc, tt in solos if q.intersects(raio)]
            comp = sum(x[0] for x in ls)
            if comp > 1e-6:
                w = _areas(solos, cunha) + c["q"] * sum(max(min(b[0], xb + comp * math.cos(th)) - max(a[0], xb), 0) for a, b in geo["cargas"])
                cu.append((th, w, sum(x[0] * x[1] for x in ls), sum(x[0] * x[2] for x in ls) / comp))
        if not cu:
            continue
        th, w, cl, tg = np.array(cu).T

        def forcas(F):
            f, dl = np.arctan(tg / F), math.atan(dlt / F)
            P = max(0.0, float(((w * np.sin(th - f) - cl / F * np.cos(f)) / np.cos(th - f - dl)).max()))
            V, H = W + P * math.sin(dl), P * math.cos(dl)
            return V * math.cos(al) - H * math.sin(al), V * math.sin(al) + H * math.cos(al), P
        lo, hi = 0.05, 20.0
        for _ in range(40):
            F = (lo + hi) / 2
            N, T, _P = forcas(F)
            lo, hi = (F, hi) if (N * tj + cj * L) / F > T else (lo, F)
        N, T, P = forcas(lo)
        out.append({"junta": k, "FS": lo, "N": N, "T": T, "E": P, "tan": tj, "cL": cj * L})
    return out


def talude(c, geo):
    """Trecho mais íngreme que sobe atrás do muro: FS do deslizamento raso, tan φ'/tan β, sem contar a coesão. None se não sobe."""
    ter = geo["terreno"]
    b = max((math.atan2(q[1] - p[1], q[0] - p[0]) for p, q in zip(ter, ter[1:]) if q[0] > p[0]), default=0)
    if b < math.radians(0.5):
        return None
    m = c["camadas"][0]
    return {"FS": math.tan(math.radians(m["phi"])) / math.tan(b), "beta": math.degrees(b), "phi": m["phi"], "coesao": m["c"] > 0}

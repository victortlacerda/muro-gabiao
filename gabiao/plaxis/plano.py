"""Conferência independente do ΣMsf: plano inclinado que corta os gabiões, por equilíbrio limite.

O plano sai da face da frente e chega às costas do muro. Acima dele andam os blocos, o reaterro sobre os degraus e a sobrecarga até a
vertical do ponto de saída; nessa vertical age o empuxo ativo horizontal, achado por cunhas de tentativa. O FS divide c e tan φ, como a
fase Safety. Com ψ < φ, c e tan φ são multiplicados pelo fator de Davis (1968): cos ψ · cos φ / (1 − sen φ · sen ψ).
"""
from __future__ import annotations

import math

import numpy as np
from shapely.geometry import LineString, Polygon, box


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

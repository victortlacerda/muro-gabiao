"""Cálculo próprio do muro de gabião, pelo método dos fatores de segurança.

Eixos: origem no canto inferior da frente do bloco 1; x para dentro do terreno, y para cima. O muro gira α
(Gabion slope) para dentro do terreno. Forças por metro de muro; Fh positivo empurra o muro para a frente, Fv
positivo aponta para baixo.

Empuxo: Coulomb sobre o dorso retilíneo, a reta que liga o canto de trás do topo ao canto de trás da base da seção
(opção "straight back of the wall" do GEO5). O peso do solo entre os degraus e essa reta é somado só se
`solo_degraus` for verdadeiro.
"""
from __future__ import annotations

import math

EPS = 1e-9


# ------------------------------------------------------------------ geometria
def geometria(c):
    """Cantos de cada bloco: (frente base, trás base, trás topo, frente topo), já girados."""
    a = math.radians(c["inclinacao"])

    def g(u, v):
        return (u * math.cos(a) + v * math.sin(a), -u * math.sin(a) + v * math.cos(a))
    u = v = 0.0
    out = []
    for b in c["blocos"]:
        u += b["a"]
        out.append({"u": u, "v": v, "b": b["b"], "h": b["h"], "mat": c["materiais"][b["material"] - 1],
                    "pts": [g(u, v), g(u + b["b"], v), g(u + b["b"], v + b["h"]), g(u, v + b["h"])],
                    "cg": g(u + b["b"] / 2, v + b["h"] / 2)})
        v += b["h"]
    return out


def area_cg(pts):
    s = sx = sy = 0.0
    for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
        k = x0 * y1 - x1 * y0
        s, sx, sy = s + k, sx + (x0 + x1) * k, sy + (y0 + y1) * k
    if abs(s) < EPS:
        return 0.0, 0.0, 0.0
    return s / 2, sx / (3 * s), sy / (3 * s)


# ------------------------------------------------------------------ empuxo ativo de Coulomb
def coef_ativo(phi, delta, beta, alfa):
    """Ka e Kac de Coulomb. alfa > 0: o solo se apoia no dorso (o pé de trás fica além do topo)."""
    f, d, b, a = (math.radians(v) for v in (phi, delta, beta, alfa))
    r = math.sqrt(max(math.sin(f + d) * math.sin(f - b), 0) / (math.cos(a + d) * math.cos(a - b)))
    ka = math.cos(f - a) ** 2 / (math.cos(a) ** 2 * math.cos(a + d) * (1 + r) ** 2)
    kahc = (math.cos(f) * math.cos(b) * math.cos(d + a) * (1 + math.tan(a) * math.tan(b))
            / (1 + math.sin(f + d + a - b)))
    return ka, kahc / math.cos(d + a)


def camadas_z(c):
    z, out = 0.0, []
    for i, cm in enumerate(c["camadas"]):
        base = z + cm["espessura"] if i < len(c["camadas"]) - 1 else math.inf
        out.append((z, base, cm))
        z = base
    return out


def empuxo(c, topo, pe):
    """Empuxo ativo do solo e da sobrecarga no dorso de `topo` a `pe`, por trechos lineares exatos."""
    H = topo[1] - pe[1]
    alfa = math.degrees(math.atan2(pe[0] - topo[0], H))
    trechos, sv = [], 0.0
    for z0, z1, cm in camadas_z(c):
        if z0 >= H - EPS:
            break
        z1 = min(z1, H)
        ka, kac = coef_ativo(cm["phi"], cm["delta"], c["beta"], alfa)
        s0, s1 = sv, sv + cm["gamma"] * (z1 - z0)

        def solo(s):
            return ka * s - 2 * cm["c"] * kac

        def total(s):
            return ka * (s + c["q"]) - 2 * cm["c"] * kac
        # pontos em que solo ou total deixam de ser tração
        cortes = {z0, z1}
        for f in (solo, total):
            a, b = f(s0), f(s1)
            if a * b < 0:
                cortes.add(z0 + (z1 - z0) * a / (a - b))
        zs = sorted(cortes)
        for a, b in zip(zs, zs[1:]):
            sa, sb = s0 + cm["gamma"] * (a - z0), s0 + cm["gamma"] * (b - z0)
            trechos.append({"z0": a, "z1": b, "camada": cm["nome"], "delta": cm["delta"], "Ka": ka, "Kac": kac,
                            "s0": max(solo(sa), 0), "s1": max(solo(sb), 0),
                            "t0": max(total(sa), 0), "t1": max(total(sb), 0)})
        sv = s1

    def forca(nome, p0, p1):
        Fh = Fv = Mh = Mv = 0.0
        for t in trechos:
            a, b, L = p0(t), p1(t), t["z1"] - t["z0"]
            P = (a + b) / 2 * L
            if P <= 0:
                continue
            z = t["z0"] + L * (a + 2 * b) / (3 * (a + b))
            x, y = topo[0] + (pe[0] - topo[0]) * z / H, topo[1] - z
            ang = math.radians(t["delta"] + alfa)
            fh, fv = P * math.cos(ang), P * math.sin(ang)
            Fh, Fv, Mh, Mv = Fh + fh, Fv + fv, Mh + fh * y, Mv + fv * x
        if Fh < EPS:
            return None
        y = Mh / Fh
        x = Mv / Fv if abs(Fv) > 1e-6 else topo[0] + (pe[0] - topo[0]) * (topo[1] - y) / H
        return {"nome": nome, "Fh": Fh, "Fv": Fv, "x": x, "y": y}
    fs = [forca("Empuxo ativo", lambda t: t["s0"], lambda t: t["s1"]),
          forca("Sobrecarga", lambda t: t["t0"] - t["s0"], lambda t: t["t1"] - t["s1"])]
    return {"alfa": alfa, "H": H, "topo": topo, "pe": pe, "trechos": trechos, "forcas": [f for f in fs if f]}


# ------------------------------------------------------------------ verificações
def esforcos(forcas, origem, d, inclinacao):
    """N, H, momentos em torno do canto da frente e excentricidade na seção de largura d."""
    a = math.radians(inclinacao)
    Fh, Fv = sum(f["Fh"] for f in forcas), sum(f["Fv"] for f in forcas)
    Movr = sum(f["Fh"] * (f["y"] - origem[1]) for f in forcas)
    Mres = sum(f["Fv"] * (f["x"] - origem[0]) for f in forcas)
    N = Fv * math.cos(a) + Fh * math.sin(a)
    H = Fh * math.cos(a) - Fv * math.sin(a)
    return {"Fh": Fh, "Fv": Fv, "N": N, "H": H, "Movr": Movr, "Mres": Mres, "d": d,
            "e": (Movr - Mres + N * d / 2) / N if N > EPS else math.inf}


def _razao(res, sol, req):
    fs = res / sol if sol > EPS else math.inf
    return {"res": res, "sol": sol, "FS": fs, "req": req, "ok": fs >= req}


def tomb_desl(s, phi, coes, c):
    largura = max(s["d"] - 2 * max(s["e"], 0), 0)
    R = max((s["N"] * math.tan(math.radians(phi)) + coes * largura) / c["mu"], 0)
    return {"tombamento": _razao(s["Mres"], s["Movr"], c["FS"]["tombamento"]),
            "deslizamento": _razao(R, s["H"], c["FS"]["deslizamento"])}


def interna(s, inferior, inclinacao, gamma_f, FS_tela):
    """Pressão lateral e junta entre blocos. s: esforços na junta; inferior: bloco de baixo (h, mat)."""
    m, h = inferior["mat"], inferior["h"]
    B, N = s["d"], s["N"]
    util = B - 2 * abs(s["e"])
    if util <= EPS or N <= EPS:
        return {"erro": "a resultante cai fora da junta (B − 2e ≤ 0)", "ok": False}
    f = math.radians(m["phi"])
    sigma = N / util + m["gamma"] * h * math.cos(math.radians(inclinacao)) / 2
    Kr, Ka = 1 - math.sin(f), math.tan(math.pi / 4 - f / 2) ** 2
    Tr, Ta = sigma * Kr, sigma * Ka - 2 * m["c"] * math.sqrt(Ka)
    T = max(0.5 * Tr + 0.5 * Ta, 0)
    Dtot, Dupp = h / m["v"] + 1, 1.0
    Fs = T * h / Dtot
    Q = max(s["H"], 0)
    Qtr = (N * math.tan(f) + m["c"] * B) / gamma_f
    Ft = Fs + max(0, Q - Qtr) / Dupp
    out = {"sigma": sigma, "Kr": Kr, "Ka": Ka, "Tr": Tr, "Ta": Ta, "T": T, "Dtotal": Dtot, "Dupp": Dupp,
           "Q": Q, "Qtr": Qtr, "Fs": Fs, "Ft": Ft,
           "pressao": _razao(m["Rs"], Fs, FS_tela), "junta": _razao(m["Rt"], Ft, FS_tela)}
    out["ok"] = out["pressao"]["ok"] and out["junta"]["ok"]
    return out


def solo_da_base(c, prof):
    """Camada logo abaixo da base (prof: do topo do muro ao ponto mais baixo da base)."""
    for z0, z1, cm in camadas_z(c):
        if prof < z1 - EPS:
            return cm
    return c["camadas"][-1]


def _secao(c, g, k, solo_degraus):
    """Forças e esforços na seção sob o bloco de índice k (0 = base do muro)."""
    acima = g[k:]
    topo, pe = g[-1]["pts"][2], g[k]["pts"][1]
    W = [b["b"] * b["h"] * b["mat"]["gamma"] for b in acima]
    P = sum(W)
    forcas = [{"nome": "Peso do muro", "Fh": 0.0, "Fv": P, "x": sum(w * b["cg"][0] for w, b in zip(W, acima)) / P,
               "y": sum(w * b["cg"][1] for w, b in zip(W, acima)) / P}]
    emp = empuxo(c, topo, pe)
    if solo_degraus:
        # degraus: polígono entre o dorso real e a reta topo-pé, fatiado pelas camadas
        poli = [topo] + [p for b in reversed(acima) for p in (b["pts"][2], b["pts"][1])][1:]
        ws = []
        for z0, z1, cm in camadas_z(c):
            A, x, y = area_cg(_cortar(_cortar(poli, topo[1] - z0, True), topo[1] - z1, False))
            if abs(A) > EPS:
                ws.append((A * cm["gamma"], x, y))
        w = sum(i[0] for i in ws)
        if abs(w) > 1e-6:
            forcas.append({"nome": "Peso do solo nos degraus", "Fh": 0.0, "Fv": w,
                           "x": sum(i[0] * i[1] for i in ws) / w, "y": sum(i[0] * i[2] for i in ws) / w})
    forcas += emp["forcas"]
    return forcas, emp, esforcos(forcas, g[k]["pts"][0], g[k]["b"], c["inclinacao"])


def _cortar(poli, y, abaixo):
    """Parte do polígono abaixo (ou acima) da horizontal y."""
    if math.isinf(y) or not poli:
        return poli
    dentro = (lambda p: p[1] <= y) if abaixo else (lambda p: p[1] >= y)
    out = []
    for p, q in zip(poli, poli[1:] + poli[:1]):
        if dentro(p):
            out.append(p)
        if dentro(p) != dentro(q):
            t = (y - p[1]) / (q[1] - p[1])
            out.append((p[0] + t * (q[0] - p[0]), y))
    return out


def calcular(c, solo_degraus=False):
    """c: caso normalizado (caso.normalizar)."""
    g = geometria(c)
    topo = g[-1]["pts"][2]
    for k, b in enumerate(g):
        if topo[1] - b["pts"][1][1] <= EPS:
            raise ValueError("geometria sem altura")
    forcas, emp, s = _secao(c, g, 0, solo_degraus)
    base = solo_da_base(c, topo[1] - g[0]["pts"][1][1])
    if c["contato"]["modo"] == "solo":
        phi, coes, origem = base["phi"], base["c"], f"solo da base ({base['nome']})"
    else:
        phi, coes, origem = c["contato"]["psi"], c["contato"]["a"], "valores informados"
    ext = tomb_desl(s, phi, coes, c)
    util = s["d"] - 2 * abs(s["e"])
    ex = abs(s["e"]) / s["d"]
    fund = {"sigma": s["N"] / util if util > EPS else math.inf, "e": s["e"], "e_rel": ex, "e_adm": c["e_adm"],
            "ok_e": ex <= c["e_adm"], "R": c["R"]}
    if c["R"]:
        fund.update(_razao(c["R"], fund["sigma"], c["FS"]["base"]))
    ext["ok"] = ext["tombamento"]["ok"] and ext["deslizamento"]["ok"]
    juntas = []
    for k in range(1, len(g)):
        fj, ej, sj = _secao(c, g, k, solo_degraus)
        inf = g[k - 1]
        v = tomb_desl(sj, inf["mat"]["phi"], inf["mat"]["c"], c)
        i = interna(sj, inf, c["inclinacao"], c["gamma_f"], c["FS"]["tela"])
        juntas.append({"junta": k, "forcas": fj, "empuxo": ej, "esforcos": sj, **v, "interna": i,
                       "ok": v["tombamento"]["ok"] and v["deslizamento"]["ok"] and i["ok"]})
    ok = ext["ok"] and fund["ok_e"] and (not c["R"] or fund["ok"]) and all(j["ok"] for j in juntas)
    return {"blocos": [{"pts": b["pts"], "cg": b["cg"]} for b in g], "H": topo[1] - g[0]["pts"][1][1],
            "forcas": forcas, "empuxo": emp, "esforcos": s, "contato": {"phi": phi, "c": coes, "origem": origem},
            "externa": ext, "fundacao": fund, "juntas": juntas, "solo_degraus": solo_degraus, "ok": ok}

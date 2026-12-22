"""Cálculo próprio do muro de gabião, pelo método dos fatores de segurança.

Eixos: origem no canto inferior da frente do bloco 1; x para dentro do terreno, y para cima. O muro gira α
(Gabion slope) para dentro do terreno. Forças por metro de muro; Fh positivo empurra o muro para a frente, Fv
positivo aponta para baixo.

Empuxo: Coulomb sobre o dorso retilíneo, a reta que liga o canto de trás do topo ao canto de trás da base da seção
(opção "straight back of the wall" do GEO5). Com terreno horizontal ou inclinado sem fim, valem as fórmulas de Ka e
Kac; com terreno quebrado, o programa procura a cunha de ruptura mais desfavorável em cada profundidade. O peso do solo entre os degraus e essa reta é somado só se
`solo_degraus` for verdadeiro.
"""
from __future__ import annotations

import math

from . import terreno as T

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


def _polar(c, topo, H, alfa):
    """Função P(z, cm, gama, q): empuxo de Coulomb (cunha plana mais desfavorável, com coesão no plano) no trecho do
    dorso do topo à profundidade z, com o terreno do caso. Resultado por metro, inclinado δ + α da horizontal."""
    ta = math.tan(math.radians(alfa))
    rel = T.relativos(c["terreno"])[0]
    pts0 = [(0.0, 0.0)] + [p for p in rel if p[0] > 0]
    ymax = max(y for _, y in pts0)

    def P(z, cm, gama, q):
        f, da = math.radians(cm["phi"]), math.radians(cm["delta"] + alfa)
        px, py = z * ta, -z
        xfim = max(pts0[-1][0], px + (z + ymax) / math.tan(f)) * 1.001 + 1e-6
        pts = pts0 + [(xfim, pts0[-1][1])]
        melhor, area = None, 0.0                          # área ×2 do polígono pé, topo, terreno

        def valor(x, a, b, area0):
            y = a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0])
            t = math.atan2(y - py, x - px)
            # planos impossíveis: valor muito negativo que cresce na direção dos planos possíveis
            if t <= f:
                return -1e9 * (1 + x)
            if t >= math.pi / 2 + min(math.radians(alfa), f + da) - 1e-6:
                return -1e9 * (1 + xfim - x)
            A2 = area0 + (a[0] - px) * (y - py) - (x - px) * (a[1] - py)
            W = -A2 / 2 * gama + q * x
            return (W * math.sin(t - f) - cm["c"] * math.hypot(x - px, y - py) * math.cos(f)) / math.cos(t - f - da)
        for a, b in zip(pts, pts[1:]):
            n = 24
            vs = [(valor(a[0] + (b[0] - a[0]) * i / n, a, b, area), i) for i in range(1 if a == pts[0] else 0, n + 1)]
            if vs:
                v, i = max(vs)
                lo, hi = max(i - 1, 0), min(i + 1, n)
                lo, hi = (a[0] + (b[0] - a[0]) * k / n for k in (lo, hi))
                for _ in range(40):                       # seção áurea
                    m1, m2 = hi - 0.6180339887 * (hi - lo), lo + 0.6180339887 * (hi - lo)
                    v1, v2 = valor(m1, a, b, area), valor(m2, a, b, area)
                    if v1 > v2:
                        hi = m2
                    else:
                        lo = m1
                    v = max(v, v1, v2)
                melhor = v if melhor is None else max(melhor, v)
            area += (a[0] - px) * (b[1] - py) - (b[0] - px) * (a[1] - py)
        return melhor if melhor > -1e8 else 0.0
    return P


def _trechos_quebrado(c, topo, H, alfa):
    """Tensões no dorso com terreno quebrado: derivada do empuxo da cunha crítica, com o solo da profundidade z e o
    peso acima dela. Passo de no máximo H/60."""
    P = _polar(c, topo, H, alfa)
    out, sv = [], 0.0
    for z0, z1, cm in camadas_z(c):
        if z0 >= H - EPS:
            break
        z1 = min(z1, H)
        n = max(1, math.ceil((z1 - z0) / (H / 60)))
        dz = (z1 - z0) / n

        def s(z, q):
            s_z = sv + cm["gamma"] * (z - z0)
            g_eq, h = s_z / z, min(dz / 4, z / 4)
            return (P(z + h, cm, g_eq, q) - P(z - h, cm, g_eq, q)) / (2 * h), s_z
        vals = []
        for i in range(n + 1):
            z = max(z0 + i * dz, H / 1e4)
            (a, s_z), (b, _) = s(z, 0.0), s(z, c["q"])
            vals.append((z0 + i * dz, *_componentes(a, b - a, s_z, cm["delta"] + alfa, c["k_min"])))
        for a, b in zip(vals, vals[1:]):
            out.append({"z0": a[0], "z1": b[0], "camada": cm["nome"], "delta": cm["delta"], "Ka": None, "Kac": None,
                        **_lados(a[1:], b[1:])})
        sv += cm["gamma"] * (z1 - z0)
    return out


def empuxo(c, topo, pe):
    """Empuxo ativo do solo e da sobrecarga no dorso de `topo` a `pe`, por trechos lineares."""
    H = topo[1] - pe[1]
    alfa = math.degrees(math.atan2(pe[0] - topo[0], H))
    if c["beta"] is None:
        trechos = _trechos_quebrado(c, topo, H, alfa)
    else:
        trechos = _trechos_formula(c, H, alfa)
    return _resultantes(c, topo, pe, H, alfa, trechos)


def _componentes(sa, dq, sz, ang, k):
    """Horizontal e vertical da tensão ativa sa do solo (σz = sz) e do acréscimo dq da sobrecarga, inclinados ang.
    Como no GEO5: a pressão mínima k·σz vale para a componente horizontal do solo; a vertical fica a do Coulomb, e a
    sobrecarga entra sempre inteira."""
    ang = math.radians(ang)
    sa, dq = max(sa, 0), max(dq, 0)
    return max(sa * math.cos(ang), k * sz), sa * math.sin(ang), dq * math.cos(ang), dq * math.sin(ang)


def _lados(a, b):
    """Trecho: solo horizontal s, vertical sv; sobrecarga horizontal q, vertical qv; total horizontal t."""
    out = {}
    for lado, (h, v, qh, qv) in (("0", a), ("1", b)):
        out.update({"s" + lado: h, "sv" + lado: v, "q" + lado: qh, "qv" + lado: qv, "t" + lado: h + qh})
    return out


def _trechos_formula(c, H, alfa):
    trechos, sv = [], 0.0
    for z0, z1, cm in camadas_z(c):
        if z0 >= H - EPS:
            break
        z1 = min(z1, H)
        ka, kac = coef_ativo(cm["phi"], cm["delta"], c["beta"], alfa)
        s0, s1 = sv, sv + cm["gamma"] * (z1 - z0)

        ang, dq = cm["delta"] + alfa, ka * c["q"]

        def solo(s):
            return ka * s - 2 * cm["c"] * kac

        def smin(s):                       # onde a pressão mínima k·σz passa a mandar
            return solo(s) * math.cos(math.radians(ang)) - c["k_min"] * s
        cortes = {z0, z1}
        for f in (solo, smin):
            a, b = f(s0), f(s1)
            if a * b < 0:
                cortes.add(z0 + (z1 - z0) * a / (a - b))
        zs = sorted(cortes)
        for a, b in zip(zs, zs[1:]):
            sa, sb = (s0 + cm["gamma"] * (z - z0) for z in (a, b))
            trechos.append({"z0": a, "z1": b, "camada": cm["nome"], "delta": cm["delta"], "Ka": ka, "Kac": kac,
                            **_lados(*(_componentes(solo(x), dq, x, ang, c["k_min"]) for x in (sa, sb)))})
        sv = s1
    return trechos


def _resultantes(c, topo, pe, H, alfa, trechos):

    def forca(nome, h, v):
        Fh = Fv = Mh = Mv = 0.0
        for t in trechos:
            L = t["z1"] - t["z0"]
            for comp in (h, v):
                a, b = t[comp + "0"], t[comp + "1"]
                P = (a + b) / 2 * L
                if abs(P) < EPS:
                    continue
                z = t["z0"] + L * (a + 2 * b) / (3 * (a + b))
                if comp == h:
                    Fh, Mh = Fh + P, Mh + P * (topo[1] - z)
                else:
                    Fv, Mv = Fv + P, Mv + P * (topo[0] + (pe[0] - topo[0]) * z / H)
        if Fh < EPS:
            return None
        y = Mh / Fh
        x = Mv / Fv if abs(Fv) > 1e-6 else topo[0] + (pe[0] - topo[0]) * (topo[1] - y) / H
        return {"nome": nome, "Fh": Fh, "Fv": Fv, "x": x, "y": y}
    fs = [forca("Empuxo ativo", "s", "sv"), forca("Sobrecarga", "q", "qv")]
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


def interna(s, inferior, inclinacao, gamma_f, FS_tela, desloc=0.0):
    """Pressão lateral e junta entre blocos. s: esforços na junta; inferior: bloco de baixo (h, mat); desloc: recuo da
    frente do bloco de cima, que reduz a pressão na face do bloco de baixo por 1 − a/(h·tan φ) (Red. coeff. by offset
    of top block; regra medida nos relatórios do GEO5)."""
    m, h = inferior["mat"], inferior["h"]
    B, N = s["d"], s["N"]
    util = B - 2 * max(s["e"], 0)          # como no GEO5: a largura só se reduz se a resultante vai para a frente
    if util <= EPS or N <= EPS:
        return {"erro": "a resultante cai fora da junta (B − 2e ≤ 0)", "ok": False}
    f = math.radians(m["phi"])
    red = max(0.0, 1 - desloc / (h * math.tan(f)))
    sigma = red * N / util + m["gamma"] * h * math.cos(math.radians(inclinacao)) / 2
    Kr, Ka = 1 - math.sin(f), math.tan(math.pi / 4 - f / 2) ** 2
    Tr, Ta = sigma * Kr, sigma * Ka - 2 * m["c"] * math.sqrt(Ka)
    T = max(0.5 * Tr + 0.5 * Ta, 0)
    Dtot, Dupp = h / m["v"] + 1, 1.0
    Fs = T * h * math.cos(math.radians(inclinacao)) / Dtot
    Q = max(s["H"], 0)
    Qtr = (N * math.tan(f) + m["c"] * B) / gamma_f
    Ft = Fs + max(0, Q - Qtr) / Dupp
    out = {"red": red, "sigma": sigma, "Kr": Kr, "Ka": Ka, "Tr": Tr, "Ta": Ta, "T": T, "Dtotal": Dtot, "Dupp": Dupp,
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
        i = interna(sj, inf, c["inclinacao"], c["gamma_f"], c["FS"]["tela"], c["blocos"][k]["a"])
        juntas.append({"junta": k, "forcas": fj, "empuxo": ej, "esforcos": sj, **v, "interna": i,
                       "ok": v["tombamento"]["ok"] and v["deslizamento"]["ok"] and i["ok"]})
    ok = ext["ok"] and fund["ok_e"] and (not c["R"] or fund["ok"]) and all(j["ok"] for j in juntas)
    return {"blocos": [{"pts": b["pts"], "cg": b["cg"]} for b in g], "H": topo[1] - g[0]["pts"][1][1],
            "forcas": forcas, "empuxo": emp, "esforcos": s, "contato": {"phi": phi, "c": coes, "origem": origem},
            "externa": ext, "fundacao": fund, "juntas": juntas, "solo_degraus": solo_degraus, "ok": ok}

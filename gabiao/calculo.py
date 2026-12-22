"""Cálculo próprio do muro de gabião, pelo método dos fatores de segurança.

Eixos: origem no canto inferior da frente do bloco 1; x para dentro do terreno, y para cima. O muro gira α
(Gabion slope) para dentro do terreno. Forças por metro de muro; Fh positivo empurra o muro para a frente, Fv
positivo aponta para baixo.

Empuxo: Coulomb sobre o dorso retilíneo, a reta que liga o canto de trás do topo ao canto de trás da base da seção
(opção "straight back of the wall" do GEO5). Com terreno horizontal ou inclinado sem fim, valem as fórmulas de Ka e
Kac; com terreno quebrado, a tensão é a envoltória das tensões de cada reta do terreno, como no GEO5. O peso do solo entre os degraus e essa reta é somado só se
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


def retas_terreno(c, phi, alfa):
    """Retas do terreno vistas pelo dorso: (z0, β, fator de Ka, "max" | "min"), com z0 a profundidade em que o
    prolongamento da reta corta o dorso. Um trecho mais íngreme que o anterior soma empuxo (envoltória pelo maior); um
    menos íngreme limita (pelo menor). Com β > φ usa-se a reta a φ, com Ka·tan β/tan φ. É a regra do GEO5
    (Distribution of Earth Pressures in case of Broken Terrain)."""
    rel, mf = T.relativos(c["terreno"])
    pts = [(0.0, 0.0)] + [p for p in rel if p[0] > 0]
    ms = [(b[1] - a[1]) / (b[0] - a[0]) for a, b in zip(pts, pts[1:])] + [mf]
    ta = math.tan(math.radians(alfa))
    out, ant = [], None
    for (x, y), m in zip(pts, ms):
        if ant is not None and abs(m - ant) < 1e-3:
            continue                               # ponto alinhado com o trecho anterior: é a mesma reta
        f, lim = 1.0, math.tan(math.radians(phi - 1e-4))
        m_ef = max(m, -lim)                        # descida mais íngreme que φ conta como φ (mais empuxo)
        if m > lim:
            f, m_ef = m / lim, lim
        z0 = (m_ef * x - y) / (1 + m_ef * ta)
        out.append((z0, math.degrees(math.atan(m_ef)), f, "max" if ant is None or m > ant else "min"))
        ant = m
    return out


def _trechos_quebrado(c, H, alfa):
    """Tensões no dorso com terreno quebrado: envoltória das tensões de cada reta do terreno, em passos de até H/200.

    Num terreno que já sobe na crista, depois de um patamar (reta "min") o GEO5 não segue a envoltória até a reta seguinte
    ("max"): liga por uma linha reta a tensão do início do patamar à do fim do trecho da reta seguinte, e a sobrecarga fica
    com o Ka desta. Medido em 18 seções de três muros com berma (GEO5.md); dá mais empuxo que a
    envoltória. Com os dois taludes de mesma inclinação o GEO5 segue a envoltória."""
    out = []
    cams = camadas_z(c)

    def sz(z, z0):
        s = cams[0][2]["gamma"] * max(0.0, -z0)
        for a, b, cm in cams:
            s += cm["gamma"] * max(0.0, min(b, z) - max(a, z0, 0.0))
        return s
    for c0, c1, cm in cams:
        if c0 >= H - EPS:
            break
        c1 = min(c1, H)
        ang = cm["delta"] + alfa
        retas = [(z0, f, *coef_ativo(cm["phi"], cm["delta"], be, alfa), modo) for z0, be, f, modo in retas_terreno(c, cm["phi"], alfa)]

        def reta(i, z):
            z0, f, ka, kac, _ = retas[i]
            if z <= z0:
                return 0.0, 0.0, 0.0
            s_z = sz(z, z0)
            return max(f * ka * s_z - 2 * cm["c"] * kac, 0.0), f * ka * c["q"], s_z

        def manda(z):
            m = 0
            for i in range(1, len(retas)):
                p, pm = reta(i, z)[0], reta(m, z)[0]
                if p > pm if retas[i][4] == "max" else p < pm:
                    m = i
            return m
        n = max(1, math.ceil((c1 - c0) / (H / 200)))
        zs = sorted({c0 + (c1 - c0) * i / n for i in range(n + 1)} | {z0 for z0, *_ in retas if c0 < z0 < c1})
        passos = []                                # (z de cima, z de baixo, reta que manda), com as trocas de reta exatas
        for a, b in zip(zs, zs[1:]):
            if b - a <= 1e-9:
                continue
            e = min(1e-7, (b - a) / 10)
            ia, ib = manda(a + e), manda(b - e)
            if ia != ib:
                u, v = a + e, b - e
                for _ in range(40):
                    w = (u + v) / 2
                    u, v = (w, v) if manda(w) == ia else (u, w)
                passos += [(a, u, ia), (u, b, ib)]
            else:
                passos.append((a, b, ia))
        grupos = []                                # trechos seguidos da mesma reta: [z de cima, z de baixo, reta]
        for a, b, i in passos:
            if grupos and grupos[-1][2] == i:
                grupos[-1][1] = b
            else:
                grupos.append([a, b, i])
        cordas = []
        if retas[0][1] > 0 and T.inclinacao_inicial(c["terreno"]) > 0:
            tg = [math.tan(math.radians(be)) for _, be, *_ in retas_terreno(c, cm["phi"], alfa)]
            cordas = [(g[0], h[1], g[2], h[2]) for g, h in zip(grupos, grupos[1:])
                      if g[2] > 0 and retas[g[2]][4] == "min" and h[2] > g[2] and retas[h[2]][4] == "max"
                      and abs(tg[h[2]] - tg[g[2] - 1]) > 5e-3]          # taludes de mesma inclinação: só a envoltória
        for a, b, i in passos:
            if b - a <= 1e-9:
                continue
            e = min(1e-7, (b - a) / 10)
            corda = next((k for k in cordas if k[0] - 1e-9 <= a and b <= k[1] + 1e-9), None)

            def em(z):
                if corda is None:
                    return _componentes(*reta(i, z), ang, c["k_min"])
                za, zb, i0, i1 = corda
                p0, p1, t = reta(i0, za + 1e-7), reta(i1, zb - 1e-7), (z - za) / (zb - za)
                return _componentes(p0[0] + t * (p1[0] - p0[0]), p1[1], p0[2] + t * (p1[2] - p0[2]), ang, c["k_min"])
            out.append({"z0": a, "z1": b, "camada": cm["nome"], "delta": cm["delta"], "Ka": None, "Kac": None,
                        "corda": corda is not None, **_lados(em(a + e), em(b - e))})
    return out


def empuxo(c, topo, pe):
    """Empuxo ativo do solo e da sobrecarga no dorso de `topo` a `pe`, por trechos lineares."""
    H = topo[1] - pe[1]
    alfa = math.degrees(math.atan2(pe[0] - topo[0], H))
    if c["beta"] is None:
        trechos = _trechos_quebrado(c, H, alfa)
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

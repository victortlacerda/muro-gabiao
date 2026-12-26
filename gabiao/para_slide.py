"""Adaptador do muro de gabião para o módulo slide_global (botão "Verificar estabilidade global"). Formato em slide_global/LEIA.md."""
from __future__ import annotations

import copy

from slide_global import ErroSlide

from . import caso as C, calculo as K, terreno as T
from .plaxis import entrada

GAMMA_W = 9.81
DE_CAMADA = [("gamma", "γ, peso específico natural", "kN/m³"), ("gamma_sat", "γsat, peso específico saturado", "kN/m³"),
             ("phi", "φ, ângulo de atrito", "°"), ("c", "c, coesão", "kPa")]
DE_MATERIAL = [("gamma", "γ do gabião cheio", "kN/m³"), ("phi", "φ da pedra", "°"), ("c", "c da pedra", "kPa"), ("Rt", "Rt, resistência da tela", "kN/m"), ("v", "v, distância entre divisórias", "m")]
# campos que o app exige e que o modelo do Slide não usa: vazios, recebem estes números só para o caso passar na conferência
NEUTROS = {"D_frente": 0, "mu": 1, "gamma_f": 1, "e_adm": 0.333, "k_min": 0, "dorso": "reto", "q": 0}


def _vazio(v):
    return v is None or v == ""


def _num(v, rotulo):
    if _vazio(v):
        return None
    try:
        return C._num({"v": str(v).replace(",", ".")}, "v", rotulo, 0)
    except C.ErroCaso:
        raise ErroSlide(f"{rotulo}: escreva um número maior ou igual a zero") from None


def campos(caso):
    out = [{"id": "corpo", "grupo": "Projeto", "rotulo": "Resistência do corpo de gabiões", "tipo": "opcao", "padrao": "pedra e tela",
            "opcoes": [["pedra e tela", "pedra e tela (Mohr-Coulomb)"], ["pedra", "só a pedra (Mohr-Coulomb)"], ["infinita", "não pode ser atravessado (Infinite Strength)"]],
            "dica": "Pedra e tela: φ da pedra e uma coesão calculada da resistência Rt da tela (Bathurst e Rajagopal, 1993). Só a pedra: c e φ da tabela, sem contar a tela, a favor da "
                    "segurança. Para o Slide analisar superfícies que atravessam os gabiões, escolha também \"todas\" em Superfícies analisadas."}]
    if _num(caso.get("D_frente"), "Terra na frente"):
        out.append({"id": "frente", "grupo": "Projeto", "rotulo": "Terra na frente do muro", "tipo": "opcao", "padrao": "não entra",
                    "opcoes": [["não entra", "não entra: terreno da frente no nível da base"], ["entra", "entra, como no desenho"]],
                    "dica": "Não contar é a favor da segurança e segue o cálculo do muro, que despreza essa terra."})
    dica = "Só para este modelo: o cálculo do muro neste programa é drenado."
    out += [{"id": "na_tras", "grupo": "Projeto", "rotulo": "NA atrás do muro, abaixo do topo (m)", "tipo": "txt", "padrao": "", "dica": "Em branco: sem água. " + dica},
            {"id": "na_frente", "grupo": "Projeto", "rotulo": "NA na frente do muro, abaixo do topo (m)", "tipo": "txt", "padrao": "",
             "dica": "Em branco, com NA atrás: na cota da base, ou na do NA de trás se ele for mais fundo."},
            {"id": "gsat_muro", "grupo": "Projeto", "rotulo": "γsat do gabião cheio (kN/m³)", "tipo": "txt", "padrao": "",
             "dica": "Peso com os vazios cheios de água. Só é pedido se o NA ficar acima da base do muro."}]
    return out


def pendencias(caso, respostas):
    """O que falta para o Slide; a resposta vai para o formulário do app."""
    out, cams = [], caso.get("camadas") or []
    for i, cm in enumerate(cams):
        lista = ([("espessura", "espessura", "m")] if i < len(cams) - 1 else []) + DE_CAMADA
        out += [{"id": f"camadas.{i}.{k}", "onde": "caso", "rotulo": f"{cm.get('nome') or f'Camada {i + 1}'}: {r}", "un": un} for k, r, un in lista if _vazio(cm.get(k))]
    for i, m in enumerate(caso.get("materiais") or []):
        out += [{"id": f"materiais.{i}.{k}", "onde": "caso", "rotulo": f"{m.get('nome') or f'Gabião {i + 1}'}: {r}", "un": un} for k, r, un in DE_MATERIAL if _vazio(m.get(k))]
    return out


def _completo(caso):
    c = copy.deepcopy(caso)
    for k, v in NEUTROS.items():
        if _vazio(c.get(k)):
            c[k] = v
    c["FS"], c["contato"], c["R"] = {k: 1 for k in ("tombamento", "deslizamento", "base", "tela")}, {"modo": "solo"}, None
    for cm in c.get("camadas") or []:                    # δ, E e ν não entram no Slide
        cm.update(delta=min(0.01, float(cm["phi"])), E=1, nu=0.3)
        if _vazio(cm.get("espessura")):
            cm["espessura"] = 1
    for m in c.get("materiais") or []:
        if _vazio(m.get("Rs")):
            m["Rs"] = 1
    c["plaxis"] = {**(c.get("plaxis") or {}), "modelo_gabiao": "Mohr-Coulomb"}
    return c


def _face(g, yf):
    """Linha da frente do muro, do terreno da frente (cota yf) ao topo."""
    pts = [p for b in g for p in (b["pts"][0], b["pts"][3])]
    pts = [p for i, p in enumerate(pts) if not i or max(abs(p[0] - pts[i - 1][0]), abs(p[1] - pts[i - 1][1])) > 1e-9]
    for i in range(len(pts) - 1, 0, -1):                  # o cruzamento mais alto: abaixo dele a face está enterrada
        (xa, ya), (xb, yb) = pts[i - 1], pts[i]
        if ya <= yf < yb:
            return [(xa + (xb - xa) * (yf - ya) / (yb - ya), yf), *pts[i:]]
    return pts


def _com_vertice(pts, p):
    """O contorno do bloco com o ponto p como vértice, se p estiver no meio de um lado."""
    for i, (a, b) in enumerate(zip(pts, [*pts[1:], pts[0]]), 1):
        dx, dy = b[0] - a[0], b[1] - a[1]
        L2 = dx * dx + dy * dy
        t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2
        if abs((p[0] - a[0]) * dy - (p[1] - a[1]) * dx) < 1e-9 * L2 ** .5 and 1e-6 < t < 1 - 1e-6:
            return [*pts[:i], p, *pts[i:]]
    return pts


def dados(caso, op, respostas):
    """Eixos: x zero no canto da frente da base; y zero no canto de trás do topo, onde o terreno começa."""
    c = entrada.normalizar(_completo(caso))
    g = K.geometria(c)
    (xt, yt), (xp, yp), (xr, yr) = g[-1]["pts"][2], g[0]["pts"][0], g[0]["pts"][1]
    if op.get("frente") == "entra" and c["D_frente"] >= g[-1]["pts"][3][1]:
        raise ErroSlide("a terra na frente chega ao topo do muro; não há desnível para analisar")
    face = _face(g, c["D_frente"] if op.get("frente") == "entra" else 0.0)
    corpo = [_com_vertice(b["pts"], face[0]) for b in g]  # senão o arredondamento abre uma fresta entre o terreno e a face inclinada
    sup = face + [(xt, yt)]
    rel, m = T.relativos(c["terreno"])
    sup += [(xt + x, yt + y) for x, y in rel]
    sup += [(sup[-1][0] + 1, sup[-1][1] + m)]             # só a direção do trecho final
    des = lambda pts: [(x, y - yt) for x, y in pts]  # noqa: E731
    mats = {f"S{i}": {k: cm[k] for k in ("nome", "gamma", "gamma_sat", "c", "phi")} for i, cm in enumerate(c["camadas"], 1)}
    avisos, na = [], None
    h1, h2, gs = _num(op.get("na_tras"), "NA atrás do muro"), _num(op.get("na_frente"), "NA na frente do muro"), _num(op.get("gsat_muro"), "γsat do gabião cheio")
    if h1 is None and h2 is not None:
        raise ErroSlide("informe também o NA atrás do muro")
    if h1 is not None:
        h2 = max(h1, yt - yp) if h2 is None else h2
        if h2 < h1:
            raise ErroSlide("o NA na frente está mais alto que o de trás; confira os dois valores")
        na = [(xp, -h2), (xr, -h1)]
        if h1 < yt - yr and op["corpo"] != "infinita" and gs is None:
            raise ErroSlide("o NA fica acima da base do muro: informe o γsat do gabião cheio")
        if h1 < yt - yr:
            avisos.append("O cálculo do muro neste programa não conta a água. Com NA acima da base, o empuxo no muro precisa de outra verificação.")
    for i, (mt, gb) in enumerate(zip(c["materiais"], c["gabioes"]), 1):
        if gs is not None and gs < mt["gamma"]:
            raise ErroSlide("o γsat do gabião cheio não pode ser menor que o γ dele")
        k = {"nome": mt["nome"], "gamma": mt["gamma"], "cor": ("#9AA0A8", "#7F868F", "#B7BCC3")[(i - 1) % 3]}
        if op["corpo"] == "infinita":
            k["infinito"] = True
        else:
            k.update(gamma_sat=gs if gs is not None else mt["gamma"], phi=mt["phi"], c=round(gb["c_ref"], 2) if op["corpo"] == "pedra e tela" else mt["c"])
        mats[f"G{i}"] = k
    if op["corpo"] != "infinita" and op["passar"] == "sob o muro":
        avisos.append("Nesta busca só entram superfícies por baixo do muro. Para ver as que cortam os gabiões, escolha \"todas\" em Superfícies analisadas.")
    if op["corpo"] == "pedra" and op["passar"] == "todas":
        avisos.append("Só a pedra, sem coesão, com todas as superfícies: o FS mínimo costuma ser uma casca fina na face do muro, que a tela segura na obra. "
                      "Para esta busca, use \"pedra e tela\".")
    return {"nome": c["nome"], "avisos": avisos, "H": yt - yr, "topo": 0.0, "pe": (xp, yp - yt), "tras": (xr, yr - yt), "superficie": des(sup),
            "muro": [{"material": f"G{b['material']}", "pts": des(q)} for b, q in zip(c["blocos"], corpo)], "trechos": [], "materiais": mats,
            "camadas": [{"material": f"S{i}", "y_base": -z1} for i, (_, z1, _) in enumerate(K.camadas_z(c), 1)], "na": na, "gamma_w": GAMMA_W,
            "cargas": [{"nome": f"Sobrecarga q = {c['q']:g} kPa".replace(".", ","), "x1": xt, "x2": None, "q": c["q"]}], "circulo": None}

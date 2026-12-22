"""Caso de cálculo do muro de gabião: leitura, conferência e valores derivados.

    {"nome": "...", "obra": "...",
     "inclinacao": α (°), Gabion slope: inclinação do muro para dentro do terreno,
     "materiais": [{"nome", "gamma" kN/m³, "phi" °, "c" kPa, "Rt" kN/m, "v" m, "Rs" kN/m}, ...],
     "blocos": [{"b" m, "h" m, "a" m, "material": 1}, ...]      do bloco 1 (o de baixo) para cima,
     "camadas": [{"nome", "espessura" m, "gamma", "gamma_sat", "phi", "c", "delta" °, "E" MPa, "nu"}, ...],
     "terreno": {"terreno_tipo", "omega", ...} (terreno.py), "q": sobrecarga (kPa),
     "D_frente": altura de terra na frente acima da base (m; só desenho, a resistência na frente é desprezada),
     "contato": {"modo": "solo" | "informado", "psi": °, "a": kPa},
     "R": capacidade de carga do solo de fundação (kPa) ou null,
     "FS": {"tombamento", "deslizamento", "base", "tela"}, "mu", "gamma_f", "e_adm",
     "k_min": pressão mínima k (0 desliga), "dorso": "reto" (straight back) | "real" (standard approach)}

As profundidades das camadas contam do topo do muro (canto de trás do bloco mais alto). A última vai até o fundo.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from . import terreno as T


class ErroCaso(ValueError):
    pass


def _num(d, k, onde, minimo=None, estrito=False):
    try:
        v = float(d[k])
    except (KeyError, TypeError, ValueError):
        raise ErroCaso(f"{onde}: falta o valor de '{k}'") from None
    if not math.isfinite(v):
        raise ErroCaso(f"{onde}: '{k}' não é um número válido")
    if minimo is not None and (v < minimo or (estrito and v <= minimo)):
        raise ErroCaso(f"{onde}: '{k}' tem de ser {'maior que' if estrito else 'pelo menos'} {minimo:g}")
    return v


def normalizar(c):
    """Confere tudo e devolve uma cópia completa. Valor que falta é erro: nada é adotado em silêncio."""
    if not isinstance(c, dict):
        raise ErroCaso("O caso não é um objeto JSON.")
    out = {"nome": str(c.get("nome") or "Muro de gabião"), "obra": str(c.get("obra") or "")}
    out["inclinacao"] = _num(c, "inclinacao", "geometria", 0)
    if out["inclinacao"] >= 45:
        raise ErroCaso("geometria: a inclinação do muro tem de ser menor que 45°")
    if not c.get("materiais"):
        raise ErroCaso("Falta o material dos gabiões.")
    out["materiais"] = []
    for i, m in enumerate(c["materiais"], 1):
        o = f"material {i}"
        d = {"nome": str(m.get("nome") or f"Gabiao {i}")}
        for k in ("gamma", "Rt", "Rs", "v"):
            d[k] = _num(m, k, o, 0, True)
        d["phi"], d["c"] = _num(m, "phi", o, 0, True), _num(m, "c", o, 0)
        if d["phi"] >= 90:
            raise ErroCaso(f"{o}: φ tem de ser menor que 90°")
        out["materiais"].append(d)
    if not c.get("blocos"):
        raise ErroCaso("O muro não tem blocos.")
    if len(c["blocos"]) < 2:
        raise ErroCaso("O muro precisa de pelo menos dois blocos, como no GEO5.")
    out["blocos"] = []
    for i, b in enumerate(c["blocos"], 1):
        o = f"bloco {i}"
        d = {"b": _num(b, "b", o, 0, True), "h": _num(b, "h", o, 0, True),
             "a": 0.0 if i == 1 else _num(b, "a", o), "material": int(_num(b, "material", o, 1))}
        if d["material"] > len(out["materiais"]):
            raise ErroCaso(f"{o}: o material {d['material']} não existe")
        if i > 1:
            ant = out["blocos"][-1]
            if d["a"] < 0 or d["a"] + d["b"] > ant["b"] + 1e-9:
                raise ErroCaso(f"{o}: tem de ficar apoiado inteiro sobre o bloco {i - 1} "
                               f"(0 ≤ a e a + b ≤ {ant['b']:g} m)")
        out["blocos"].append(d)
    if not c.get("camadas"):
        raise ErroCaso("O caso não tem camadas de solo.")
    ter = c.get("terreno")
    if not isinstance(ter, dict) or ter.get("terreno_tipo") not in T.TIPOS:
        raise ErroCaso("Escolha o tipo de terreno atrás do muro.")
    out["terreno"] = {"terreno_tipo": ter["terreno_tipo"]}
    for k in T.TIPOS[ter["terreno_tipo"]][0]:
        out["terreno"][k] = str(ter.get(k) or "") if k == "terreno_pts" else _num(ter, k, "terreno", 0)
    falhas = T.erros(out["terreno"])
    if falhas:
        raise ErroCaso("; ".join(falhas))
    if any(v >= 90 for k, v in out["terreno"].items() if k in ("omega", "omega2")):
        raise ErroCaso("terreno: as inclinações têm de ser menores que 90°")
    # inclinação β do terreno sem quebras (horizontal ou inclinado sem fim); None nos terrenos com quebras
    out["beta"] = {T.HORIZONTAL: 0.0, T.INCLINADO: out["terreno"].get("omega")}.get(ter["terreno_tipo"])
    out["camadas"] = []
    for i, m in enumerate(c["camadas"], 1):
        o = f"camada {i}"
        d = {"nome": str(m.get("nome") or f"Camada {i}"), "espessura": _num(m, "espessura", o, 0, True),
             "gamma": _num(m, "gamma", o, 0, True), "gamma_sat": _num(m, "gamma_sat", o, 10, True),
             "phi": _num(m, "phi", o, 0, True), "c": _num(m, "c", o, 0), "delta": _num(m, "delta", o, 0),
             "E": _num(m, "E", o, 0, True), "nu": _num(m, "nu", o, 0)}
        if d["phi"] >= 90 or d["delta"] > d["phi"]:
            raise ErroCaso(f"{o}: é preciso φ < 90° e δ ≤ φ")
        if d["nu"] >= 0.5:
            raise ErroCaso(f"{o}: ν tem de ser menor que 0,5")
        if (out["beta"] or 0) > d["phi"]:
            raise ErroCaso(f"{o}: o terreno (β = {out['beta']:g}°) é mais inclinado que o atrito do solo "
                           f"(φ = {d['phi']:g}°); o empuxo de Coulomb não existe nesse caso")
        d["Eoed"] = d["E"] * 1000 * (1 - d["nu"]) / ((1 + d["nu"]) * (1 - 2 * d["nu"]))
        out["camadas"].append(d)
    if len({m["nome"] for m in out["camadas"]}) < len(out["camadas"]):
        raise ErroCaso("Cada camada precisa de um nome diferente.")
    out["q"] = _num(c, "q", "sobrecarga", 0)
    out["D_frente"] = _num(c, "D_frente", "terreno da frente", 0)
    ct = c.get("contato") or {}
    modo = ct.get("modo")
    if modo not in ("solo", "informado"):
        raise ErroCaso("fundação: escolha o contato base-solo (do solo do perfil ou informado)")
    out["contato"] = {"modo": modo}
    if modo == "informado":
        out["contato"].update(psi=_num(ct, "psi", "contato base-solo", 0, True), a=_num(ct, "a", "contato base-solo", 0))
    out["R"] = None if c.get("R") in (None, "") else _num(c, "R", "fundação", 0, True)
    fs = c.get("FS") or {}
    out["FS"] = {k: _num(fs, k, "fator de segurança", 1) for k in ("tombamento", "deslizamento", "base", "tela")}
    out["mu"] = _num(c, "mu", "configuração", 1)
    out["gamma_f"] = _num(c, "gamma_f", "configuração", 1)
    out["e_adm"] = _num(c, "e_adm", "configuração", 0, True)
    out["k_min"] = _num(c, "k_min", "configuração", 0)
    if out["k_min"] >= 1:
        raise ErroCaso("configuração: o coeficiente da pressão mínima k tem de ser menor que 1")
    out["dorso"] = c.get("dorso")
    if out["dorso"] not in ("reto", "real"):
        raise ErroCaso("configuração: escolha o dorso do muro (reto ou real)")
    return out


def ler(caminho):
    return normalizar(json.loads(Path(caminho).read_text(encoding="utf-8")))

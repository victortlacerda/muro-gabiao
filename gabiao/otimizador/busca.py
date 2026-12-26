"""Busca de muros de gabião nas faixas que o usuário informou.

Cada muro é montado por seis medidas: altura da caixa, largura da base, largura do topo, avanço na frente (soma dos recuos da frente),
tamanho de cada degrau da frente e inclinação α. Os degraus da frente ficam nas fiadas de baixo, onde alargam a base; o que falta de
largura é tirado atrás, por igual ao longo da altura, em múltiplos da medida de caixa: cada muro entra em duas versões, com as fiadas
arredondadas para cima e para o múltiplo mais próximo.

Verificações: 1) as do cálculo manual (calculo.py); 2) quatro conferências com a resistência reduzida (plaxis/plano.py): ruptura do solo sob a
base, escorregamento nas juntas, plano que corta os gabiões e, atrás do muro, o talude. Folga = valor obtido / valor exigido − 1; a folga do muro é a
menor de todas. O resultado não elege um vencedor: devolve a fronteira entre consumo e folga, com três pontos dela destacados.
"""
from __future__ import annotations

import copy
import itertools
import math
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

from .. import calculo as K
from .. import caso as C

MAX_MUROS = 4000
EPS = 1e-9
FAIXAS = [
    ("h", "Altura da caixa", "m", "Altura de cada fiada. Só entram alturas que dividem exatamente a altura do muro. Caixa baixa resiste mais ao corte, mas gasta mais tela."),
    ("B", "Largura da base", "m", "É a medida que mais pesa na pressão sobre o solo de fundação e no espaço ocupado."),
    ("T", "Largura do topo", "m", "Topo estreito pode escorregar sobre a junta de cima."),
    ("A", "Avanço na frente", "m", "Soma dos degraus da frente: quanto a base passa à frente do topo. Zero deixa a frente sem degraus."),
    ("s", "Degrau da frente", "m", "Recuo de cada fiada até completar o avanço, a partir da base. Não pode passar da altura da caixa: degrau maior deixa a caixa de baixo sem apoio de cima perto da face."),
    ("alfa", "Inclinação α do muro", "°", "Inclinação para dentro do terreno. Mínimo igual ao máximo deixa a medida fixa."),
]
CAMPOS = [
    ("modulo", "Múltiplo das larguras", "m", 0.5, "As larguras das fiadas são arredondadas para este múltiplo (uma versão para cima e outra para o mais próximo), para usar caixas de medida comercial. Use o do seu fornecedor."),
    ("material", "Material das caixas", "nº", 1, "Número do material na tabela do muro. O otimizador usa um só material no muro todo."),
    ("FS_red", "FS mínimo com a resistência reduzida", "", 1.5, "Exigido na ruptura do solo sob a base, nas juntas e no plano dos gabiões, com c e tan φ divididos pelo mesmo fator. 1,5 é o da NBR 11682 para nível de segurança alto."),
    ("preco_pedra", "Preço do gabião cheio", "R$/m³", None, "Pedra, montagem e enchimento, sem a tela. Em branco, as opções são comparadas pelo volume de gabião."),
    ("preco_tela", "Preço da tela", "R$/m²", None, "Preencha os dois preços ou nenhum. Com eles, a comparação passa a ser pelo custo."),
]


class Cancelado(Exception):
    pass


# ------------------------------------------------------------------ faixas
def _r(v):
    return round(v + 0.0, 4)


def sugerir(c):
    """Faixas de partida tiradas do muro atual (c normalizado). São só um começo: o usuário edita."""
    bl = c["blocos"]
    H, B, T, A = sum(b["h"] for b in bl), bl[0]["b"], bl[-1]["b"], sum(b["a"] for b in bl)
    m = 0.5
    cima, baixo = (lambda v: _r(math.ceil(v / m - EPS) * m)), (lambda v: _r(max(m, math.floor(v / m + EPS) * m)))
    hs = [h for h in (0.5, 1.0) if abs(H / h - round(H / h)) < 1e-6 and round(H / h) >= 2]
    h0, h1 = (hs[0], hs[-1]) if hs else (bl[0]["h"], bl[0]["h"])
    fx = {"h": (h0, h1), "B": (baixo(min(B, 0.5 * H)), cima(max(B, H))), "T": (T, _r(T + m)), "A": (0.0, cima(max(A, 2 * m))),
          "s": (min(m, h1), h1), "alfa": (c["inclinacao"], c["inclinacao"])}
    out = {f"{k}_{x}": v for k, (a, b) in fx.items() for x, v in (("min", a), ("max", b), ("passo", m if b > a else 0))}
    out.update({k: p for k, _, _, p, _ in CAMPOS}, resistencia_reduzida=True)
    out["material"] = bl[0]["material"]
    out["FS_red"] = c.get("plaxis", {}).get("FS_global", 1.5)
    return out


PORQUE = ("Faixas de partida: caixas de 0,50 m e 1,00 m que dividem a altura; base entre metade da altura e a altura inteira; topo do muro atual e mais "
          "0,50 m; avanço de zero até o atual, com pelo menos 1,00 m; inclinação do muro atual. Mude à vontade.")


def _faixa(o, k, rot):
    a, b = (C._num(o, f"{k}_{x}", f"otimizador, {rot} ({n})", 0) for x, n in (("min", "mínimo"), ("max", "máximo")))
    p = 0.0 if abs(b - a) < EPS and o.get(f"{k}_passo") in (None, "") else C._num(o, f"{k}_passo", f"otimizador, {rot} (passo)", 0)
    if b < a - EPS or (b > a + EPS and p <= 0):
        raise C.ErroCaso(f"otimizador: {rot} precisa de mínimo menor ou igual ao máximo e de passo maior que zero")
    n = 0 if b - a < EPS else math.floor((b - a) / p + 1e-6)
    if n > MAX_MUROS:
        raise C.ErroCaso(f"otimizador: o passo de {rot} é pequeno demais para a faixa")
    return [_r(a + i * p) for i in range(n + 1)]


def ler(o, c):
    """Opções conferidas: {"faixas", "modulo", "material", "FS_red", "precos", "resistencia_reduzida"}."""
    if not isinstance(o, dict):
        raise C.ErroCaso("otimizador: informe as faixas das medidas")
    out = {"faixas": {k: _faixa(o, k, rot.lower()) for k, rot, *_ in FAIXAS}, "resistencia_reduzida": bool(o.get("resistencia_reduzida"))}
    if min(out["faixas"][k][0] for k in "hBTs") <= 0:
        raise C.ErroCaso("otimizador: altura da caixa, base, topo e degrau têm de ser maiores que zero")
    out["modulo"] = C._num(o, "modulo", "otimizador, múltiplo das larguras", 0, True)
    out["material"] = int(C._num(o, "material", "otimizador, material", 1))
    if out["material"] > len(c["materiais"]):
        raise C.ErroCaso(f"otimizador: o material {out['material']} não existe na tabela do muro")
    out["FS_red"] = C._num(o, "FS_red", "otimizador, FS com a resistência reduzida", 1)
    ps = [o.get(k) for k in ("preco_pedra", "preco_tela")]
    vazios = [p in (None, "") for p in ps]
    if any(vazios) and not all(vazios):
        raise C.ErroCaso("otimizador: preencha os dois preços ou nenhum")
    out["precos"] = None if all(vazios) else tuple(C._num(o, k, f"otimizador, {k}", 0) for k in ("preco_pedra", "preco_tela"))
    if out["precos"] and sum(out["precos"]) <= 0:
        raise C.ErroCaso("otimizador: os dois preços não podem ser zero")
    return out


# ------------------------------------------------------------------ geração
def montar(H, h, B, T, A, s, modulo, material=1, acima=True):
    """Blocos do muro, de baixo para cima, ou o motivo (texto) de as medidas não formarem um muro."""
    n = round(H / h)
    if n < 2 or abs(n * h - H) > 1e-6:
        return "a altura da caixa não divide a altura do muro"
    if A > EPS and s > h + EPS:
        return "degrau da frente maior que a altura da caixa"
    if A + T > B + EPS:
        return "avanço e topo não cabem na base"
    if A > EPS and A > (n - 1) * s + EPS:
        return "o avanço não cabe nos degraus"
    falta, out, antes = B - A - T, [], 0.0
    for i in range(n):
        frente = min(A, i * s)
        q = falta * (1 - i / (n - 1)) / modulo             # largura a mais atrás, em múltiplos
        atras = A + T + (min(falta, (math.ceil(q - 1e-6) if acima else math.floor(q + 0.5)) * modulo) if i else falta)
        out.append({"b": _r(atras - frente), "h": h, "a": _r(frente - antes), "material": material})
        antes = frente
    return out


def gerar(H, op):
    """(muros sem repetição [(medidas, blocos)], contagem dos descartes por motivo, combinações)."""
    fx = op["faixas"]
    total = math.prod(len(v) for v in fx.values())
    if total > 50 * MAX_MUROS:
        raise C.ErroCaso(f"otimizador: {total} combinações. Diminua as faixas ou aumente os passos.")
    muros, fora = {}, {}
    for vals in itertools.product(*fx.values()):
        d = dict(zip(fx, vals))
        bl = montar(H, *(d[k] for k in ("h", "B", "T", "A", "s")), op["modulo"], op["material"])
        if isinstance(bl, str):
            fora[bl] = fora.get(bl, 0) + 1
            continue
        for m in (bl, montar(H, *(d[k] for k in ("h", "B", "T", "A", "s")), op["modulo"], op["material"], False)):
            muros.setdefault((d["alfa"], *((b["b"], b["h"], b["a"]) for b in m)), (d, m))
    if len(muros) > MAX_MUROS:
        raise C.ErroCaso(f"otimizador: {len(muros)} muros diferentes (limite {MAX_MUROS}). Diminua as faixas ou aumente os passos.")
    return list(muros.values()), fora, total


def consumo(blocos, materiais, precos=None):
    """Por metro de muro. Tela: contorno de cada fiada mais uma divisória a cada v (não conta as faces entre caixas lado a lado)."""
    V = sum(b["b"] * b["h"] for b in blocos)
    tela = sum(2 * (b["b"] + b["h"]) + b["b"] * b["h"] / materiais[b["material"] - 1]["v"] for b in blocos)
    return {"volume": V, "tela": tela, "custo": precos[0] * V + precos[1] * tela if precos else None}


# ------------------------------------------------------------------ verificações
def _item(nome, valor, exigido, folga, ok):
    return {"nome": nome, "valor": valor, "exigido": exigido, "folga": min(folga, 99.0) if math.isfinite(folga) else 99.0, "ok": bool(ok)}


def _fs(nome, v):
    return _item(nome, min(v["FS"], 999.0), v["req"], v["FS"] / v["req"] - 1, v["ok"])


def manual(bruto):
    """Verificações do cálculo manual: [itens]. ErroCaso ou ValueError se o muro não puder ser calculado."""
    r = K.calcular(C.normalizar(bruto))
    e, f = r["externa"], r["fundacao"]
    out = [_fs("Tombamento da base", e["tombamento"]), _fs("Deslizamento da base", e["deslizamento"]),
           _item("Excentricidade na base", min(f["e_rel"], 9.0), f["e_adm"], f["e_adm"] / max(f["e_rel"], 1e-6) - 1, f["ok_e"])]
    if f["R"]:
        out.append(_fs("Tensão na base", f))
    for nome, pega in (("Tombamento nas juntas", lambda j: j["tombamento"]), ("Deslizamento nas juntas", lambda j: j["deslizamento"]),
                       ("Pressão lateral nas telas", lambda j: j["interna"].get("pressao")), ("União entre blocos", lambda j: j["interna"].get("junta"))):
        vs = [pega(j) for j in r["juntas"]]
        out.append(_item(nome, 0.0, 1.0, -1.0, False) if None in vs else _fs(nome, min(vs, key=lambda v: v["FS"])))
    return out


def _para_reduzida(bruto):
    from ..plaxis import entrada, modelo
    b = copy.deepcopy(bruto)
    b["plaxis"] = {**(b.get("plaxis") or {}), "modelo_gabiao": "Mohr-Coulomb"}
    for m in b["camadas"]:                                 # sem atrito no dorso (δ = 0): valor quase nulo, porque a conta divide por ele
        m["delta"] = max(float(m["delta"]), 0.01)
    c = entrada.normalizar(b)
    return c, modelo.geometria(c)


def reduzida(bruto, fs, n):
    """Ruptura do solo sob a base, juntas e plano dos gabiões, com c e tan φ divididos pelo mesmo FS, da conta mais rápida para a mais demorada.
    Para na primeira que reprova. n: refino da procura do plano."""
    from ..plaxis import plano
    c, geo = _para_reduzida(bruto)
    out = []

    def poe(nome, v):
        out.append(_item(nome, v, fs, v / fs - 1, v >= fs))
    f = plano.fundacao(c, geo)
    poe("Ruptura do solo sob a base", f["FS"] if f else 0.0)
    if out[-1]["ok"]:
        poe("Juntas, resistência reduzida", min((j["FS"] for j in plano.juntas(c, geo)), default=0.0))
    if out[-1]["ok"]:
        p = plano.calcular(c, geo, n)
        if p:
            poe("Plano que corta os gabiões", p["FS"])
    return out


def talude(bruto):
    from ..plaxis import plano
    return plano.talude(*_para_reduzida(bruto))


def _tarefa(etapa, i, bruto, fs, n):
    try:
        return i, manual(bruto) if etapa == 1 else reduzida(bruto, fs, n)
    except (ValueError, ArithmeticError) as e:             # ErroCaso é ValueError
        return i, str(e)


# ------------------------------------------------------------------ escolha
def fronteira(ops):
    """Opções que nenhuma outra supera ao mesmo tempo em consumo e em folga, da de menor consumo para a de maior."""
    out, melhor = [], -math.inf
    for o in sorted(ops, key=lambda o: (o["x"], -o["folga"])):
        if o["folga"] > melhor + 1e-6:
            out.append(o)
            melhor = o["folga"]
    return out


def equilibrada(front):
    """Ponto da fronteira mais afastado da reta que liga as duas pontas, com consumo e folga em escala de 0 a 1: antes dele cada unidade de
    consumo compra muita folga; depois, pouca. None se nenhum ponto passa da reta."""
    if len(front) < 3:
        return None
    a, b = front[0], front[-1]
    dx, dy = b["x"] - a["x"], b["folga"] - a["folga"]
    d, o = max((((o["folga"] - a["folga"]) / dy - (o["x"] - a["x"]) / dx, o) for o in front[1:-1]), key=lambda t: t[0])
    return o if d > 1e-6 else None


def _fechar(o):
    pior = min(o["itens"], key=lambda v: v["folga"])
    o.update(folga=pior["folga"], manda=pior["nome"], ok=all(v["ok"] for v in o["itens"]))
    return o


def buscar(bruto, avisar=lambda feito, total, etapa: None, parar=lambda: False, processos=None):
    """bruto: caso como veio da tela, com bruto["otimizador"]."""
    c = C.normalizar(bruto)
    op = ler(bruto.get("otimizador"), c)
    H, t0 = round(sum(b["h"] for b in c["blocos"]), 6), time.time()
    muros, fora, total = gerar(H, op)
    if not muros:
        raise C.ErroCaso("otimizador: nenhuma combinação forma um muro. Motivos: " + "; ".join(f"{k} ({n})" for k, n in fora.items()))
    base = {k: v for k, v in bruto.items() if k != "otimizador"}

    def novo(d, bl):
        q = consumo(bl, c["materiais"], op["precos"])
        return {"medidas": d, "blocos": bl, **q, "x": q["custo"] if op["precos"] else q["volume"], "itens": [], "bruto": {**base, "blocos": bl, "inclinacao": d["alfa"]}}
    ops = [novo(d, bl) for d, bl in muros]
    atual = novo({"alfa": c["inclinacao"], "B": c["blocos"][0]["b"], "T": c["blocos"][-1]["b"], "A": sum(b["a"] for b in c["blocos"])}, copy.deepcopy(c["blocos"]))
    reprovas, erros = {}, {}
    pool = ProcessPoolExecutor(processos or max(1, min(8, (os.cpu_count() or 2) - 1)))

    def rodar(lista, etapa, nome, n=0):
        fs = [pool.submit(_tarefa, etapa, i, o["bruto"], op["FS_red"], n) for i, o in enumerate(lista)]
        for k, f in enumerate(as_completed(fs), 1):
            if parar():
                raise Cancelado("Busca cancelada.")
            i, r = f.result()
            if isinstance(r, str):
                lista[i]["erro"] = r
            elif etapa == 1:
                lista[i]["itens"] = r
            else:
                lista[i]["itens"] = [v for v in lista[i]["itens"] if v["nome"] not in {w["nome"] for w in r}] + r
            avisar(k, len(fs), nome)

    def filtrar(lista):
        bons = []
        for o in lista:
            if o.get("erro"):
                erros[o["erro"]] = erros.get(o["erro"], 0) + 1
            elif _fechar(o)["ok"]:
                bons.append(o)
            else:
                for v in o["itens"]:
                    if not v["ok"]:
                        reprovas[v["nome"]] = reprovas.get(v["nome"], 0) + 1
        return bons
    try:
        rodar([atual, *ops], 1, "cálculo manual")
        bons = filtrar(ops)
        passam_manual = len(bons)
        if op["resistencia_reduzida"]:
            rodar(([] if atual.get("erro") else [atual]) + bons, 2, "ruptura do solo sob a base, juntas e plano dos gabiões", 10)
            bons = filtrar(bons)
            while True:                                    # os da fronteira são refeitos com a procura fina do plano
                refazer = [o for o in fronteira(bons) if not o.get("fino")]
                if not refazer:
                    break
                rodar(refazer, 2, "refino das opções escolhidas", 24)
                for o in refazer:
                    o["fino"] = True
                fora_agora = [o for o in refazer if o.get("erro") or not _fechar(o)["ok"]]
                filtrar(fora_agora)
                bons = [o for o in bons if not any(o is x for x in fora_agora)]
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    front = fronteira(bons)
    for i, o in enumerate(front, 1):
        o["n"] = i
        o["ganho"] = (o["folga"] - front[i - 2]["folga"]) / (o["x"] - front[i - 2]["x"]) if i > 1 else None
        o["limites"] = [rot.lower() for k, rot, *_ in FAIXAS if k != "h" and len(op["faixas"][k]) > 1 and abs(o["medidas"][k] - op["faixas"][k][-1]) < EPS and not (k == "s" and not o["medidas"]["A"])]
    eq = equilibrada(front)
    destaque = {"economica": front[0]["n"], "equilibrada": eq["n"] if eq else None, "conservadora": front[-1]["n"]} if front else {}
    if not atual.get("erro"):
        _fechar(atual)
    tal = talude(bruto) if op["resistencia_reduzida"] else None
    limpa = lambda o: {k: v for k, v in o.items() if k not in ("bruto", "fino")}  # noqa: E731
    return {"H": H, "combinacoes": total, "muros": len(ops), "descartes": fora, "passam_manual": passam_manual, "passam": len(bons), "reprovas": reprovas, "erros": erros,
            "opcoes": [limpa(o) for o in front], "nuvem": [(o["x"], o["folga"]) for o in bons], "destaque": destaque, "atual": limpa(atual),
            "resistencia_reduzida": op["resistencia_reduzida"], "FS_red": op["FS_red"], "precos": op["precos"], "faixas": op["faixas"], "modulo": op["modulo"],
            "talude": {**tal, "ok": tal["FS"] >= op["FS_red"]} if tal else None, "R": c["R"], "materiais": c["materiais"], "nome": c["nome"], "obra": c["obra"], "segundos": time.time() - t0}

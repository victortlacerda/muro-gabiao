"""Muro de gabião no PLAXIS 2D: geometria do modelo (regiões, contatos, fases) e montagem pela API.

Mesmos eixos de calculo.py: origem no canto de baixo da frente do bloco 1, x para dentro do terreno, y para cima.
A fase inicial tem só o terreno abaixo da base; depois sobem os blocos com o reaterro, o talude acima da crista, a
sobrecarga e, por fim, a fase Safety (redução de c e φ).
"""
from __future__ import annotations

import json
import math
import os
import time

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from .. import calculo as K
from .. import terreno as T
from .api import ErroPlaxis, achar, ativar, definir, nome_de, opcional, tentar, valor
from .entrada import FASES, MALHAS

TOL = 1e-6


def _poligonos(g):
    return [q for q in getattr(g, "geoms", [g]) if q.geom_type == "Polygon" and q.area > 1e-5]


def _pts(q):
    pts = []
    for x, y in list(q.exterior.coords)[:-1]:
        a = (round(x, 4) + 0.0, round(y, 4) + 0.0)
        if not pts or math.dist(a, pts[-1]) > 1e-3:
            pts.append(a)
    if len(pts) > 1 and math.dist(pts[0], pts[-1]) <= 1e-3:
        pts.pop()
    return pts


def _com_vertices(a, b, vertices):
    """[a, ..., b] com os vértices vizinhos que ficam sobre o trecho. Sem eles, o arredondamento deixa o vértice do vizinho a
    centésimos de milímetro da reta: abre uma fresta e a Interface do PLAXIS encosta no vazio."""
    seg = LineString([a, b])
    meio = {v for v in vertices if math.dist(v, a) > 1e-3 and math.dist(v, b) > 1e-3 and seg.distance(Point(v)) < 1e-3}
    return [a, *sorted(meio, key=lambda v: math.dist(a, v)), b]


def _cargas(regioes, ter):
    """Trechos da sobrecarga entre vértices seguidos do solo na superfície: usa os pontos já arredondados dos polígonos, porque
    uma Line load fora da malha por décimos de milímetro é ignorada pelo PLAXIS sem aviso."""
    sup = LineString(ter)
    vs = {p for r in regioes for p in r["pts"] if sup.distance(Point(p)) < 1e-3}
    vs = sorted(vs, key=lambda p: sup.project(Point(p)))
    return [(a, b) for a, b in zip(vs, vs[1:]) if b[0] - a[0] > 1e-3]


def geometria(c):
    """Tudo o que o modelo precisa, em metros: contorno, regiões por fase, contatos (Interfaces) e sobrecarga."""
    p, g = c["plaxis"], K.geometria(c)
    n = len(g)
    topo, pe = g[-1]["pts"][2], g[0]["pts"][1]
    H = topo[1] - pe[1]
    rel = T.relativos(c["terreno"])[0]
    xmin = min(q[0] for b in g for q in b["pts"]) - p["k_frente"] * H
    xmax = max(pe[0], topo[0] + (rel[-1][0] if rel else 0)) + p["k_tras"] * H
    ymin = min(pe[1], 0) - p["k_fundo"] * H
    ter = [topo] + [(x, y + topo[1]) for x, y in T.perfil(c["terreno"], topo[0], xmax)]
    ymax = max(y for _, y in ter)
    if min(y for _, y in ter) <= pe[1]:
        raise ValueError("O terreno atrás do muro desce até a base; não sobra solo para o modelo.")
    muro = unary_union([Polygon(b["pts"]).buffer(0) for b in g])
    costas = [q for b in g for q in (b["pts"][1], b["pts"][2])]
    frente = [q for b in g for q in (b["pts"][0], b["pts"][3])]
    faixas = [(cm["nome"], topo[1] - z0 if i else math.inf, topo[1] - z1) for i, (z0, z1, cm) in enumerate(K.camadas_z(c))]

    regioes = []

    def solo(area, fase):
        for i, (_, s, b) in enumerate(faixas):
            corte = area.intersection(box(xmin - 1, max(b, ymin - 1), xmax + 1, min(s, ymax + 1)))
            regioes.extend({"tipo": "solo", "mat": i, "fase": fase, "pts": _pts(q)} for q in _poligonos(corte))
    # fase inicial: terreno abaixo da base, com o fundo da escavação na inclinação do muro
    solo(Polygon([(xmin, 0), (0, 0), pe, (xmax, pe[1]), (xmax, ymin), (xmin, ymin)]), 0)
    uma = p["fases"] == FASES[1]
    atras = Polygon([pe, *costas[1:], *ter[1:], (xmax, pe[1])]).buffer(0).difference(muro)
    y0 = pe[1]
    for k, b in enumerate(g):
        f = 1 if uma else k + 1
        regioes.append({"tipo": "bloco", "mat": c["blocos"][k]["material"] - 1, "fase": f, "pts": [(round(x, 4) + 0.0, round(y, 4) + 0.0) for x, y in b["pts"]], "bloco": k + 1})
        y1 = b["pts"][2][1]
        solo(atras.intersection(box(xmin, y0, xmax, y1)), f)
        y0 = y1
    fases = ["muro e reaterro"] if uma else [f"bloco {k + 1} e reaterro" for k in range(n)]
    if ymax > topo[1] + TOL:
        fases.append("terreno acima da crista")
        solo(atras.intersection(box(xmin, topo[1], xmax, ymax + 1)), len(fases))
    tem_frente = p["frente"] == "incluir" and c["D_frente"] > 0
    if tem_frente:                                       # a terra da frente entra com o reaterro do muro pronto
        fases.append("terra na frente do muro")
        area = Polygon([(xmin, 0), *frente, (frente[-1][0], frente[-1][1]), (xmin, frente[-1][1])]).buffer(0)
        solo(area.intersection(box(xmin, 0, xmax, c["D_frente"])).difference(muro), len(fases))

    # contatos: base, juntas, costas e degraus de trás (cortados nas trocas de camada)
    cont = []

    def contato(tipo, a, b, fase, **kw):
        if math.dist(a, b) > 1e-3:
            cont.append({"tipo": tipo, "a": tuple(round(v, 4) + 0.0 for v in a), "b": tuple(round(v, 4) + 0.0 for v in b), "fase": fase, **kw})
    base_mat = c["camadas"].index(K.solo_da_base(c, H))
    contato("base", g[0]["pts"][0], g[0]["pts"][1], 1, mat=base_mat)
    for k in range(1, n):
        contato("junta", g[k]["pts"][0], g[k]["pts"][1], 1 if uma else k + 1, junta=k, mat=c["blocos"][k - 1]["material"] - 1)

    def nas_costas(a, b, fase, bloco):
        """bloco: o que recebe a pressão. Cada pedaço fica numa camada só."""
        ls = LineString([a, b])
        for i, (_, s, inf) in enumerate(faixas):
            q = ls.intersection(box(xmin - 1, max(inf, ymin - 1), xmax + 1, min(s, ymax + 1)))
            if q.geom_type == "LineString" and q.length > 1e-3 and not any(
                    math.dist(z["a"], q.coords[0]) + math.dist(z["b"], q.coords[-1]) < 1e-3 for z in cont):
                u, v = q.coords[0], q.coords[-1]
                contato("costas", u, v, fase, mat=i, bloco=bloco)
    for k, b in enumerate(g):
        nas_costas(b["pts"][1], b["pts"][2], 1 if uma else k + 1, k + 1)
        if k + 1 < n:
            nas_costas(b["pts"][2], g[k + 1]["pts"][1], 1 if uma else k + 2, k + 1)
    vertices = {q for r in regioes for q in r["pts"]} | {q for z in cont for q in (z["a"], z["b"])}
    for r in regioes:
        r["pts"] = [q for a, b in zip(r["pts"], r["pts"][1:] + r["pts"][:1]) for q in _com_vertices(a, b, vertices)[:-1]]
    for z in cont:
        z["pts"] = _com_vertices(z["a"], z["b"], vertices)
    cargas = []
    if c["q"]:
        fases.append("sobrecarga")
        cargas = _cargas(regioes, ter)
    return {"contorno": [round(v, 4) for v in (xmin, ymin, xmax, ymax)], "H": H, "terreno": ter, "regioes": regioes,
            "contatos": cont, "cargas": cargas, "fases": fases, "fase_carga": len(fases) if cargas else None,
            "blocos": [[list(q) for q in b["pts"]] for b in g], "fundo": [(xmin, 0), (0, 0), pe, (xmax, pe[1])], "tem_frente": tem_frente}


def qy(q, a, b):
    """qy da Line load no trecho de a a b. O PLAXIS conta a carga por metro da linha e a sobrecarga q é por metro na horizontal:
    em trecho com inclinação β, qy = −q·cos β."""
    return -q * abs(b[0] - a[0]) / math.dist(a, b)


def materiais(c):
    """Conjuntos de dados (Material sets) com os nomes do PLAXIS: solos, gabiões e contatos."""
    p, out = c["plaxis"], []
    for i, m in enumerate(c["camadas"]):
        out.append({"id": f"S{i + 1}", "nome": m["nome"], "uso": "solo", "modelo": "Mohr-Coulomb", "gammaUnsat": m["gamma"], "gammaSat": m["gamma_sat"],
                    "ERef": m["E"] * 1000, "nu": m["nu"], "cRef": m["c_modelo"], "phi": m["phi"], "psi": m["psi"]})
    for i, m in enumerate(c["materiais"]):
        d = {"id": f"G{i + 1}", "nome": m["nome"], "uso": "gabião", "modelo": p["modelo_gabiao"], "gammaUnsat": m["gamma"], "gammaSat": m["gamma"],
             "ERef": p["E_gabiao"] * 1000, "nu": p["nu_gabiao"]}
        if p["modelo_gabiao"] == "Mohr-Coulomb":
            d.update(cRef=c["gabioes"][i]["c_ref"], phi=m["phi"], psi=p["psi_gabiao"], TensileStrength=c["gabioes"][i]["sigt"])
        out.append(d)
    for i, m in enumerate(c["camadas"]):                 # contato muro-solo: resistência e rigidez reduzidas por Rinter
        r = m["Rinter"]
        out.append({"id": f"IC{i + 1}", "nome": f"Costas {m['nome']}", "uso": "Interface das costas", "modelo": "Mohr-Coulomb", "gammaUnsat": m["gamma"],
                    "gammaSat": m["gamma_sat"], "ERef": r * r * m["E"] * 1000, "nu": m["nu"], "cRef": r * m["c_modelo"], "phi": m["delta"], "psi": 0.0})
    b = K.solo_da_base(c, K.geometria(c)[-1]["pts"][2][1] - K.geometria(c)[0]["pts"][1][1])
    solo = c["contato"]["modo"] == "solo"
    out.append({"id": "IB", "nome": "Base do muro", "uso": "Interface da base", "modelo": "Mohr-Coulomb", "gammaUnsat": b["gamma"], "gammaSat": b["gamma_sat"],
                "ERef": b["E"] * 1000, "nu": b["nu"], "cRef": b["c_modelo"] if solo else c["contato"]["a"],
                "phi": b["phi"] if solo else c["contato"]["psi"], "psi": 0.0})
    for i, m in enumerate(c["materiais"]):
        out.append({"id": f"IJ{i + 1}", "nome": f"Junta {m['nome']}", "uso": "Interface das juntas", "modelo": "Mohr-Coulomb", "gammaUnsat": m["gamma"],
                    "gammaSat": m["gamma"], "ERef": p["R_junta"] ** 2 * p["E_gabiao"] * 1000, "nu": p["nu_gabiao"], "cRef": p["c_junta"],
                    "phi": c["gabioes"][i]["phi_junta"], "psi": 0.0})
    return out


def material_do(item):
    if "junta" in item:
        return f"IJ{item['mat'] + 1}"
    return {"base": "IB", "costas": f"IC{item['mat'] + 1}", "bloco": f"G{item['mat'] + 1}", "solo": f"S{item['mat'] + 1}"}[item["tipo"]]


class Montador:
    def __init__(self, s_i, g_i, avisar=print):
        self.s_i, self.g_i, self.avisar, self.log, self.nomes = s_i, g_i, avisar, [], {}

    def _material(self, m):
        g, log = self.g_i, self.log
        mat = g.soilmat()
        definir(log, mat, "Identification", f"{m['id']} {m['nome']}")
        mc = m["modelo"] == "Mohr-Coulomb"
        tentar(log, "SoilModel", lambda: mat.setproperties("SoilModel", 2 if mc else 1))
        tentar(log, "DrainageType", lambda: mat.setproperties("DrainageType", "Drained"))
        for k in ("gammaUnsat", "gammaSat", "ERef", "nu") + (("cRef", "phi", "psi") if mc else ()):
            definir(log, mat, k, float(m[k]))
        if "TensileStrength" in m:                       # o padrão do PLAXIS é Tension cut-off com σt = 0, que tira do gabião a tração da tela
            definir(log, mat, "TensionCutOff", True)
            definir(log, mat, "TensileStrength", float(m["TensileStrength"]))
        return mat

    def construir(self, c, geo, titulo):
        g, log, p = self.g_i, self.log, c["plaxis"]
        self.s_i.new()
        tentar(log, "Plane strain, 15-Noded", lambda: g.setproperties("ModelType", "Plane strain", "ElementType", "15-Noded"))
        tentar(log, "unidades", lambda: g.setproperties("UnitForce", "kN", "UnitLength", "m", "UnitTime", "day", "WaterWeight", 10.0))
        opcional(log, "título", lambda: g.setproperties("Title", titulo))
        x0, y0, x1, y1 = geo["contorno"]
        g.SoilContour.initializerectangular(x0, y0, x1, y1)
        mats = {m["id"]: self._material(m) for m in materiais(c)}
        g.gotostructures()
        clusters = []
        for r in geo["regioes"]:
            s = achar(g.polygon(*r["pts"]), "Soil")
            m = mats[material_do(r)]
            tentar(log, "Material do cluster", lambda s=s, m=m: s.setproperties("Material", m), lambda s=s, m=m: g.setmaterial(s, m))
            clusters.append((r["fase"], s))
        contatos = []
        for q in geo["contatos"]:
            m, nomes = mats[material_do(q)], []
            for a, b in zip(q["pts"], q["pts"][1:]):
                it = achar(g.posinterface(a, b), "Interface")
                definir(log, it, "MaterialMode", "Custom")
                tentar(log, "Material da Interface", lambda it=it, m=m: it.setproperties("Material", m), lambda it=it, m=m: setattr(it, "Material", m))
                contatos.append((q["fase"], it))
                nomes.append(nome_de(it))
            self.nomes.setdefault("contatos", []).append(nomes)
        cargas = []
        for a, b in geo["cargas"]:
            ln = achar(g.lineload(a, b), "LineLoad")
            v = qy(c["q"], a, b)
            definir(log, ln, "qy_start", v)
            opcional(log, "qy_end", lambda ln=ln, v=v: definir(log, ln, "qy_end", v))
            cargas.append(ln)
        g.gotoflow()                                     # muro drenado: nível d'água no fundo do modelo
        wl = g.waterlevel((x0, y0), (x1, y0))
        wl = wl[0] if isinstance(wl, (list, tuple)) else wl
        g.gotomesh()
        tentar(log, "Mesh", lambda: g.mesh(MALHAS[p["malha"]]))
        g.gotostages()
        fi = g.InitialPhase
        definir(log, fi, "DeformCalcType", "Gravity loading")
        tentar(log, "GlobalWaterLevel", lambda: g.Water.GlobalWaterLevel.__setitem__(fi, wl), lambda: g.setglobalwaterlevel(wl, fi))
        for f, s in clusters:
            if f == 0:
                ativar(log, g, s, fi, "terreno de fundação")
        self.fases, ant = [("Initial phase", fi)], fi
        for k, nome in enumerate(geo["fases"], 1):
            f = self._fase(ant, f"F{k:02d} {nome}", p["passos"], k == 1)
            for fase, s in clusters:
                if fase == k:
                    ativar(log, g, s, f, "cluster")
            for fase, it in contatos:
                if fase == k:
                    ativar(log, g, it, f, "Interface")
            if k == geo["fase_carga"]:
                for ln in cargas:
                    ativar(log, g, ln, f, "Line load")
            ant = f
        f = self._fase(ant, f"F{len(geo['fases']) + 1:02d} Safety", p["passos_safety"], True)
        definir(log, f, "DeformCalcType", "Safety")
        definir(log, f.Deform, "UseDefaultIterationParams", False)
        self.passos_safety = p["passos_safety"]
        definir(log, f.Deform, "MaxSteps", p["passos_safety"])      # de novo: trocar para Safety devolve Max steps a 100
        n = min(p["passos_safety"], 40)                  # passos guardados para a curva do ΣMsf (cerca de 4 MB cada um)
        opcional(log, "MaxStepsStored", lambda: f.setproperties("MaxStepsStored", n), lambda: setattr(f, "MaxStepsStored", n))

    def _fase(self, anterior, ident, passos, zerar):
        f, log = self.g_i.phase(anterior), self.log
        definir(log, f, "Identification", ident)
        opcional(log, "UseDefaultIterationParams", lambda: f.Deform.setproperties("UseDefaultIterationParams", False))
        opcional(log, "MaxSteps", lambda: f.Deform.setproperties("MaxSteps", passos))
        if zerar:
            opcional(log, "ResetDisplacementsToZero", lambda: f.Deform.setproperties("ResetDisplacementsToZero", True))
        self.fases.append((ident, f))
        return f

    def calcular(self):
        t0, saida, sem_arco, tentativas = time.time(), [], set(), 0
        self.g_i.calculate()
        # "Load advancement procedure fails, try manual control" (LogInfo 103) é falha do avanço automático da carga, não ruptura.
        # Reference Manual 2D, 7.8.2: recalcular a fase com o Arc-length control desligado; aqui também com passos de
        # carga pequenos (Max load fraction per step 0,02), porque no PLAXIS real só desligar não bastou. Ruptura (LogInfo 111) não passa por aqui.
        while True:
            ruim = next(((n, f) for n, f in self.fases if str(valor(getattr(f, "CalculationResult", None))) not in ("1", "OK", "True")), None)
            if not ruim or ruim[0] in sem_arco or ruim[0].endswith("Safety") or str(valor(ruim[1].LogInfo)) != "103":
                break
            self.avisar(f"Recalculando a fase {ruim[0]} com o Arc-length control desligado e passos de carga menores…")
            definir(self.log, ruim[1].Deform, "UseDefaultIterationParams", False)
            definir(self.log, ruim[1].Deform, "ArcLengthControl", "Off")
            definir(self.log, ruim[1].Deform, "MaxLoadFractionPerStep", 0.02)
            sem_arco.add(ruim[0])
            k = next(i for i, (n, _) in enumerate(self.fases) if n == ruim[0])
            for _, f in self.fases[k:]:                  # a fase refeita e as que dependem dela
                definir(self.log, f, "ShouldCalculate", True)
            self.g_i.calculate()
        # LogInfo 110: os passos da Safety acabaram e só o último não atingiu a precisão. O Reference Manual 2D (Calculation warning and
        # errors) manda aumentar Max steps. O ΣMsf só vale depois de um cálculo que termina sem esse aviso.
        ident, f = self.fases[-1]
        while tentativas < 3 and ident.endswith("Safety") and str(valor(f.LogInfo)) == "110":
            tentativas += 1
            self.passos_safety = math.ceil(self.passos_safety * 1.5)
            self.avisar(f"Recalculando a fase {ident} com Max steps {self.passos_safety}: o último passo não atingiu a precisão…")
            definir(self.log, f.Deform, "MaxSteps", self.passos_safety)
            definir(self.log, f, "ShouldCalculate", True)
            self.g_i.calculate()
        for ident, f in self.fases:
            r = {"fase": ident, "ok": str(valor(getattr(f, "CalculationResult", None))) in ("1", "OK", "True"), "sem_arco": ident in sem_arco}
            r["LogInfo"] = opcional(self.log, "LogInfo", lambda f=f: str(valor(f.LogInfo)))
            if ident.endswith("Safety"):
                if tentativas:
                    r["passos_refeita"] = self.passos_safety
                r["SumMsf"] = opcional(self.log, "SumMsf", lambda f=f: float(valor(f.Reached.SumMsf)))
            saida.append(r)
        return saida, round(time.time() - t0, 1)


def rodar(s_i, g_i, c, pasta, avisar=print):
    """Monta, calcula e salva em pasta/muro.p2dx. Devolve o registro (também em pasta/modelo_info.json)."""
    os.makedirs(pasta, exist_ok=True)
    proj = os.path.abspath(os.path.join(pasta, "muro.p2dx"))
    geo, m = geometria(c), Montador(s_i, g_i, avisar)
    info = {"projeto": proj, "geo": geo, "materiais": materiais(c), "ok": False}
    try:
        avisar("Montando o modelo no PLAXIS…")
        m.construir(c, geo, c["nome"])
        tentar(m.log, "salvar", lambda: g_i.save(proj), lambda: s_i.save(proj))
        avisar(f"Calculando {len(m.fases)} fases no PLAXIS…")
        info["fases"], info["tempo_s"] = m.calcular()
        tentar(m.log, "salvar resultados", lambda: g_i.save(proj), lambda: s_i.save(proj))
        ruim = next((f for f in info["fases"] if not f["ok"]), None)
        info["ok"] = ruim is None
        info["FS"] = info["fases"][-1].get("SumMsf")
        if ruim:
            info["erro"] = (f"A fase \"{ruim['fase']}\" não terminou no PLAXIS (LogInfo {ruim['LogInfo']}). "
                            + ("O solo ou o muro rompe nesta etapa: confira a geometria, a resistência dos materiais e a Coesão mínima do solo."
                               if ruim["LogInfo"] in ("101", "111") else "Veja a mensagem da fase no PLAXIS."))
    except Exception as e:  # noqa: BLE001 - a API levanta tipos variados
        info["erro"] = f"{type(e).__name__}: {e}"[:1500]
    info["nomes"], info["log_api"] = m.nomes, m.log
    with open(os.path.join(pasta, "modelo_info.json"), "w", encoding="utf-8") as fh:
        json.dump(info, fh, ensure_ascii=False, indent=1, default=str)
    if not info["ok"]:
        raise ErroPlaxis(info["erro"])
    return info

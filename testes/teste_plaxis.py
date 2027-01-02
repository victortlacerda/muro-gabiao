"""Programa do PLAXIS sem o PLAXIS: geometria do modelo, contas próprias e o fluxo inteiro com um plxscripting falso."""
import copy
import json
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ / "testes" / "fakes"), str(RAIZ)]
os.environ["MURO_GABIAO_RESULTADOS"] = tempfile.mkdtemp(prefix="gabiao_teste_")
os.environ["PLAXIS_PASSWORD"] = "teste"

from shapely.geometry import LineString, Point, Polygon  # noqa: E402
from shapely.ops import unary_union  # noqa: E402

from gabiao import calculo as K  # noqa: E402
from gabiao.caso import ErroCaso  # noqa: E402
from gabiao.plaxis import entrada as E, extrair as X, fluxo as F, modelo as M, plano as P, verificar as V  # noqa: E402

CASO = json.loads((RAIZ / "testes" / "casos" / "exemplo_6m.json").read_text(encoding="utf-8"))
TERRENOS = [{"terreno_tipo": "horizontal"}, {"terreno_tipo": "inclinado sem fim", "omega": 15}, {"terreno_tipo": "inclinado e horizontal", "omega": 25, "h_omega": 2},
            {"terreno_tipo": "horizontal, inclinado e horizontal", "terreno_a": 2, "omega": 25, "h_omega": 2},
            {"terreno_tipo": "dois taludes com berma", "omega": 25, "h_omega": 1.5, "berma_b": 2, "omega2": 20, "h_omega2": 1},
            {"terreno_tipo": "descendo e horizontal", "omega": 15, "h_omega": 1}, {"terreno_tipo": "poligonal (pontos)", "terreno_pts": "2 1; 4 0,5; 8 2"}]
MUROS = {"tras": [(3.5, 0), (2.5, 0), (1.5, 0), (1, 0)], "frente": [(3.5, 0), (2.5, 1), (1.5, 1), (1, .5)], "dois": [(3.5, 0), (2.5, .5), (1.5, .5), (1, .25)], "reto": [(2, 0)] * 4}


def caso(**kw):
    c = copy.deepcopy(CASO)
    c.update(kw)
    return c


class Geometria(unittest.TestCase):
    def test_cobre_o_dominio_sem_sobrepor(self):
        for muro in MUROS.values():
            for t in TERRENOS:
                for alfa in (0, 6):
                    for fr in E.FRENTE:
                        c = E.normalizar(caso(blocos=[{"b": b, "h": 1, "a": a, "material": 1} for b, a in muro], terreno=t, inclinacao=alfa, plaxis={"frente": fr}))
                        g = M.geometria(c)
                        ps = [Polygon(r["pts"]) for r in g["regioes"]]
                        u = unary_union(ps)
                        onde = (muro, t["terreno_tipo"], alfa, fr)
                        self.assertTrue(all(p.is_valid for p in ps), onde)
                        self.assertLess(sum(p.area for p in ps) - u.area, 5e-3, onde)
                        self.assertEqual(u.geom_type, "Polygon", onde)
                        self.assertLess(sum(Polygon(i).area for i in u.interiors), 5e-3, onde)
                        self.assertEqual({r["fase"] for r in g["regioes"]} | ({g["fase_carga"]} if g["cargas"] else set()), set(range(len(g["fases"]) + 1)), onde)
                        # a sobrecarga cobre a superfície toda e cada trecho é uma aresta do solo
                        self.assertAlmostEqual(sum(b[0] - a[0] for a, b in g["cargas"]), g["terreno"][-1][0] - g["terreno"][0][0], delta=2e-3, msg=str(onde))
                        arestas = {frozenset(e) for r in g["regioes"] for e in zip(r["pts"], r["pts"][1:] + r["pts"][:1])}
                        self.assertTrue(all(frozenset(q) in arestas for q in g["cargas"]), onde)
                        # vizinhos usam os mesmos vértices: um vértice quase sobre a aresta do vizinho abre fresta e a Interface fica no vazio
                        vs = {q for r in g["regioes"] for q in r["pts"]}
                        for e in arestas:
                            a, b = tuple(e)
                            s = LineString([a, b])
                            self.assertFalse([v for v in vs - e if s.distance(Point(v)) < 1e-3], onde)
                        for z in g["contatos"]:      # e cada pedaço de Interface fica entre duas regiões
                            for e in zip(z["pts"], z["pts"][1:]):
                                lados = [r for r in g["regioes"] if frozenset(e) in {frozenset(k) for k in zip(r["pts"], r["pts"][1:] + r["pts"][:1])}]
                                self.assertEqual(len(lados), 2, (onde, z))
                        # cada fase só apoia em terreno que já existe
                        for f in range(1, len(g["fases"]) + 1):
                            novo = [Polygon(r["pts"]) for r in g["regioes"] if r["fase"] <= f]
                            self.assertEqual(unary_union(novo).buffer(1e-3).geom_type, "Polygon", onde)
                        # contatos: cobrem todas as costas, a base e as juntas
                        costas = sum(math.dist(q["a"], q["b"]) for q in g["contatos"] if q["tipo"] == "costas")
                        bl = K.geometria(c)
                        linha = [p for b in bl for p in (b["pts"][1], b["pts"][2])]
                        self.assertAlmostEqual(costas, LineString(linha).length, delta=0.01, msg=str(onde))

    def test_uma_fase_so(self):
        g = M.geometria(E.normalizar(caso(plaxis={"fases": E.FASES[1]})))
        self.assertEqual(g["fases"], ["muro e reaterro", "sobrecarga"])


class Contas(unittest.TestCase):
    def test_coesao_da_tela_confere_com_o_artigo(self):
        """Grodecki (2025): φ = 40°, εa = 0,07, ft = 20 kN/m, d = 0,5 m → cr = 50 kPa."""
        c = caso(materiais=[{"nome": "G", "gamma": 22, "phi": 40, "c": 0, "Rt": 20, "v": 0.5, "Rs": 20}])
        self.assertAlmostEqual(E.normalizar(c)["gabioes"][0]["cr"], 50, delta=1)

    def test_entradas(self):
        c = caso()
        c["camadas"][0]["delta"] = 0
        with self.assertRaises(ErroCaso):
            E.normalizar(c)
        with self.assertRaises(ErroCaso):
            E.normalizar(caso(plaxis={"E_gabiao": ""}))
        n = E.normalizar(caso())
        self.assertAlmostEqual(n["camadas"][0]["Rinter"], math.tan(math.radians(20)) / math.tan(math.radians(30)))
        self.assertEqual([m["psi"] for m in n["camadas"]], [0, 2])

    def test_integral_e_media_dos_nos_repetidos(self):
        p = X.perfil_contato([(0, 0, -100, 5), (1, 0, -80, 5), (1, 0, -60, 5), (2, 0, -40, 5), (1, 1, -999, 0)], (0, 0), (2, 0))
        self.assertEqual([q[1] for q in p], [100, 70, 40])
        N, T, m = V.integrar(p)
        self.assertAlmostEqual(N, 140)
        self.assertAlmostEqual(T, 10)
        self.assertAlmostEqual(m, 120)                   # ∫(100 − 30s)·s ds de 0 a 2

    def test_tracao_da_tela(self):
        def st(**p):
            return E.normalizar(caso(plaxis=p))["gabioes"][0]
        self.assertAlmostEqual(st()["sigt"], min(40 / 1, st()["apice"]))
        self.assertEqual(st(sigt_gabiao=0)["sigt"], 0)
        self.assertEqual(st(sigt_gabiao=1e6)["sigt"], st()["apice"])
        g = next(m for m in M.materiais(E.normalizar(caso())) if m["id"] == "G1")
        self.assertAlmostEqual(g["TensileStrength"], st()["sigt"])

    def test_plano_inclinado(self):
        """Fator de Davis, equilíbrio das forças no plano e crescimento do FS com a coesão."""
        k, t = P.davis(35, 0)
        self.assertAlmostEqual(k, math.cos(math.radians(35)))
        self.assertAlmostEqual(t, math.sin(math.radians(35)))                  # ψ = 0: tan φ* = sen φ
        self.assertAlmostEqual(P.davis(35, 35)[0], 1)
        c = E.normalizar(caso(plaxis={}))
        r = P.calcular(c, M.geometria(c))
        a = math.radians(r["alfa"])
        self.assertAlmostEqual(r["T"], r["W"] * math.sin(a) + r["P"] * math.cos(a), delta=1e-6)
        self.assertAlmostEqual(r["FS"], (r["N"] * r["tan"] + r["cL"]) / r["T"], delta=1e-3)
        forte = E.normalizar(caso(plaxis={"c_gabiao": 90}))
        self.assertGreater(P.calcular(forte, M.geometria(forte))["FS"], r["FS"])
        self.assertIsNone(P.calcular(E.normalizar(caso(plaxis={"modelo_gabiao": "Linear Elastic"})), None))

    def test_fundacao_e_talude(self):
        """Capacidade de carga: a carga iguala a resistência no FS achado, com N_q e N_c da tabela (φ = 30°: 18,40 e 30,14)."""
        c = E.normalizar(caso(plaxis={}))
        g = M.geometria(c)
        f = P.fundacao(c, g)
        self.assertAlmostEqual(f["qu"] * f["Bl"], f["N"], delta=1e-3 * f["N"])
        Nq = math.exp(math.pi * math.tan(math.radians(30))) * 3
        self.assertAlmostEqual(Nq, 18.40, 2)
        t = math.radians(f["phi"])
        self.assertAlmostEqual(f["Nc"], (math.exp(math.pi * math.tan(t)) * math.tan(math.pi / 4 + t / 2) ** 2 - 1) / math.tan(t), 6)
        self.assertAlmostEqual(f["FS"], 1.21, delta=0.02)                       # as rodadas reais deram 1,22 com a mesma base
        larga = copy.deepcopy(CASO)
        larga["blocos"][0]["b"] += 1.5
        c2 = E.normalizar({**larga, "plaxis": {}})
        self.assertGreater(P.fundacao(c2, M.geometria(c2))["FS"], f["FS"])
        self.assertIsNone(P.talude(c, g))
        b = json.loads((RAIZ / "testes" / "casos" / "exemplo_berma.json").read_text(encoding="utf-8"))
        c3 = E.normalizar(b)
        self.assertAlmostEqual(P.talude(c3, M.geometria(c3))["FS"], math.tan(math.radians(30)) / math.tan(math.radians(25)), delta=1e-3)

    def test_juntas_reduzidas(self):
        """Equilíbrio na junta no FS achado; bloco de cima mais largo e mais pesado dá FS maior."""
        c = E.normalizar(caso(plaxis={}))
        js = P.juntas(c, M.geometria(c))
        self.assertEqual([j["junta"] for j in js], [1, 2, 3, 4, 5])
        for j in js:
            self.assertAlmostEqual(j["FS"], (j["N"] * j["tan"] + j["cL"]) / j["T"], delta=1e-3)
        larga = copy.deepcopy(CASO)
        for b in larga["blocos"]:
            b["b"] += 1
        c2 = E.normalizar({**larga, "plaxis": {}})
        self.assertGreater(P.juntas(c2, M.geometria(c2))[-1]["FS"], js[-1]["FS"])

    def test_ruptura_local(self):
        self.assertTrue(V.ruptura_local([(min(k, 5), 1.5) for k in range(20)]))
        self.assertFalse(V.ruptura_local([(k, 1.5) for k in range(20)]))

    def test_ruptura_que_muda_de_lugar(self):
        anda = [(.1, 1.0), (4, 1.3), (20, 1.71), (38, 1.72), (105, 1.726), (208, 1.73), (257, 1.725)]
        self.assertEqual(V._mudou([*anda, (258.3, 1.596), (258.4, 1.617), (258.5, 1.612), (258.6, 1.611), (258.7, 1.613)]), 1.73)
        self.assertIsNone(V._mudou([*anda, (400, 1.725), (600, 1.726)]))
        self.assertIsNone(V._mudou([(.1, 1.0), (5, 1.4), (8, 1.45), (20, 1.42), (60, 1.41), (200, 1.41)]))   # pico e patamar com o muro andando

    def test_empuxo_nas_costas_aponta_para_a_frente_e_para_baixo(self):
        c = E.normalizar(caso(inclinacao=0))
        g = M.geometria(c)
        ct = {str(i): [(0, 10, 0), (math.dist(q["a"], q["b"]), 10, 0)] for i, q in enumerate(g["contatos"]) if q["tipo"] == "costas"}
        Fh, Fv = V._costas(g, ct, 1)
        self.assertAlmostEqual(Fh, 60, places=2)         # 10 kPa × 6 m
        self.assertAlmostEqual(Fv, 25, places=2)         # 10 kPa × (3,5 − 1,0) m de degraus


class Fluxo(unittest.TestCase):
    def test_sobrecarga_em_trecho_inclinado(self):
        """A força total das Line loads, por metro de linha, é q vezes a extensão horizontal carregada."""
        for nome, inclinado in (("exemplo_berma", True), ("exemplo_degraus_frente", True), ("exemplo_6m", False)):
            c = E.normalizar(json.loads((RAIZ / "exemplos" / f"{nome}.json").read_text(encoding="utf-8")))
            cargas = M.geometria(c)["cargas"]
            total = sum(-M.qy(c["q"], a, b) * math.dist(a, b) for a, b in cargas)
            self.assertAlmostEqual(total, c["q"] * (cargas[-1][1][0] - cargas[0][0][0]), 6, msg=nome)
            self.assertEqual(any(M.qy(c["q"], a, b) > -c["q"] + 1e-6 for a, b in cargas), inclinado, nome)

    def test_de_ponta_a_ponta(self):
        from plxscripting import easy
        easy.LOG.clear()
        for extra in ({}, {"terreno": TERRENOS[4], "R": None}, {"plaxis": {"modelo_gabiao": "Linear Elastic", "frente": "incluir", "u_adm": 0.01}}):
            r = F.executar(caso(**extra), con={"python": "nenhuma"}, log=lambda s: None)
            self.assertEqual(r["lido"]["faltou"], [])
            c = E.normalizar(caso(**extra))                       # o valor que chega ao PLAXIS, nas duas pontas do trecho
            enviado = {k: [round(v[1], 6) for o, v in easy.LOG if o.startswith("LineLoad") and v[0] == k] for k in ("qy_start", "qy_end")}
            esperado = [round(M.qy(c["q"], *z), 6) for z in M.geometria(c)["cargas"]]
            self.assertEqual(enviado, {"qy_start": esperado, "qy_end": esperado})
            easy.LOG.clear()
            self.assertFalse([x for x in r["lido"]["log_api"] if "escala de cores" in str(x) or "Step" in str(x)])
            self.assertTrue([f["fase"] for f in r["info"]["fases"] if f["sem_arco"]][0].endswith(" sobrecarga"))
            b = r["v"]["base"]
            self.assertAlmostEqual(b["N"], 60 * 3.5, delta=0.1)
            self.assertAlmostEqual(b["e"], 3.5 / 2 - (100 / 2 - 80 / 3) / 60 * 3.5, delta=1e-3)
            self.assertAlmostEqual(b["H"], 15 * 3.5, delta=0.1)                    # sinal acertado pelo empuxo nas costas
            self.assertTrue(r["v"]["patamar"])
            t = Path(r["html"]).read_text(encoding="utf-8")
            for proibido in ("GEO5", "Slide", "None", "nan"):
                self.assertNotIn(proibido, t)
            self.assertEqual(r["v"]["ok"], "u_adm" not in extra.get("plaxis", {}) and all(s is not False for *_, s in V.quadro(E.normalizar(caso(**extra)), r["v"])))

    def test_safety_sem_precisao_no_ultimo_passo(self):
        from plxscripting import easy
        try:
            easy.PASSOS_MIN = 200                              # 100 → 150 → 225
            r = F.executar(caso(), con={"python": "nenhuma"}, log=lambda s: None)
            self.assertEqual(r["info"]["fases"][-1]["passos_refeita"], 225)
            self.assertIn("Max steps = 225", Path(r["html"]).read_text(encoding="utf-8"))
            easy.PASSOS_MIN = 10 ** 6                          # depois de três tentativas, o programa para e diz o código
            with self.assertRaisesRegex(Exception, "LogInfo 110"):
                F.executar(caso(), con={"python": "nenhuma"}, log=lambda s: None)
        finally:
            easy.PASSOS_MIN = 0

    def test_sem_plaxis(self):
        r = F.executar(caso(), com_plaxis=False, log=lambda s: None)
        self.assertIn("não foi calculado", Path(r["html"]).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

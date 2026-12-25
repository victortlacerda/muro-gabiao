"""Testes do cálculo próprio (sem GEO5):  python testes/teste_calculo.py"""
import copy
import json
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gabiao import calculo as K  # noqa: E402
from gabiao import caso as C  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
MAT = {"nome": "Gabiao", "gamma": 17, "phi": 35, "c": 0, "Rt": 40, "v": 1, "Rs": 40}
SOLO = {"nome": "Areia", "espessura": 10, "gamma": 18, "gamma_sat": 20, "phi": 30, "c": 0, "delta": 0, "E": 20, "nu": .3}


def caso(**k):
    c = {"nome": "t", "inclinacao": 0, "materiais": [MAT], "blocos": [{"b": 2, "h": 1, "a": 0, "material": 1}] * 3,
         "camadas": [SOLO], "terreno": {"terreno_tipo": "horizontal"}, "k_min": 0, "dorso": "reto", "q": 0, "D_frente": 0, "contato": {"modo": "solo"}, "R": None,
         "FS": dict.fromkeys(("tombamento", "deslizamento", "base", "tela"), 1.5), "mu": 1, "gamma_f": 1, "e_adm": .333}
    return C.normalizar(copy.deepcopy({**c, **k}))


def cunha(phi, delta, beta, alfa, H=1.0):
    """Coulomb por força bruta: maior empuxo entre todas as cunhas planas."""
    f, d, b, a = (math.radians(v) for v in (phi, delta, beta, alfa))
    pe, melhor = (H * math.tan(a), -H), 0
    for i in range(1, 90000):
        t = b + (math.pi / 2 - b) * i / 90000          # plano de ruptura com a horizontal
        den = math.tan(t) - math.tan(b)
        x = (math.tan(t) * pe[0] + H) / den if den > 1e-9 else 0
        A, _, _ = K.area_cg([(0, 0), pe, (x, x * math.tan(b))])
        if A <= 0 or t <= f:
            continue
        # equilíbrio: W, P (inclinado δ+α da horizontal) e R (inclinado φ da normal ao plano)
        P = A * math.sin(t - f) / math.cos(t - f - d - a)
        melhor = max(melhor, P)
    return 2 * melhor / H ** 2


class Testes(unittest.TestCase):
    def test_rankine_a_mao(self):
        r = K.calcular(caso())
        P = 18 * 9 / 2 / 3                                    # Ka = 1/3: 27 kN/m
        e = r["empuxo"]["forcas"][0]
        self.assertAlmostEqual(e["Fh"], P, 9)
        self.assertAlmostEqual(e["y"], 1, 9)
        self.assertAlmostEqual(r["externa"]["tombamento"]["FS"], 102 * 1 / 27, 9)
        self.assertAlmostEqual(r["externa"]["deslizamento"]["FS"], 102 * math.tan(math.radians(30)) / 27, 9)
        self.assertAlmostEqual(r["esforcos"]["e"], 27 / 102, 9)
        self.assertAlmostEqual(r["fundacao"]["sigma"], 102 / (2 - 54 / 102), 9)

    def test_coulomb_contra_cunhas(self):
        for p in ((30, 0, 0, 0), (30, 20, 10, 0), (35, 23, 15, 12), (28, 14, 0, -8), (33, 0, 20, 20)):
            self.assertAlmostEqual(K.coef_ativo(*p)[0], cunha(*p), 5, p)

    def test_coesao_e_sobrecarga(self):
        s = dict(SOLO, c=5)
        r = K.empuxo(caso(camadas=[s], q=10), (2, 3), (2, 0))
        ka = 1 / 3
        z0 = 2 * 5 / math.sqrt(ka) / 18                       # profundidade com tração
        solo, sob = (f["Fh"] for f in r["forcas"])
        self.assertAlmostEqual(solo, 18 * ka * (3 - z0) ** 2 / 2, 9)
        self.assertAlmostEqual(sob, ka * 10 * 3, 9)           # a sobrecarga entra inteira, como no GEO5

    def test_terreno_quebrado(self):
        """A cunha numérica repete a fórmula quando o terreno quebrado degenera em horizontal ou em talude longo."""
        s = dict(SOLO, delta=15, c=4)
        for tipo, igual in (({"terreno_tipo": "poligonal (pontos)", "terreno_pts": "5 0"}, {"terreno_tipo": "horizontal"}),
                            ({"terreno_tipo": "inclinado e horizontal", "omega": 12, "h_omega": 50},
                             {"terreno_tipo": "inclinado sem fim", "omega": 12})):
            f = [K.empuxo(caso(camadas=[dict(s, c=0)], q=q, terreno=t), (1, 4), (2, 0)) for t in (tipo, igual) for q in (0, 12 if igual["terreno_tipo"] == "horizontal" else 0)]
            for a, b in ((f[0], f[2]), (f[1], f[3])):
                self.assertAlmostEqual(sum(x["Fh"] for x in a["forcas"]), sum(x["Fh"] for x in b["forcas"]), delta=.02)
                self.assertAlmostEqual(a["forcas"][0]["y"], b["forcas"][0]["y"], delta=.002)
        a, b = (K.empuxo(caso(camadas=[dict(s, delta=0)], terreno=t), (2, 4), (2, 0)) for t in
                ({"terreno_tipo": "poligonal (pontos)", "terreno_pts": "5 0"}, {"terreno_tipo": "horizontal"}))
        self.assertAlmostEqual(a["forcas"][0]["Fh"], b["forcas"][0]["Fh"], delta=.05)

    def test_retas_do_terreno_geo5(self):
        """Empuxo de quatro terrenos em relatórios do GEO5 Gravity Wall (dorso vertical, δ = 0, altura 3,5 m)."""
        for pts, ref in (("2 1", 52.81), ("2 -1", 29.19), ("1 0; 3 1", 44.88), ("1 0; 3 -1", 35.23)):
            c = caso(terreno={"terreno_tipo": "poligonal (pontos)", "terreno_pts": pts})
            self.assertAlmostEqual(K.empuxo(c, (0, 3.5), (0, 0))["forcas"][0]["Fh"], ref, delta=.02)

    def test_muro_6m_geo5(self):
        """Muros de 6 blocos com terreno plano, talude 1:20 e terreno descendo (degraus na frente, φ = 40°): iguais ao Gabion."""
        from gabiao import conferir as V
        from gabiao.geo5 import gabion as B
        plano = {"terreno_tipo": "horizontal"}
        talude = {"terreno_tipo": "inclinado sem fim", "omega": math.degrees(math.atan(1 / 20))}
        for arq, exemplo, terreno in (("geo5_6m.txt", "6m", plano), ("geo5_talude.txt", "6m", talude),
                                      ("geo5_degraus.txt", "degraus_frente", None)):
            g = B.ler_relatorio((RAIZ / "testes/ref" / arq).read_text(encoding="utf-8-sig"))
            b = json.loads((RAIZ / f"testes/casos/exemplo_{exemplo}.json").read_text(encoding="utf-8"))
            b["terreno"] = terreno or b["terreno"]
            c = C.normalizar(b)
            B.conferir_entrada(c, g)
            v = V.comparar(c, K.calcular(c), g)
            self.assertGreater(len(v["linhas"]), 30)
            self.assertEqual(v["avisos"], [])

    def test_berma_gravity_wall(self):
        """Empuxo (H 6 m, δ 0, q 0) nunca abaixo do GEO5 Gravity Wall e no máximo 2,5 % acima; ponto alinhado não muda nada."""
        def P(pts):
            c = caso(terreno={"terreno_tipo": "poligonal (pontos)", "terreno_pts": pts})
            return K.empuxo(c, (0, 6), (0, 0))["forcas"][0]["Fh"]
        for pts, ref in (("1 0.5; 2 0.5; 4 1.5", 141.47), ("1 0.5; 2 0.5; 4 1.3", 137.80), ("2.14 1; 3.14 1; 5.89 2", 146.47)):
            self.assertGreater(P(pts), ref)
            self.assertLess(P(pts), 1.025 * ref)
        for a, b in (("1 0.5; 2 0.5; 4 1.5", "0.5 0.25; 1 0.5; 1.6 0.5; 2 0.5; 3 1; 4 1.5"),
                     ("1 0.5; 2 0.5; 4 1.3", "0.5 0.25; 1 0.5; 1.6 0.5; 2 0.5; 3 0.9; 4 1.3")):
            self.assertAlmostEqual(P(a), P(b), places=6)

    def test_berma_geo5(self):
        """Dois taludes com berma: até 1 % do Gabion, menos na junta 3 (o segundo talude só alcança o pé dela: até 5 % no q)."""
        from gabiao import conferir as V
        from gabiao.geo5 import gabion as B
        g = B.ler_relatorio((RAIZ / "testes/ref/geo5_berma.txt").read_text(encoding="utf-8-sig"))
        c = C.normalizar(json.loads((RAIZ / "testes/casos/exemplo_berma.json").read_text(encoding="utf-8")))
        for li in V.comparar(c, K.calcular(c), g)["linhas"]:
            if li["nome"].endswith("e/d"):
                self.assertAlmostEqual(li["proprio"], li["geo5"], delta=.003)
            elif li["dif"] is not None:
                self.assertLess(abs(li["dif"]), .02 if li["nome"].startswith("Junta 3") else .01, li)

    def test_terreno_quebrado_entre_limites(self):
        def P(t):
            return K.empuxo(caso(terreno=t), (2, 6), (2, 0))["forcas"][0]["Fh"]
        hor, inc = P({"terreno_tipo": "horizontal"}), P({"terreno_tipo": "inclinado sem fim", "omega": 20})
        self.assertTrue(hor < P({"terreno_tipo": "inclinado e horizontal", "omega": 20, "h_omega": 1}) < inc)
        self.assertTrue(P({"terreno_tipo": "descendo e horizontal", "omega": 20, "h_omega": 1}) < hor)

    def test_pressao_minima(self):
        s = dict(SOLO, c=100)
        r = K.empuxo(caso(camadas=[s], k_min=.2), (2, 3), (2, 0))
        self.assertAlmostEqual(r["forcas"][0]["Fh"], .2 * 18 * 9 / 2, 9)

    def test_relatorio_geo5(self):
        """Forças, momentos e esforços de um relatório real do Gabion: duas camadas, coesão, pressão mínima, sobrecarga."""
        from gabiao import caso as C
        from gabiao.geo5 import gabion as B
        g = B.ler_relatorio((RAIZ / "testes/ref/geo5_8blocos.txt").read_text(encoding="utf-8-sig"))
        c = C.ler(RAIZ / "testes/casos/exemplo_6m.json")
        c["blocos"] = [{"b": b, "h": h, "a": a, "material": 1} for _, b, h, a, _ in g["blocos"]]
        r = K.calcular(c)
        for r, q in ((r, g["externa"]), (r["juntas"][0], g["juntas"][1])):
            for a, b in zip(r["forcas"], q["forcas"]):
                self.assertAlmostEqual(a["Fh"], b["Fh"], delta=.011)
                self.assertAlmostEqual(a["Fv"], b["Fv"], delta=.011)
            s = r["esforcos"]
            for a, b in ((s["Mres"], q["Mres"]), (s["Movr"], q["Mtomb"]), (s["H"], q["H"])):
                self.assertAlmostEqual(a / b, 1, delta=.001)
            d = r.get("externa", r)["deslizamento"]
            self.assertAlmostEqual(d["FS"], q["FS_desl"], delta=.0051)

    def test_relatorio_geo5_juntas(self):
        """Dez juntas de um relatório real, com e sem recuo do bloco de cima e com excentricidade dos dois sinais."""
        from gabiao.geo5 import gabion as B
        g = B.ler_relatorio((RAIZ / "testes/ref/geo5_recuos.txt").read_text(encoding="utf-8-sig"), so_juntas=True)
        c = C.ler(RAIZ / "testes/casos/exemplo_6m.json")
        c["blocos"] = [{"b": b, "h": h, "a": a, "material": 1} for _, b, h, a, _ in g["blocos"]]
        r = K.calcular(c)["juntas"]
        self.assertEqual(sorted(g["juntas"]), [1, 2, 3, 4, 5, 10, 11, 12, 13, 14])
        for n, q in g["juntas"].items():
            j = r[n - 1]
            for a, b in ((j["interna"]["T"], q["T"]), (j["interna"]["Qtr"], q["Qtr"]), (j["interna"]["Fs"], q["Fs"]),
                         (j["interna"]["Ft"], q["Ft"]), (j["tombamento"]["FS"], q["FS_tomb"])):
                self.assertAlmostEqual(a, b, delta=.0061 + 1e-4 * b)

    def test_camadas_iguais_nao_mudam(self):
        a = K.calcular(caso(q=7, inclinacao=6))
        b = K.calcular(caso(q=7, inclinacao=6, camadas=[dict(SOLO, nome="A", espessura=1.3), dict(SOLO, nome="B")]))
        self.assertAlmostEqual(a["externa"]["tombamento"]["FS"], b["externa"]["tombamento"]["FS"], 9)

    def test_inclinado_equilibrio(self):
        """Resultante transportada para o centro da base: o momento tem de fechar com N·e."""
        r = K.calcular(caso(inclinacao=6, q=5, blocos=[{"b": 2, "h": 1, "a": 0, "material": 1},
                                                      {"b": 1.5, "h": 1, "a": .2, "material": 1},
                                                      {"b": 1, "h": 1, "a": .1, "material": 1}]), True)
        s, a = r["esforcos"], math.radians(6)
        cx, cy = math.cos(a), -math.sin(a)                    # centro da base (d/2 = 1)
        M = sum(f["Fh"] * (f["y"] - cy) - f["Fv"] * (f["x"] - cx) for f in r["forcas"])
        self.assertAlmostEqual(M, s["N"] * s["e"], 9)
        self.assertAlmostEqual(math.hypot(s["N"], s["H"]), math.hypot(s["Fv"], s["Fh"]), 9)

    def test_solo_nos_degraus(self):
        bl = [{"b": 2, "h": 1, "a": 0, "material": 1}, {"b": 1, "h": 1, "a": 0, "material": 1}]
        r = K.calcular(caso(blocos=bl), True)
        # entre o dorso real e a reta (1; 2)-(2; 0): área líquida = triângulo 1 × 2 / 2 − degrau 1 × 1 = 0
        self.assertFalse([f for f in r["forcas"] if "degraus" in f["nome"]])

    def test_demo_publicado_do_geo5(self):
        """Forças do exemplo Demo01 do Gabion (figuras da ajuda do GEO5) e percentuais que o GEO5 mostra."""
        def f(Fx, Fz, x, z):
            return {"nome": "", "Fh": -Fx, "Fv": Fz, "x": x, "y": -z}
        junta = [f(0, 195.50, 1.29, -2.02), f(0, 41.48, 2.18, -3.01), f(-81.81, 88.41, 2.96, -1.71), f(-6.99, 6.98, 2.90, -1.72)]
        s = K.esforcos(junta, (0, 0), 3.5, 0)
        c = caso()
        v = K.tomb_desl(s, 35, 0, c)
        i = K.interna(s, {"h": 1, "mat": MAT}, 0, 1, 1.5)
        for r, uso in ((v["tombamento"], .364), (v["deslizamento"], .572), (i["pressao"], .818), (i["junta"], .818)):
            self.assertAlmostEqual(1.5 / r["FS"], uso, delta=.002)

    def test_peso_demo_geo5(self):
        bl = [{"b": b, "h": 1, "a": 0, "material": 1} for b in (3.5, 3.5, 2.5, 2.5, 2, 1)]
        p = K.calcular(caso(blocos=bl))["forcas"][0]
        self.assertAlmostEqual(p["Fv"], 255, 9)
        self.assertAlmostEqual(p["x"], 1.40, delta=.005)
        self.assertAlmostEqual(p["y"], 2.43, delta=.005)

    def test_entradas_invalidas(self):
        for k in ({"terreno": {"terreno_tipo": "inclinado sem fim", "omega": 31}}, {"blocos": []}, {"q": None}, {"R": -1}, {"contato": {}},
                  {"blocos": [{"b": 1, "h": 1, "a": 0, "material": 1}, {"b": 2, "h": 1, "a": 0, "material": 1}]}):
            with self.assertRaises(C.ErroCaso, msg=k):
                caso(**k)


if __name__ == "__main__":
    unittest.main()

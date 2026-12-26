"""Botão "Verificar estabilidade global", sem abrir o Slide: grava os modelos e confere o arquivo lido de volta."""
import copy
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import slide_global as SG  # noqa: E402
from gabiao import para_slide as PS  # noqa: E402
from slide_global import abrir, arquivo as A, modelo as M, opcoes  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="gabiao_slide_"))
EX = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (RAIZ / "exemplos").glob("*.json")}
TERRENOS = [{"terreno_tipo": "horizontal"}, {"terreno_tipo": "inclinado sem fim", "omega": 15}, {"terreno_tipo": "inclinado e horizontal", "omega": 25, "h_omega": 2},
            {"terreno_tipo": "horizontal, inclinado e horizontal", "terreno_a": 2, "omega": 25, "h_omega": 2},
            {"terreno_tipo": "dois taludes com berma", "omega": 25, "h_omega": 1.5, "berma_b": 2, "omega2": 20, "h_omega2": 1},
            {"terreno_tipo": "descendo e horizontal", "omega": 15, "h_omega": 1}, {"terreno_tipo": "poligonal (pontos)", "terreno_pts": "2 1; 4 0,5; 8 2"}]


def gerar(caso, **op):
    slim, m = SG.gerar(PS, caso, opcoes.normalizar(op, PS.campos(caso)), {}, TMP)
    return m, A.ler(slim)


class Slide(unittest.TestCase):
    def test_exemplos_e_terrenos(self):
        for nome, ex in EX.items():
            for ter in [ex["terreno"], *TERRENOS]:
                for frente in ("entra", "não entra"):
                    c = {**ex, "terreno": ter}
                    m, l = gerar(c, frente=frente)
                    area = sum(A_(r) for r in m["geo"]["regioes"] if r["material"] == "G1")
                    self.assertAlmostEqual(area, sum(b["b"] * b["h"] for b in ex["blocos"]), 3, msg=(nome, ter, frente))
                    xf = m["geo"]["terreno_pts"][-1][0]
                    carga = sum(f["q"] / math.cos(math.atan2(f["y2"] - f["y1"], f["x2"] - f["x1"])) * (f["x2"] - f["x1"]) for f in m["forcas"])
                    self.assertAlmostEqual(carga, ex["q"] * (xf - m["forcas"][0]["x1"]), 3)
                    self.assertFalse([a for a in m["avisos"] if "balanço" in a])

    def test_materiais_e_frente(self):
        c = EX["exemplo_6m"]
        m, l = gerar(c)
        g = m["materiais"]["G1"]
        self.assertAlmostEqual(g["c"], 90.5, 0)              # caixa de 0,50 m, Bathurst e Rajagopal: o mesmo valor do modelo de elementos finitos
        self.assertEqual((g["phi"], m["materiais"]["S2"]["c"]), (35, 10))
        self.assertEqual(gerar(c, corpo="pedra")[0]["materiais"]["G1"]["c"], 0)
        self.assertTrue(gerar(c, corpo="infinita")[0]["materiais"]["G1"]["infinito"])
        topo = 6 * math.cos(math.radians(6)) - math.sin(math.radians(6)) * 2   # canto de trás do topo: v = 6 m, u = 1 + 1 m
        self.assertAlmostEqual(m["geo"]["terreno_pts"][0][1], -topo, 3)
        self.assertAlmostEqual(gerar(c, frente="entra")[0]["geo"]["terreno_pts"][0][1], .5 - topo, 3)
        self.assertEqual(M.no_material(m, 10, -3), "S1")
        self.assertEqual(M.no_material(m, 10, -7), "S2")

    def test_terra_na_frente_encosta_no_muro(self):
        for nome, ex in EX.items():                          # o ponto onde o terreno encosta na face é vértice do muro
            c = {**ex, "D_frente": .3}
            d = PS.dados(c, opcoes.normalizar({"frente": "entra"}, PS.campos(c)), {})
            self.assertIn(d["superficie"][0], [p for b in d["muro"] for p in b["pts"]], nome)

    def test_agua(self):
        c = EX["exemplo_6m"]
        with self.assertRaises(SG.ErroSlide):
            gerar(c, na_tras="3")
        m, l = gerar(c, na_tras="3,0", gsat_muro="20,5")
        self.assertAlmostEqual(m["geo"]["na_pts"][-1][1], -3)
        self.assertAlmostEqual(m["geo"]["na_pts"][0][1], m["geo"]["terreno_pts"][0][1], 3)
        for ruim in ({"na_frente": "3"}, {"na_tras": "x"}, {"na_tras": "7", "na_frente": "6"}, {"na_tras": "3", "gsat_muro": "10"}):
            with self.assertRaises(SG.ErroSlide, msg=ruim):
                gerar(c, **ruim)
        gerar(c, na_tras="8")

    def test_pendencias_e_pedido(self):
        c = copy.deepcopy(EX["exemplo_6m"])
        c.update(FS=None, mu="", R=None)
        c["camadas"][0].update(phi=None, delta=None, E="")
        c["materiais"][0]["Rt"] = ""
        self.assertEqual([p["id"] for p in PS.pendencias(c, {})], ["camadas.0.phi", "materiais.0.Rt"])
        c["camadas"][0]["phi"], c["materiais"][0]["Rt"] = 30, 40
        chamadas, orig = [], abrir.subprocess.Popen
        abrir.subprocess.Popen = lambda *a, **k: chamadas.append(a)
        try:
            exe = TMP / "Slide.exe"
            exe.write_bytes(b"")
            self.assertEqual(SG.atender({"caso": c}, PS, TMP)["pendencias"], [])
            r = SG.atender({"caso": c, "acao": "abrir", "opcoes": {"exe": str(exe)}}, PS, TMP)
            self.assertTrue(r["aberto"] and chamadas[0][0] == [str(exe), r["arquivo"]] and r["FS_manual"] is None)
        finally:
            abrir.subprocess.Popen = orig


def A_(r):
    from shapely.geometry import Polygon
    return Polygon(r["aneis"][0], r["aneis"][1:]).area


if __name__ == "__main__":
    unittest.main()

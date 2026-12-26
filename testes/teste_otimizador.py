"""Otimizador: geração dos muros, critérios de escolha e a cobertura da ruptura do solo sob a base."""
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from gabiao import caso as C  # noqa: E402
from gabiao.otimizador import busca as B, relatorio as R  # noqa: E402


def ler(p):
    return json.loads((RAIZ / p).read_text(encoding="utf-8"))


def fixo(caso, **faixas):
    """Só o muro atual, mais as faixas pedidas."""
    o = B.sugerir(C.normalizar(caso))
    for k, (a, b, p) in faixas.items():
        o.update({f"{k}_min": a, f"{k}_max": b, f"{k}_passo": p})
    return {**caso, "otimizador": o}


class Otimizador(unittest.TestCase):
    def test_montar(self):
        for acima in (True, False):
            bl = B.montar(6, .5, 5, 1, 1, .5, .5, 1, acima)
            self.assertEqual((len(bl), bl[0]["b"], bl[-1]["b"], sum(b["a"] for b in bl)), (12, 5, 1, 1))
            for a, b in zip(bl, bl[1:]):
                self.assertTrue(b["a"] >= 0 and b["a"] + b["b"] <= a["b"] + 1e-9 and b["a"] <= b["h"])
        # exemplo com degraus na frente: a mesma geração chega ao muro que já foi conferido
        ref = ler("exemplos/exemplo_degraus_frente.json")["blocos"]
        self.assertEqual([(b["b"], b["a"]) for b in B.montar(6, 1, 5.5, 1, 4.5, 1, .5)], [(b["b"], b["a"]) for b in ref])
        for ruim in ((6, .7, 5, 1, 1, .5), (6, .5, 5, 1, 1, 1), (6, .5, 1.5, 1, 1, .5), (6, 1, 9, 1, 6, 1)):
            self.assertIsInstance(B.montar(*ruim, .5), str)

    def test_escolha(self):
        ops = [{"x": x, "folga": f} for x, f in ((10, .01), (11, .20), (12, .19), (15, .25), (20, .30))]
        fr = B.fronteira(ops)
        self.assertEqual([o["x"] for o in fr], [10, 11, 15, 20])
        self.assertEqual(B.equilibrada(fr)["x"], 11)
        self.assertIsNone(B.equilibrada([{"x": x, "folga": x / 10} for x in (1, 2, 3)]))

    def test_ruptura_sob_a_base(self):
        """Muros antigos: passavam no cálculo manual e não chegavam a 1,50 no PLAXIS (1,087 e 1,355). A busca tem de recusar, e aceitar o novo (1,576)."""
        for p, aceita in (("testes/casos/exemplo_6m.json", False), ("testes/casos/exemplo_degraus_frente.json", False), ("exemplos/exemplo_6m.json", True)):
            b = ler(p)
            self.assertTrue(all(v["ok"] for v in B.manual(b)), p)
            self.assertEqual(all(v["ok"] for v in B.reduzida(b, 1.5, 10)), aceita, p)

    def test_busca_inteira(self):
        b = fixo(ler("exemplos/exemplo_degraus_frente.json"), h=(1, 1, 0), B=(4, 6, 1), T=(1, 1, 0), A=(1, 2, 1), s=(.5, .5, 0))
        r = B.buscar(b, processos=2)
        self.assertGreater(r["passam_manual"], r["passam"])
        self.assertTrue(r["opcoes"])
        for o in r["opcoes"]:
            C.normalizar({**b, "blocos": o["blocos"], "inclinacao": o["medidas"]["alfa"]})
            self.assertTrue(o["ok"] and o["folga"] == min(v["folga"] for v in o["itens"]) and len(o["itens"]) == 11)
        self.assertIn("ruptura do solo sob a base", R.cobertura(r)[0])
        t = R.gerar(r)
        self.assertIn("Muro atual", t)
        self.assertNotIn("GEO5", t)
        b["otimizador"]["resistencia_reduzida"] = False
        r = B.buscar(b, processos=2)
        self.assertEqual(r["passam_manual"], r["passam"])
        self.assertIn("ruptura do solo sob a base", R.cobertura(r)[1])
        self.assertTrue(any("não foi verificada" in a for a in R.avisos(r)))

    def test_erros(self):
        b = fixo(ler("exemplos/exemplo_6m.json"))
        c = C.normalizar(b)
        for k, v in (("B_min", 9), ("B_passo", 0), ("material", 5), ("preco_pedra", 300), ("modulo", None), ("FS_red", .5)):
            with self.assertRaises(C.ErroCaso, msg=k):
                B.ler({**b["otimizador"], k: v}, c)
        with self.assertRaises(B.Cancelado):
            B.buscar(b, parar=lambda: True, processos=1)


if __name__ == "__main__":
    unittest.main()

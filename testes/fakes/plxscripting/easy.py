"""plxscripting falso: aceita os comandos usados em gabiao/plaxis e devolve resultados inventados, só para testar o fluxo.
As tensões nas Interfaces são lineares e conhecidas: base e juntas com σ'n = 100 a 20 kPa e τ = −15 kPa; costas com 10 kPa."""
import math
from pathlib import Path

LOG = []
PASSOS_MIN = 0        # abaixo disso a Safety falsa termina com o código 110 (precisão do último passo)


class Obj:
    def __init__(self, nome, **kw):
        self.__dict__.update(Name=nome, **kw)

    def setproperties(self, *a):
        LOG.append((self.Name, a))
        self.__dict__.update(zip(a[::2], a[1::2]))


class Fase(Obj):
    def __init__(self, nome):
        super().__init__(nome, Identification=nome, Deform=Obj("Deform"), Reached=Obj("Reached", SumMsf=0.0), CalculationResult=0, LogInfo="0")


class Entrada:
    def __init__(self):
        self.reset()

    def reset(self):
        self.n, self.ativos, self.Soils, self.Interfaces, self.LineLoads = {}, {}, [], [], []
        self.SoilContour = Obj("SoilContour", initializerectangular=lambda *a: None)
        self.InitialPhase = Fase("InitialPhase")
        self.Phases = [self.InitialPhase]
        self.Water = Obj("Water", GlobalWaterLevel={})

    def _nome(self, t):
        self.n[t] = self.n.get(t, 0) + 1
        return f"{t}_{self.n[t]}"

    def setproperties(self, *a): pass
    def gotostructures(self): pass
    def gotoflow(self): pass
    def gotomesh(self): pass
    def gotostages(self): pass
    def mesh(self, f): assert 0 < f < 1
    def soilmat(self): return Obj(self._nome("SoilMat"))
    def waterlevel(self, *p): return Obj(self._nome("UserWaterLevel"), pts=p)

    def polygon(self, *pts):
        assert len(pts) >= 3
        s = Obj(self._nome("Soil"), pts=pts)
        self.Soils.append(s)
        return [Obj(self._nome("Polygon")), s]

    def posinterface(self, a, b):
        i = Obj(self._nome("PositiveInterface"), a=a, b=b)
        self.Interfaces.append(i)
        return [Obj(self._nome("Line")), i]

    def lineload(self, a, b):
        o = Obj(self._nome("LineLoad"), a=a, b=b)
        self.LineLoads.append(o)
        return [Obj(self._nome("Line")), o]

    def phase(self, ant):
        f = Fase(f"Phase_{len(self.Phases)}")
        self.Phases.append(f)
        return f

    def activate(self, o, f):
        self.ativos.setdefault(f.Identification, []).append(o.Name)

    def calculate(self):
        assert all("Material" in s.__dict__ for s in self.Soils + self.Interfaces)
        assert {n for v in self.ativos.values() for n in v} == {o.Name for o in self.Soils + self.Interfaces + self.LineLoads}, "algo nunca foi ativado"
        for f in self.Phases:
            f.CalculationResult, f.LogInfo = 1, "0"
            if "sobrecarga" in f.Identification and getattr(f.Deform, "ArcLengthControl", "Auto") != "Off":
                f.CalculationResult, f.LogInfo = 2, "103"  # como no PLAXIS real: o avanço automático da carga falha
                break
        assert self.Phases[-1].DeformCalcType == "Safety"
        s = self.Phases[-1]
        s.Reached.SumMsf = 1.62
        if s.LogInfo == "0" and s.Deform.MaxSteps < PASSOS_MIN:
            s.CalculationResult, s.LogInfo = 2, "110"

    def save(self, arq): Path(arq).write_text("falso")
    def view(self, f): return 10001


G = Entrada()


class Servidor:
    is_2d = True
    connection = Obj("connection", request_tokenizer=lambda c: {})

    def new(self): G.reset()


class RT:
    def __init__(self, nome=""): self.nome = nome

    def __getattr__(self, k):
        if k.startswith("__"):
            raise AttributeError(k)
        return RT(f"{self.nome}.{k}".strip("."))


class Grafico:
    def __init__(self): self.LegendSettings = Obj("Legend", Autoscale=True)

    def export(self, arq, w, h):
        import struct
        import zlib
        bloco = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))  # noqa: E731
        Path(arq).write_bytes(b"\x89PNG\r\n\x1a\n" + bloco(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0))
                              + bloco(b"IDAT", zlib.compress(b"\0\xff")) + bloco(b"IEND", b""))


class Saida:
    def __init__(self):
        self.ResultTypes, self.Plots = RT(), [Grafico()]
        self.Phases = [Obj(f.Name, Identification=f"{f.Identification} [{f.Name}]", i=i, Steps=[Obj(f"Step_{k}", i=i, k=k, Reached=Obj("R", SumMsf=1.62 - 0.6 * 0.6 ** k)) for k in range(30)])
                       for i, f in enumerate(G.Phases)]
        self.Interfaces = [Obj(i.Name + "_1", a=i.a, b=i.b, base=i.Name) for i in G.Interfaces]

    def getsingleresult(self, st, tipo, pt): return 0.001 * (1 + int(st.Name.split("_")[1]))

    def getresults(self, *a):
        if a[-1] is True:
            a = a[:-1]
        assert a[-1] == "node"
        assert getattr(a[-3], "k", None) == 29, "leitura tem de pedir o último passo: pela fase, vem o que estiver carregado"
        t = a[-2].nome.split(".")[-1]
        if len(a) == 4:                                  # Interface: 5 nós
            o, mat = a[0], next(i for i in G.Interfaces if i.Name == a[0].base).Material.Identification
            s = [k / 4 for k in range(5)]
            costas = mat.startswith("IC")
            # posição de cada nó no contato inteiro, que pode estar dividido em várias Interfaces alinhadas seguidas
            todas, k = G.Interfaces, next(j for j, i in enumerate(G.Interfaces) if i.Name == o.base)
            dire = lambda i: (math.atan2(i.b[1] - i.a[1], i.b[0] - i.a[0]), i.Material.Identification)
            vizinha = lambda p, q: p.b == q.a and dire(p)[1] == dire(q)[1] and abs(dire(p)[0] - dire(q)[0]) < 0.01
            i0 = i1 = k
            while i0 and vizinha(todas[i0 - 1], todas[i0]):
                i0 -= 1
            while i1 + 1 < len(todas) and vizinha(todas[i1], todas[i1 + 1]):
                i1 += 1
            A, L = todas[i0].a, math.dist(todas[i0].a, todas[i1].b)
            ao_longo = [(math.dist(A, o.a) + math.dist(o.a, o.b) * q) / L for q in s]
            return {"X": [o.a[0] + (o.b[0] - o.a[0]) * k for k in s], "Y": [o.a[1] + (o.b[1] - o.a[1]) * k for k in s],
                    "InterfaceEffectiveNormalStress": [-10.0] * 5 if costas else [-(100 - 80 * k) for k in ao_longo],
                    "InterfaceShearStress": [0.0] * 5 if costas else [-15.0] * 5}[t]
        blocos = [s for s in G.Soils if s.Material.Identification.startswith("G")]
        pts = [(b.pts[0][0] + (b.pts[3][0] - b.pts[0][0]) * k / 4, b.pts[0][1] + (b.pts[3][1] - b.pts[0][1]) * k / 4) for b in blocos for k in range(5)]
        return {"X": [p[0] for p in pts], "Y": [p[1] for p in pts], "Ux": [-0.002 * a[0].i * p[1] / 6 for p in pts], "Uy": [-0.001 for _ in pts]}.get(t, [0.0, 1.0])


def new_server(host="localhost", port=10000, password=None):
    assert password, "senha obrigatória"
    return (Servidor(), G) if port == 10000 else (Servidor(), Saida())

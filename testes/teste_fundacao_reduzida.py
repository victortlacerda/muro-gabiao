"""Os dois FS da fundação aparecem juntos na tela e na memória:  python testes/teste_fundacao_reduzida.py"""
import json
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from gabiao import calculo as K, caso as C, memoria, servidor        # noqa: E402
from gabiao.otimizador import busca                                    # noqa: E402

b = json.loads((RAIZ / "exemplos" / "exemplo_6m.json").read_text(encoding="utf-8"))
t = time.time()
r = servidor.calcular(b)
print("tempo %.2f s" % (time.time() - t))
linhas = {q[0].split(" com ")[0]: q for q in r["quadro"]}
red = linhas["Ruptura do solo sob a base"]
ref = next(i for i in busca.reduzida(b, 1.5, 1) if i["nome"] == "Ruptura do solo sob a base")
v = next(x for x in ref.values() if isinstance(x, float))
assert red[1] == f"FS = {memoria.br(v)}", (red, ref)
assert "não se comparam" in r["aviso"]
assert r["ok"] == K.calcular(C.normalizar(b))["ok"]                     # não muda a aprovação do cálculo manual
print(linhas["Capacidade de carga da base"][1], "|", red[1])
b["R"] = None
assert "divide o R" not in servidor.calcular(b)["aviso"]
print("OK")

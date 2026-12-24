"""Muro de gabião no PLAXIS 2D: modelo com construção em etapas, FS (ΣMsf), deslocamentos e memória.

    python programa_plaxis.py                       interface no navegador (recomendado)
    python programa_plaxis.py --caso x.json         calcula no PLAXIS aberto e gera a memória
    python programa_plaxis.py --caso x.json --so-calculo    só o cálculo analítico e o modelo previsto
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--caso")
    ap.add_argument("--so-calculo", action="store_true")
    ap.add_argument("--porta", type=int, default=8797, help="porta da interface")
    ap.add_argument("--porta-plaxis", type=int, default=10000)
    ap.add_argument("--sem-navegador", action="store_true")
    a = ap.parse_args()
    if a.caso:
        from gabiao.plaxis import entrada, fluxo, verificar
        bruto = json.loads(Path(a.caso).read_text(encoding="utf-8"))
        r = fluxo.executar(bruto, not a.so_calculo, {"porta": a.porta_plaxis})
        if r["v"]:
            for nome, calc, exig, ok in verificar.quadro(entrada.normalizar(bruto), r["v"]):
                print(f"{nome}: {calc} {exig} {'-' if ok is None else 'atende' if ok else 'NÃO ATENDE'}")
            for t in r["v"]["avisos"]:
                print("Atenção:", t)
        return 0
    from gabiao.plaxis.servidor import servir
    servir(a.porta, not a.sem_navegador)


if __name__ == "__main__":
    sys.exit(main())

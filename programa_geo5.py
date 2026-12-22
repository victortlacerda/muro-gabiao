"""Muro de gabião no GEO5 2024 (Gabion): cálculo próprio, conferência no GEO5 e memória.

    python programa_geo5.py                       interface no navegador (recomendado)
    python programa_geo5.py --caso x.json         cálculo próprio, GEO5 e memória
    python programa_geo5.py --caso x.json --so-calculo    sem abrir o GEO5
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
    ap.add_argument("--porta", type=int, default=8793)
    ap.add_argument("--geo5", help="pasta do GEO5 2024 (padrão: Desktop\\GEO5 2024 EN)")
    ap.add_argument("--sem-navegador", action="store_true")
    a = ap.parse_args()
    if a.caso:
        from gabiao import fluxo
        from gabiao.memoria import quadro
        r = fluxo.executar(json.loads(Path(a.caso).read_text(encoding="utf-8")), not a.so_calculo, a.geo5)
        for nome, calc, exig, ok in quadro(r["resultado"]):
            print(f"{nome}: {calc} {exig} {'-' if ok is None else 'atende' if ok else 'NÃO ATENDE'}")
        for li in (r["geo"] or {"linhas": []})["linhas"]:
            print(f"  {li['nome']}: próprio {li['proprio']:.3f} | GEO5 {li['geo5'] if li['geo5'] is None else round(li['geo5'], 3)}")
        return 0
    from gabiao.servidor import servir
    servir(a.porta, not a.sem_navegador, a.geo5)


if __name__ == "__main__":
    sys.exit(main())

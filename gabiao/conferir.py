"""Comparação do cálculo próprio com o relatório do GEO5 Gabion."""
from __future__ import annotations

import math

LIMITE = 0.02                    # diferença relativa que vira aviso


def comparar(c, r, g):
    """linhas: grandeza, valor próprio, valor do GEO5 e diferença relativa ao GEO5."""
    linhas, avisos = [], []

    def lin(nome, a, b, casas=2):
        if a is None or b is None or math.isinf(a):
            return
        meia = 0.5 * 10 ** -casas                      # o relatório do GEO5 vem arredondado
        dif = 0.0 if abs(a - b) <= 1.02 * meia else (a - b) / b if b else None
        linhas.append({"nome": nome, "proprio": a, "geo5": b, "casas": casas, "dif": dif})

    def forcas(pre, meu, seu):
        ativo = next((f for f in seu if "pressure" in f["nome"].lower()), None)
        peso = next((f for f in seu if f["nome"].startswith("Weight - wall")), None)
        outras = [f for f in seu if f is not ativo and f is not peso]
        for f in meu:
            if f["nome"] == "Peso do muro" and peso:
                lin(f"{pre}: peso do muro (kN/m)", f["Fv"], peso["Fv"])
            elif f["nome"] == "Empuxo ativo" and ativo:
                lin(f"{pre}: empuxo ativo horizontal (kN/m)", f["Fh"], ativo["Fh"])
                lin(f"{pre}: empuxo ativo vertical (kN/m)", f["Fv"], ativo["Fv"])
            elif f["nome"] == "Sobrecarga" and len(outras) == 1:
                lin(f"{pre}: empuxo da sobrecarga (kN/m)", f["Fh"], outras[0]["Fh"])
        if len(outras) > (1 if c["q"] else 0):
            avisos.append(f"{pre}: o GEO5 somou outras forças ({', '.join(f['nome'] for f in outras)}).")
    e, ge = r["externa"], g["externa"]
    forcas("Base", r["forcas"], ge["forcas"])
    lin("Base: momento resistente (kN·m/m)", r["esforcos"]["Mres"], ge["Mres"])
    lin("Base: momento de tombamento (kN·m/m)", r["esforcos"]["Movr"], ge["Mtomb"])
    lin("Base: FS ao tombamento", e["tombamento"]["FS"], ge["FS_tomb"])
    lin("Base: FS ao deslizamento", e["deslizamento"]["FS"], ge["FS_desl"])
    f, gf = r["fundacao"], g["fundacao"]
    if gf:
        lin("Base: excentricidade e/d", f["e_rel"], gf["e_rel"], 3)
        lin("Base: tensão σ (kPa)", f["sigma"], gf["sigma"])
        if f.get("FS") is not None:
            lin("Base: FS da capacidade de carga", f["FS"], gf["FS"])
    for j in r["juntas"]:
        q = g["juntas"].get(j["junta"])
        if not q:
            avisos.append(f"A junta {j['junta']} não veio no relatório do GEO5.")
            continue
        n, i = f"Junta {j['junta']}", j["interna"]
        lin(f"{n}: FS ao tombamento", j["tombamento"]["FS"], q["FS_tomb"])
        lin(f"{n}: FS ao deslizamento", j["deslizamento"]["FS"], q["FS_desl"])
        if "erro" not in i:
            lin(f"{n}: pressão lateral T (kPa)", i["T"], q["T"])
            lin(f"{n}: FS da pressão lateral", i["pressao"]["FS"], q["FS_pressao"])
            lin(f"{n}: FS da união dos blocos", i["junta"]["FS"], q["FS_junta"])
    k = g["criterios"]
    for campo, meu, rot in (("tombamento", c["FS"]["tombamento"], "SFo"), ("deslizamento", c["FS"]["deslizamento"], "SFs"),
                            ("base", c["FS"]["base"], "SFb"), ("tela", c["FS"]["tela"], "SFn"),
                            ("gamma_f", c["gamma_f"], "γf"), ("e_adm", c["e_adm"], "e/d")):
        if k.get(campo) is not None and abs(k[campo] - meu) > 6e-4:
            avisos.append(f"{rot}: o caso usa {_br(meu)} e a configuração Brasil do GEO5 usa {_br(k[campo])}.")
    ruins = [x for x in linhas if x["dif"] is None or abs(x["dif"]) > LIMITE]
    if ruins:
        avisos.append(f"{len(ruins)} grandeza(s) com diferença acima de {_br(100 * LIMITE)}%: " + "; ".join(x["nome"] for x in ruins) + ".")
    return {"linhas": linhas, "avisos": avisos}


def _br(v):
    return f"{v:g}".replace(".", ",")

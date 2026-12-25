"""Entradas que só o PLAXIS usa (caso["plaxis"]), com padrão, explicação e conferência, e os valores calculados delas."""
from __future__ import annotations

import math

from .. import caso as C

MALHAS = {"Very coarse": 0.12, "Coarse": 0.08, "Medium": 0.06, "Fine": 0.04, "Very fine": 0.03}
FASES = ("uma fase por bloco", "muro e reaterro numa fase só")
MODELOS = ("Mohr-Coulomb", "Linear Elastic")
FRENTE = ("não incluir", "incluir")

# (campo, rótulo com o nome do PLAXIS, unidade, padrão, explicação, opções)
CAMPOS = [
    ("modelo_gabiao", "Material model dos gabiões", "", "Mohr-Coulomb",
     "Mohr-Coulomb: pedra e tela como um material só, que pode romper. Linear Elastic: o bloco não rompe; só as juntas podem deslizar.", MODELOS),
    ("E_gabiao", "E'ref dos gabiões", "MPa", 200,
     "Módulo do bloco cheio. 200 MPa é o valor de Grodecki (2025). Influi nos deslocamentos: use o do fornecedor ou de ensaio, se tiver.", None),
    ("nu_gabiao", "ν dos gabiões", "", 0.2, "Coeficiente de Poisson do bloco (Poisson's ratio).", None),
    ("psi_gabiao", "ψ dos gabiões", "°", 0, "Dilatancy angle do enchimento. Zero não conta com o aumento de volume da pedra, a favor da segurança.", None),
    ("c_gabiao", "c'ref dos gabiões", "kPa", None,
     "Em branco, é calculada da resistência Rt da tela (conta mostrada nos valores calculados). Preencha para usar outro valor.", None),
    ("sigt_gabiao", "Tensile strength dos gabiões", "kPa", None,
     "Tração que a tela dá ao bloco (Tension cut-off). Em branco, é calculada: Rt / d, no máximo c'ref/tan φ. Zero ignora a tela e deixa o bloco abrir como pedra solta.", None),
    ("eps_tela", "Deformação da tela na ruptura εa", "", 0.07, "Usada na conta de c'ref. 0,06 a 0,07 segundo a ASTM A975, citada por Grodecki (2025).", None),
    ("R_junta", "Rinter entre blocos", "", 0.9, "tan do atrito na junta = Rinter · tan φ do enchimento. 0,9 segundo Bergado et al. (2003), citado por Grodecki (2025).", None),
    ("c_junta", "Coesão da amarração entre blocos", "kPa", 0, "c'ref da Interface das juntas. Zero despreza a amarração, a favor da segurança.", None),
    ("c_min", "Coesão mínima do solo", "kPa", 0.1,
     "Camadas com c' menor entram com este valor, porque o PLAXIS pode não convergir com c' = 0. Aumentar eleva o ΣMsf, contra a segurança.", None),
    ("frente", "Terra na frente do muro", "", "não incluir", "Incluir faz a terra da frente ajudar a segurar o muro. Não incluir despreza essa ajuda.", FRENTE),
    ("fases", "Etapas (Staged construction)", "", "uma fase por bloco", "Cada bloco sobe junto com a sua faixa de reaterro, como na obra.", FASES),
    ("k_frente", "Contorno à frente do muro", "× H", 3, "Model contour: distância da face ao limite do modelo, em alturas do muro.", None),
    ("k_tras", "Contorno atrás do muro", "× H", 3, "Distância além da base do muro ou do fim do talude, o que for mais longe.", None),
    ("k_fundo", "Contorno abaixo da base", "× H", 2, "Se a ruptura encostar no limite do modelo, aumente os três valores do contorno.", None),
    ("malha", "Element distribution (Mesh)", "", "Medium", "Malha mais fina dá FS um pouco menor e demora mais. Repita com Fine para conferir.", tuple(MALHAS)),
    ("passos", "Max steps das fases", "", 1000, "Limite de passos de cada fase de construção.", None),
    ("passos_safety", "Max steps da fase Safety", "", 100, "100 é o padrão do PLAXIS. O ΣMsf precisa chegar a um patamar; se não chegar, o programa avisa: aumente.", None),
    ("FS_global", "ΣMsf mínimo", "", 1.5, "FS global exigido. 1,5 é o da NBR 11682 para nível de segurança alto.", None),
    ("u_adm", "Deslocamento horizontal admissível", "% de H", None, "Em branco, o deslocamento é informado, mas não é verificado.", None),
]
PADRAO = {k[0]: k[3] for k in CAMPOS}


def normalizar(bruto):
    """Caso conferido (caso.normalizar) mais out["plaxis"] conferido e out["der"] com os valores calculados."""
    c = C.normalizar(bruto)
    p = {**PADRAO, **(bruto.get("plaxis") or {})}
    o = "PLAXIS"
    out = {}
    for k, rot, _, pad, _, ops in CAMPOS:
        if ops:
            if p[k] not in ops:
                raise C.ErroCaso(f"{o}: escolha {rot}")
            out[k] = p[k]
        elif pad is None and p[k] in (None, ""):
            out[k] = None
        else:
            if p[k] in (None, ""):
                raise C.ErroCaso(f"{o}: falta o valor de '{rot}'")
            out[k] = C._num(p, k, f"{o}: {rot}", 0, k not in ("psi_gabiao", "c_junta", "nu_gabiao", "c_gabiao", "sigt_gabiao"))
    if out["nu_gabiao"] >= 0.5:
        raise C.ErroCaso(f"{o}: ν dos gabiões tem de ser menor que 0,5")
    if out["eps_tela"] >= 1 or out["R_junta"] > 1:
        raise C.ErroCaso(f"{o}: εa tem de ser menor que 1 e Rinter entre blocos no máximo 1")
    if out["FS_global"] < 1:
        raise C.ErroCaso(f"{o}: o ΣMsf mínimo tem de ser pelo menos 1")
    out["passos"], out["passos_safety"] = int(out["passos"]), int(out["passos_safety"])
    if min(out["passos"], out["passos_safety"]) < 1:
        raise C.ErroCaso(f"{o}: Max steps tem de ser pelo menos 1")
    for i, cm in enumerate(c["camadas"]):
        if cm["delta"] <= 0:
            raise C.ErroCaso(f"camada {i + 1}: no PLAXIS o atrito δ com o muro tem de ser maior que 0 (Rinter = tan δ / tan φ)")
        psi = (bruto["camadas"][i] or {}).get("psi")
        cm["psi_informado"] = psi not in (None, "")
        cm["psi"] = C._num({"psi": psi}, "psi", f"camada {i + 1}", 0) if cm["psi_informado"] else max(cm["phi"] - 30, 0.0)
        if cm["psi"] > cm["phi"]:
            raise C.ErroCaso(f"camada {i + 1}: ψ não pode ser maior que φ")
        cm["Rinter"] = math.tan(math.radians(cm["delta"])) / math.tan(math.radians(cm["phi"]))
        cm["c_modelo"] = max(cm["c"], out["c_min"])
    c["plaxis"] = out
    c["gabioes"] = [gabiao(c, i) for i in range(len(c["materiais"]))]
    return c


def gabiao(c, i):
    """c'ref do material i: Bathurst e Rajagopal (1993), como em Grodecki (2025), eqs. 1 a 4."""
    m, p = c["materiais"][i], c["plaxis"]
    bl = [b for b in c["blocos"] if b["material"] == i + 1]
    d = min([m["v"]] + [min(b["b"], b["h"]) for b in bl])
    ea = p["eps_tela"]
    ec = (1 - math.sqrt(1 - ea)) / (1 - ea)
    M = m["Rt"] / ea
    ds3 = 2 * M * ec / (d * (1 - ea))
    cr = ds3 / 2 * math.tan(math.radians(45 + m["phi"] / 2))
    c_ref = p["c_gabiao"] if p["c_gabiao"] is not None else m["c"] + cr
    if p["modelo_gabiao"] == "Mohr-Coulomb" and c_ref <= 0:
        raise C.ErroCaso("PLAXIS: c'ref dos gabiões tem de ser maior que 0: com pedra sem coesão a face vertical não para em pé")
    if p["psi_gabiao"] > m["phi"]:
        raise C.ErroCaso("PLAXIS: ψ dos gabiões não pode ser maior que φ")
    apice = c_ref / math.tan(math.radians(m["phi"]))     # acima disso o próprio Mohr-Coulomb já não admite tração
    sigt = min(p["sigt_gabiao"] if p["sigt_gabiao"] is not None else m["Rt"] / d, apice)
    return {"nome": m["nome"], "d": d, "sigt": sigt, "apice": apice, "sigt_informada": p["sigt_gabiao"] is not None, "ea": ea, "ec": ec, "M": M, "ds3": ds3, "cr": cr, "c_ref": c_ref,
            "informada": p["c_gabiao"] is not None,
            "phi_junta": math.degrees(math.atan(p["R_junta"] * math.tan(math.radians(m["phi"]))))}

"""Verificações com os esforços do PLAXIS: soma as tensões das Interfaces em N, H e e, e aplica os critérios do caso."""
from __future__ import annotations

import math

from .. import calculo as K
from . import plano


def integrar(perfil):
    """(N, T, momento de N em torno do início do contato) por metro de muro, por trapézios."""
    N = T = M = 0.0
    for (s0, n0, t0), (s1, n1, t1) in zip(perfil, perfil[1:]):
        L = s1 - s0
        N += (n0 + n1) / 2 * L
        T += (t0 + t1) / 2 * L
        M += L * (n0 * (2 * s0 + s1) + n1 * (s0 + 2 * s1)) / 6
    return N, T, M


def _costas(geo, contatos, bloco_min):
    """Empuxo horizontal e vertical das tensões normais nas costas dos blocos ≥ bloco_min (o atrito fica de fora)."""
    Fh = Fv = 0.0
    for i, q in enumerate(geo["contatos"]):
        if q["tipo"] != "costas" or q["bloco"] < bloco_min:
            continue
        if str(i) not in contatos:
            return None
        L = math.dist(q["a"], q["b"])
        nx, ny = (q["b"][1] - q["a"][1]) / L, -(q["b"][0] - q["a"][0]) / L      # para fora do muro (o solo está à direita de a→b)
        N = integrar(contatos[str(i)])[0]
        Fh, Fv = Fh + N * nx, Fv + N * ny
    return Fh, Fv


def secao(c, geo, contatos, tipo, k):
    """Esforços na base (k = 0) ou na junta k, no formato de calculo.esforcos. None se faltou leitura."""
    i = next(i for i, q in enumerate(geo["contatos"]) if q["tipo"] == tipo and q.get("junta", 0) == k)
    if str(i) not in contatos:
        return None
    q = geo["contatos"][i]
    d = math.dist(q["a"], q["b"])
    N, T, M = integrar(contatos[str(i)])
    a = math.radians(c["inclinacao"])
    cst = _costas(geo, contatos, k + 1)
    # o sinal de τ depende da orientação da Interface: vale o que equilibra o empuxo normal lido nas costas
    H = T
    if cst:
        H = min((T, -T), key=lambda h: abs(h * math.cos(a) + N * math.sin(a) - cst[0]))
    else:
        H = abs(T)
    W = sum(b["b"] * b["h"] * c["materiais"][b["material"] - 1]["gamma"] for b in c["blocos"][k:])
    return {"N": N, "H": H, "d": d, "e": d / 2 - M / N if N > K.EPS else math.inf, "Fh": H * math.cos(a) + N * math.sin(a),
            "Fv": N * math.cos(a) - H * math.sin(a), "W": W, "costas": cst, "smax": max(v[1] for v in contatos[str(i)])}


def _desl(s, phi, coes, c):
    util = max(s["d"] - 2 * max(s["e"], 0), 0)
    return K._razao(max((s["N"] * math.tan(math.radians(phi)) + coes * util) / c["mu"], 0), s["H"], c["FS"]["deslizamento"])


def ruptura_local(curva):
    """Na ruptura do muro o topo continua andando no patamar; se ele quase para na segunda metade dos passos, a ruptura é em outro lugar."""
    if len(curva) < 8:
        return None
    meio, fim = curva[len(curva) // 2][0], curva[-1][0]
    return abs(fim - meio) < 0.05 * max(abs(meio), K.EPS) or _mudou(curva) is not None


def _mudou(curva):
    """Maior ΣMsf com o muro ainda andando, se no fim da curva o valor caiu para outro patamar em que o topo quase não anda; senão, None.
    Patamar final: os últimos passos a até 1% do último valor."""
    fim, i = curva[-1], len(curva) - 1
    while i > 0 and abs(curva[i - 1][1] / fim[1] - 1) <= 0.01:
        i -= 1
    antes = max((m for _, m in curva[:i]), default=0)
    if len(curva) - i >= 3 and antes > 1.01 * fim[1] and abs(fim[0] - curva[i][0]) < 0.05 * abs(fim[0]):
        return antes
    return None


def verificar(c, info, lido):
    p, geo, ct = c["plaxis"], info["geo"], lido["contatos"]
    H = geo["H"]
    out = {"FS": lido["FS"], "ok_FS": lido["FS"] is not None and lido["FS"] >= p["FS_global"], "avisos": []}
    fim = lido["face"][-1]["pontos"] if lido["face"] else []
    todos = [(abs(ux), ux, y, f["fase"]) for f in lido["face"] for y, ux, _ in f["pontos"]]
    if fim and len(lido["face"]) == len(info["fases"]) - 2:
        m = max(todos)
        out["u"] = {"mm": m[1], "y": m[2], "fase": m[3], "pct": m[0] / 10 / H, "topo_mm": max(fim)[1],
                    "ok": None if p["u_adm"] is None else m[0] / 10 / H <= p["u_adm"]}
    cb = c["contato"]
    solo = K.solo_da_base(c, H)
    phi, coes = (solo["phi"], solo["c_modelo"]) if cb["modo"] == "solo" else (cb["psi"], cb["a"])
    b = secao(c, geo, ct, "base", 0)
    if b:
        util = b["d"] - 2 * abs(b["e"])
        sig = b["N"] / util if util > K.EPS else math.inf
        b.update(phi=phi, c=coes, desl=_desl(b, phi, coes, c), e_rel=abs(b["e"]) / b["d"], sigma=sig)
        b["ok_e"] = b["e_rel"] <= c["e_adm"]
        b["cap"] = K._razao(c["R"], sig, c["FS"]["base"]) if c["R"] else None
    out["base"] = b
    g, out["juntas"] = K.geometria(c), []
    for k in range(1, len(g)):
        s = secao(c, geo, ct, "junta", k)
        if s:
            m = c["materiais"][c["blocos"][k - 1]["material"] - 1]
            phi_j = c["gabioes"][c["blocos"][k - 1]["material"] - 1]["phi_junta"]
            s.update(junta=k, phi=phi_j, c=p["c_junta"], desl=_desl(s, phi_j, p["c_junta"], c),
                     tela=K.interna(s, g[k - 1], c["inclinacao"], c["gamma_f"], c["FS"]["tela"], c["blocos"][k]["a"]), Rt=m["Rt"], Rs=m["Rs"])
        out["juntas"].append(s)
    cv = lido["curva"]
    if len(cv) >= 5:
        ult = [m for _, m in cv[-max(3, len(cv) // 10):]]
        out["patamar"] = (max(ult) - min(ult)) / max(ult) <= 0.01
        if not out["patamar"]:
            out["avisos"].append("A curva do ΣMsf ainda não chegou a um patamar: aumente o Max steps da fase Safety e calcule de novo.")
    else:
        out["patamar"] = None
        out["avisos"].append("A curva do ΣMsf não foi lida: confira no PLAXIS se o valor chegou a um patamar.")
    out["local"] = ruptura_local(cv) if out["patamar"] else None
    if out["local"]:
        out["avisos"].append("No patamar do ΣMsf o topo do muro parou de andar: o que rompeu foi um pedaço de solo longe do muro, em geral a borda de um talude ou da "
                             "sobrecarga. O ΣMsf mostrado é o dessa ruptura; o do muro é maior. Confira na figura do mecanismo.")
        antes = _mudou(cv)
        if antes:
            out["avisos"].append(f"Antes disso, com o muro ainda andando, o ΣMsf chegou a {antes:.2f}. O valor do quadro é o menor, o do fim do cálculo.".replace(".", ",", 1))
    ta = plano.talude(c, geo)
    if ta and ta["FS"] < p["FS_global"] and not ta["coesao"]:
        out["avisos"].append(f"O talude atrás do muro tem FS próprio de {ta['FS']:.2f} (tan φ'/tan β), menor que o ΣMsf mínimo. ".replace(".", ",", 1) +
                             "Mudar o muro não resolve: suavize o talude.")
    if lido["faltou"]:
        out["avisos"].append("Resultados que o programa não conseguiu ler no Output: " + "; ".join(lido["faltou"]) + ".")
    sit = [s for *_, s in quadro(c, out)]
    out["incompleto"] = "u" not in out or b is None or any(j is None for j in out["juntas"])
    out["ok"] = all(s is not False for s in sit) and not out["incompleto"]
    return out


def quadro(c, v):
    """(verificação, calculado, exigido, situação); situação None = não verificada."""
    from ..desenho import br
    p, q = c["plaxis"], []
    q.append(("Estabilidade do conjunto (ΣMsf)", br(v["FS"], 3), f"≥ {br(p['FS_global'])}", v["ok_FS"]))
    u = v.get("u")
    q.append(("Deslocamento horizontal máximo da face", f"{br(abs(u['mm']), 1)} mm ({br(u['pct'])}% de H)" if u else "não lido",
              f"≤ {br(p['u_adm'])}% de H" if p["u_adm"] is not None else "sem limite informado", u["ok"] if u else None))
    b = v["base"]
    if b:
        q.append(("Deslizamento da base", f"FS = {br(b['desl']['FS'])}", f"≥ {br(b['desl']['req'])}", b["desl"]["ok"]))
        q.append(("Excentricidade na base", f"e/d = {br(b['e_rel'], 3)}", f"≤ {br(c['e_adm'], 3)}", b["ok_e"]))
        q.append(("Tensão na base", f"FS = {br(b['cap']['FS'])}", f"≥ {br(b['cap']['req'])}", b["cap"]["ok"]) if b["cap"] else
                 ("Tensão na base", f"σ = {br(b['sigma'], 1)} kPa", "R não informado", None))
    else:
        q.append(("Base do muro", "não lida", "", None))
    js = [j for j in v["juntas"] if j]
    if js:
        j = min(js, key=lambda j: j["desl"]["FS"])
        q.append(("Deslizamento nas juntas", f"FS = {br(j['desl']['FS'])} (junta {j['junta']})", f"≥ {br(j['desl']['req'])}", all(j["desl"]["ok"] for j in js)))
        fora = [j for j in js if "erro" in j["tela"]]
        for nome, k in (("Pressão lateral nas telas (Rs)", "pressao"), ("União entre blocos (Rt)", "junta")):
            if fora:
                q.append((nome, f"junta {fora[0]['junta']}: resultante fora da junta", "", False))
            else:
                j = min(js, key=lambda j: j["tela"][k]["FS"])
                q.append((nome, f"FS = {br(j['tela'][k]['FS'])} (junta {j['junta']})", f"≥ {br(j['tela'][k]['req'])}", all(j["tela"][k]["ok"] for j in js)))
    return q

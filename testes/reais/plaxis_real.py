"""Roda exemplos no PLAXIS 2D real, um por vez. Só começa se não houver PLAXIS aberto; abre o seu e fecha só o seu.

    python testes/reais/plaxis_real.py <pasta de resultados> exemplo_6m [exemplo_berma ...]

Enquanto roda, mantém a trava <pasta de resultados>/../PLAXIS_EM_USO.lock (criação exclusiva)."""
import json
import os
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))


def abertos():
    s = subprocess.run(["tasklist", "/fi", "imagename eq Plaxis2D*", "/fo", "csv", "/nh"], capture_output=True, text=True, errors="replace").stdout
    return [ln.split('","')[1] for ln in s.splitlines() if ln.startswith('"Plaxis')]


def porta_livre(p=10000):
    """Primeira porta em que ninguém escuta: a 10000 pode ser de outro PLAXIS (o 3D, por exemplo)."""
    for q in range(p, p + 50):
        with socket.socket() as s:
            s.settimeout(1)
            if s.connect_ex(("127.0.0.1", q)):
                return q
    raise SystemExit("Nenhuma porta livre para o PLAXIS.")


def main():
    dest = Path(sys.argv[1]).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    os.environ["MURO_GABIAO_RESULTADOS"] = str(dest)
    trava = dest.parent / "PLAXIS_EM_USO.lock"
    minha = trava.exists() and trava.read_text(encoding="utf-8").startswith("muro-gabiao")   # rodada anterior interrompida
    with open(trava, "w" if minha else "x", encoding="utf-8") as fh:
        fh.write(f"muro-gabiao {time.strftime('%d/%m/%Y %H:%M:%S')}")
    proc = None
    try:
        if abertos():
            raise SystemExit("Há PLAXIS aberto: nada foi feito.")
        from gabiao.plaxis import entrada, fluxo, verificar
        con = {"porta": porta_livre(), "senha": secrets.token_hex(8)}
        print("porta", con["porta"], flush=True)
        proc = subprocess.Popen([fluxo.PROGRAMA, f"--AppServerPort={con['porta']}", f"--AppServerPassword={con['senha']}"])
        for _ in range(40):
            time.sleep(5)
            try:
                fluxo._ligar(con)
                break
            except Exception as e:  # noqa: BLE001
                erro = e
        else:
            raise SystemExit(f"O PLAXIS não respondeu: {erro}")
        for rot, se in (("certa", con["senha"]), ("errada", "errada")):   # ainda sem projeto aberto
            try:
                print("senha", rot, fluxo.conectar(con["porta"], se)[0].connection.request_tokenizer(["point 0 0"]), flush=True)
            except Exception as e:  # noqa: BLE001
                print("senha", rot, "->", type(e).__name__, e, flush=True)
        for nome in sys.argv[2:]:
            arq = Path(nome) if nome.endswith(".json") else RAIZ / "exemplos" / f"{nome}.json"
            bruto, t0 = json.loads(arq.read_text(encoding="utf-8")), time.time()
            print("==", nome, flush=True)
            try:
                r = fluxo.executar(bruto, con=con, log=lambda s: print("  ", s, flush=True))
                for ln in verificar.quadro(entrada.normalizar(bruto), r["v"]):
                    print("  ", *ln, flush=True)
                print("  ", r["v"]["avisos"], r["lido"]["log_api"][:20], flush=True)
            except Exception as e:  # noqa: BLE001
                print("   ERRO", type(e).__name__, e, flush=True)
            print(f"   {time.time() - t0:.0f} s", flush=True)
    finally:
        if proc:
            subprocess.run(["taskkill", "/pid", str(proc.pid), "/t", "/f"], capture_output=True)
        trava.unlink()


if __name__ == "__main__":
    main()

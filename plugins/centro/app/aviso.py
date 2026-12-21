"""Aviso periódico del Centro (hook SessionStart del plugin).

Corre al abrir Claude Code y tarda milisegundos:
  - Si la última medición tiene más de CENTRO_DIAS días (7 por defecto), lanza una medición nueva
    en segundo plano (solo lectura) y sale sin decir nada.
  - En la sesión siguiente compara esa medición con la anterior. Si el puntaje bajó o apareció
    un chequeo en rojo, muestra un aviso de una línea. Si no empeoró nada, no dice nada.
Nunca falla hacia afuera: ante cualquier error sale con 0 y en silencio.
"""
import json, os, subprocess, sys, time
from pathlib import Path

APP = Path(__file__).resolve().parent
DATOS = Path(os.environ.get("CLAUDE_PLUGIN_DATA") or Path.home() / ".centro-claude")
USR = "data/users/local"
DIAS = float(os.environ.get("CENTRO_DIAS") or 7)
ESTADO = DATOS / "aviso.json"


def leer(p, defecto):
    try:
        return json.loads(Path(p).read_text("utf-8"))
    except Exception:
        return defecto


def resumen():
    base = leer(DATOS / "base.json", {})
    docs = base.get("docs") if isinstance(base, dict) and "docs" in base else base
    r = (docs or {}).get(f"{USR}/resumen")
    if isinstance(r, dict) and "data" in r:
        r = r["data"]
    return r if isinstance(r, dict) else None


def rojos(r):
    return sorted(c["titulo"] for c in r.get("chequeos", []) if c.get("estado") == "mal")


def decir(texto):
    print(json.dumps({"systemMessage": texto}, ensure_ascii=False))


def medir_en_segundo_plano():
    log = open(DATOS / "aviso.log", "ab")
    kw = {"stdin": subprocess.DEVNULL, "stdout": log, "stderr": log, "cwd": str(DATOS)}
    if os.name == "nt":
        kw["creationflags"] = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED, NEW_GROUP, NO_WINDOW
    else:
        kw["start_new_session"] = True
    subprocess.Popen([sys.executable, str(APP / "servidor.py"), "--datos", str(DATOS), "--medir"], **kw)


def main():
    if not DATOS.exists():
        return
    r = resumen()
    est = leer(ESTADO, {})
    if not r:
        if not est.get("bienvenida"):
            est["bienvenida"] = time.strftime("%Y-%m-%d")
            ESTADO.write_text(json.dumps(est), "utf-8")
            decir("Centro de Claude Code instalado: /centro:abrir abre el tablero con el estado de tu configuración.")
        return
    generado = r.get("generado", "")
    pend = est.get("pendiente")
    if pend and generado != pend["generado"]:
        antes, ahora = pend["puntaje"], int(r.get("puntaje") or 0)
        nuevos = [t for t in rojos(r) if t not in pend["rojos"]]
        est.pop("pendiente")
        ESTADO.write_text(json.dumps(est), "utf-8")
        partes = []
        if ahora < antes:
            partes.append(f"tu puntaje bajó de {antes} a {ahora}")
        if nuevos:
            partes.append("en rojo: " + ", ".join(nuevos[:3]))
        if partes:
            decir("Centro de Claude Code: " + "; ".join(partes) + ". /centro:abrir para ver qué cambió.")
        return
    if pend and time.time() - pend["lanzado"] < 3600:
        return  # sigue midiendo
    try:
        edad = (time.time() - time.mktime(time.strptime(generado, "%Y-%m-%d %H:%M"))) / 86400
    except ValueError:
        edad = DIAS + 1
    if edad >= DIAS:
        est["pendiente"] = {"generado": generado, "puntaje": int(r.get("puntaje") or 0), "rojos": rojos(r), "lanzado": time.time()}
        ESTADO.write_text(json.dumps(est), "utf-8")
        medir_en_segundo_plano()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)

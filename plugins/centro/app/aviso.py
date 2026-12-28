"""Aviso periódico del Centro (hook SessionStart del plugin).

Corre al abrir Claude Code y tarda milisegundos:
  - Si la última medición tiene más de CENTRO_DIAS días (7 por defecto), lanza una medición nueva
    en segundo plano (solo lectura) y sale sin decir nada.
  - En la sesión siguiente compara esa medición con la anterior. Si el puntaje bajó o apareció
    un chequeo en rojo, muestra un aviso de una línea. Si no empeoró nada, no dice nada.
  - Cada CENTRO_DIAS_PRACTICAS días (15 por defecto) lanza la rutina de prácticas en segundo plano: el
    Claude Code de la persona compara la documentación oficial con la lista de buenas prácticas. Si suma
    o retira alguna, lo avisa en la sesión siguiente.
  - Si hay acceso directo en el escritorio, deja su lanzador apuntando a esta versión del plugin.
Nunca falla hacia afuera: ante cualquier error sale con 0 y en silencio.
"""
import json, os, subprocess, sys, time
from pathlib import Path

APP = Path(__file__).resolve().parent
sys.path.insert(0, str(APP))
import acceso, rutina
DATOS = Path(os.environ.get("CLAUDE_PLUGIN_DATA") or Path.home() / ".centro-claude")
USR = "data/users/local"
DIAS = float(os.environ.get("CENTRO_DIAS") or 7)
DIAS_PRACTICAS = float(os.environ.get("CENTRO_DIAS_PRACTICAS") or 15)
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


def en_segundo_plano(*opciones):
    log = open(DATOS / "aviso.log", "ab")
    kw = {"stdin": subprocess.DEVNULL, "stdout": log, "stderr": log, "cwd": str(DATOS)}
    if os.name == "nt":
        kw["creationflags"] = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED, NEW_GROUP, NO_WINDOW
    else:
        kw["start_new_session"] = True
    subprocess.Popen([sys.executable, str(APP / "servidor.py"), "--datos", str(DATOS), *opciones], **kw)


def rutina_de_practicas(est, r):
    """Avisa lo que sumó la última rutina y, si toca, lanza la próxima.
    Devuelve "dijo" (ya avisó algo), "ocupada" (la rutina corre o se acaba de lanzar: esta sesión no mide) o None."""
    p = rutina.leer(DATOS)
    pend = est.get("practicas")
    if pend:
        if p.get("revisado") and p.get("revisado") != pend.get("revisado"):
            est.pop("practicas")
            ESTADO.write_text(json.dumps(est), "utf-8")
            sumadas = len(p.get("nuevas", [])) - pend.get("nuevas", 0)
            retiradas = len(p.get("obsoletas", [])) - pend.get("obsoletas", 0)
            partes = ([f"{sumadas} buenas prácticas nuevas"] if sumadas > 0 else []) + ([f"{retiradas} que ya no hacen falta"] if retiradas > 0 else [])
            if partes:
                decir("Centro de Claude Code: la documentación oficial cambió; tu rutina encontró " + " y ".join(partes) + ". /centro:abrir para verlas.")
                return "dijo"
            return None
        if rutina.vivo(DATOS) or time.time() - pend.get("lanzado", 0) < 120:
            return "ocupada"  # corriendo, o recién lanzada y todavía sin tomar el candado
        est.pop("practicas")  # terminó con error o se cortó: rutina.toca() decide cuándo reintentar
        ESTADO.write_text(json.dumps(est), "utf-8")
    if not est.get("pendiente") and rutina.toca(DATOS, DIAS_PRACTICAS):
        est["practicas"] = {"revisado": p.get("revisado", ""), "nuevas": len(p.get("nuevas", [])), "obsoletas": len(p.get("obsoletas", [])), "lanzado": time.time()}
        # la rutina mide al terminar: se guarda la línea base para avisar si esa medición empeoró
        est["pendiente"] = {"generado": r.get("generado", ""), "puntaje": int(r.get("puntaje") or 0), "rojos": rojos(r), "lanzado": time.time()}
        ESTADO.write_text(json.dumps(est), "utf-8")
        en_segundo_plano("--practicas")
        return "ocupada"
    return None


def main():
    if os.environ.get("CLAUDE_PLUGIN_DATA"):
        DATOS.mkdir(parents=True, exist_ok=True)  # Claude Code la crea recién cuando algo la nombra: el hook no la nombra
    elif not DATOS.exists():
        return  # sin plugin y sin haber abierto nunca el tablero: no hay nada que avisar
    acceso.refrescar(DATOS, APP / "servidor.py")  # el plugin se actualizó y cambió de carpeta: el acceso directo la sigue
    r = resumen()
    est = leer(ESTADO, {})
    if not r:
        if not est.get("bienvenida"):
            est["bienvenida"] = time.strftime("%Y-%m-%d")
            ESTADO.write_text(json.dumps(est), "utf-8")
            decir("Centro de Claude Code instalado: /centro:abrir abre el tablero con el estado de tu configuración.")
        return
    if rutina_de_practicas(est, r):
        return  # avisó algo, o la rutina está corriendo (al terminar mide ella): no se lanzan dos procesos a la vez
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
        en_segundo_plano("--medir")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)

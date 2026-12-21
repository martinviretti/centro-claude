"""Aplica en tu PC las decisiones que marcaste en el tablero.

Uso:  python aplicar.py decisiones.json [--datos DIR] -> aplica y escribe aplicadas.json (en DIR)
      python aplicar.py decisiones.json --prueba   -> muestra qué haría, sin tocar nada

decisiones.json: lista de {"id", "decision", "nombre", "tipo"} (lo que la rutina lee de la base del tablero).

Qué hace cada decisión:
- skill   apagar  -> skillOverrides[nombre] = "off" en ~/.claude/settings.json
- skill   mantener-> saca ese "off" si estaba
- skill   arreglar-> pone entre comillas la descripción del encabezado YAML (deja copia .bak al lado)
- plugin  apagar / mantener -> enabledPlugins["nombre@marketplace"] = false / true
- conector, agente, revisar -> no se tocan desde acá (quedan anotados)
Antes de cambiar settings.json deja una copia en respaldos/. Todo se deshace marcando lo contrario en el tablero.
"""
import json, re, sys, shutil, time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
if "--datos" in sys.argv:  # carpeta de datos del plugin: respaldos y resultado van ahí
    AQUI = Path(sys.argv[sys.argv.index("--datos") + 1])
    AQUI.mkdir(parents=True, exist_ok=True)
CL = Path.home() / ".claude"
SETTINGS = CL / "settings.json"
prueba = "--prueba" in sys.argv
decs = json.loads(Path(sys.argv[1]).read_text("utf-8"))
hoy = time.strftime("%Y-%m-%d")
NOMBRE_OK = re.compile(r"^[A-Za-z0-9_.:-]{1,80}$")  # nombres raros no se escriben

cfg = json.loads(SETTINGS.read_text("utf-8"))
cambio = False
salida = []

def anotar(d, resultado, aplicado=True):
    salida.append({"id": d["id"], "resultado": resultado, "aplicado": hoy if aplicado else None})
    print(("[prueba] " if prueba else "") + f"{d['tipo']} {d['nombre']}: {resultado}")

def arreglar_skill(nombre):
    for p in (CL / "skills").glob("*/SKILL.md"):
        if p.parent.name != nombre:
            continue
        s = p.read_text("utf-8")
        m = re.match(r"^(---\r?\n)(.*?)(\r?\n---)", s, re.S)
        if not m:
            return "sin encabezado: no se tocó"
        cab = m.group(2)
        lineas = cab.splitlines()
        nuevas = []
        for l in lineas:
            mm = re.match(r"^(description):\s*(.+)$", l)
            if mm and not mm.group(2).startswith(("'", '"', "|", ">")):
                l = "description: " + json.dumps(mm.group(2).strip(), ensure_ascii=False)
            nuevas.append(l)
        nuevo = m.group(1) + "\n".join(nuevas) + m.group(3) + s[m.end():]
        try:
            import yaml
            yaml.safe_load("\n".join(nuevas))
        except ImportError:
            pass
        except Exception as e:
            return "sigue sin parsear, no se tocó: " + str(e).split("\n")[0]
        if not prueba:
            shutil.copy(p, p.with_suffix(".md.bak"))
            p.write_text(nuevo, "utf-8")
        return "encabezado arreglado (copia en SKILL.md.bak)"
    return "no encontré la skill"

for d in decs:
    tipo, dec, nombre = d.get("tipo"), d.get("decision"), str(d.get("nombre", ""))
    if not NOMBRE_OK.match(nombre):
        anotar(d, "nombre con caracteres raros: no se tocó", False); continue
    if tipo == "skill" and dec in ("apagar", "mantener"):
        ov = cfg.setdefault("skillOverrides", {})
        if dec == "apagar" and ov.get(nombre) != "off":
            ov[nombre] = "off"; cambio = True; anotar(d, "apagada")
        elif dec == "mantener" and ov.get(nombre) == "off":
            del ov[nombre]; cambio = True; anotar(d, "prendida otra vez")
        else:
            anotar(d, "ya estaba así")
    elif tipo == "skill" and dec == "arreglar":
        anotar(d, arreglar_skill(nombre))
    elif tipo == "plugin" and dec in ("apagar", "mantener"):
        ep = cfg.setdefault("enabledPlugins", {})
        claves = [k for k in ep if k.split("@")[0] == nombre]
        if not claves:
            anotar(d, "no está en enabledPlugins: no se tocó", False); continue
        quiero = dec == "mantener"
        for k in claves:
            if ep[k] != quiero:
                ep[k] = quiero; cambio = True
        anotar(d, "prendido" if quiero else "apagado")
    elif tipo == "conector" and dec == "apagar":
        anotar(d, "se desconecta a mano en claude.ai → Configuración → Conectores", False)
    else:
        anotar(d, "solo anotado (no hay nada que cambiar en la PC)", dec in ("mantener", "revisar"))

if cambio and not prueba:
    (AQUI / "respaldos").mkdir(exist_ok=True)
    shutil.copy(SETTINGS, AQUI / "respaldos" / f"settings-{time.strftime('%Y%m%d-%H%M%S')}.json")
    tmp = SETTINGS.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), "utf-8")
    json.loads(tmp.read_text("utf-8"))  # parsea antes de reemplazar
    tmp.replace(SETTINGS)
if not prueba:
    (AQUI / "aplicadas.json").write_text(json.dumps(salida, ensure_ascii=False, indent=1), "utf-8")
print(f"{len(salida)} decisiones procesadas" + (" (prueba, sin cambios)" if prueba else ""))

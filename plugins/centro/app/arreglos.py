"""Aplica arreglos concretos a la configuración de Claude Code, con respaldo y deshacer.

Un plan (lo propone Claude en solo lectura, lo aplica este módulo) es:
  {"resumen": str, "por_que": str, "fuente": url, "pasos": [paso, ...]}
Pasos posibles:
  {"tipo": "editar",   "archivo": ruta, "antes": texto exacto (una sola vez), "despues": texto}
  {"tipo": "crear",    "archivo": ruta, "contenido": texto}           (archivo nuevo)
  {"tipo": "papelera", "archivo": ruta}                                (skill, agente o comando: se mueve, no se borra)
  {"tipo": "ajuste",   "archivo": settings.json (opcional), "op": "agregar|quitar|poner",
                       "clave": "permissions.deny", "valor": ...}      (JSON, sin leer el resto del archivo)
Solo toca archivos de configuración de Claude Code dentro de tu carpeta de usuario.
"""
import json, re, shutil, time
from pathlib import Path

H = Path.home()
CL = H / ".claude"
MD_SUELTOS = {"CLAUDE.md", "CLAUDE.local.md", "REVIEW.md"}
CARPETAS_CL = {"skills", "agents", "commands", "rules", "output-styles"}
SETTINGS = {"settings.json", "settings.local.json"}
PROHIBIDO = re.compile(r"(^|[\\/])(\.env[^\\/]*|\.credentials\.json|credentials[^\\/]*|.*secret[^\\/]*|.*\.(pem|key|p12|pfx))$", re.I)


class ErrorArreglo(Exception):
    pass


def ruta(p, base_home=None):
    h = Path(base_home) if base_home else H
    p = Path(str(p).replace("~", str(h), 1) if str(p).startswith("~") else p)
    return p.resolve()


def permitido(p: Path, tipo, base_home=None):
    """Qué archivos puede tocar cada tipo de paso."""
    h = (Path(base_home) if base_home else H).resolve()
    try:
        rel = p.relative_to(h)
    except ValueError:
        return False
    if PROHIBIDO.search(str(p)) or ".git" in rel.parts:
        return False
    partes = rel.parts
    if tipo == "ajuste":
        return p.name in SETTINGS and len(partes) >= 2 and partes[-2] == ".claude"
    if p.name in SETTINGS:
        return False  # settings solo por "ajuste", así no hace falta leer el archivo entero
    if p.name in MD_SUELTOS:
        return not (partes[:2] in ((".claude", "projects"), (".claude", "plugins")))
    if ".claude" in partes:
        i = len(partes) - 1 - partes[::-1].index(".claude")
        resto = partes[i + 1:]
        if resto[:1] in (("projects",), ("plugins",), ("scheduled-tasks",)):
            return False
        return bool(resto) and resto[0] in CARPETAS_CL
    return False


def frontmatter_ok(texto):
    """Encabezado YAML simple: cada línea 'clave: valor' y sin ': ' suelto en valores sin comillas."""
    if not texto.startswith("---"):
        return True
    fin = texto.find("\n---", 3)
    if fin < 0:
        return False
    for linea in texto[3:fin].strip("\n").splitlines():
        if not linea.strip() or linea.startswith((" ", "\t", "#", "-")):
            continue
        m = re.match(r"^([\w-]+):\s?(.*)$", linea)
        if not m:
            return False
        v = m.group(2).strip()
        if v and v[0] not in "\"'|>[{" and ": " in v:
            return False
    return True


def _clave(d, clave):
    partes = clave.split(".")
    for k in partes[:-1]:
        if not isinstance(d.get(k), dict):
            d[k] = {}
        d = d[k]
    return d, partes[-1]


def _ajustar(datos, paso):
    op, clave, valor = paso.get("op"), str(paso.get("clave", "")), paso.get("valor")
    if not re.fullmatch(r"[A-Za-z0-9_$.-]{1,120}", clave) or clave.split(".")[0] == "env":
        raise ErrorArreglo(f"clave no permitida: {clave}")
    padre, k = _clave(datos, clave)
    if op == "agregar":
        lista = padre.get(k)
        if lista is None:
            padre[k] = lista = []
        if not isinstance(lista, list):
            raise ErrorArreglo(f"{clave} no es una lista")
        if valor not in lista:
            lista.append(valor)
        return f"agregado a {clave}: {valor}"
    if op == "quitar":
        if isinstance(padre.get(k), list) and valor is not None:
            if valor not in padre[k]:
                raise ErrorArreglo(f"{valor} no está en {clave}")
            padre[k].remove(valor)
            return f"quitado de {clave}: {valor}"
        if k not in padre:
            raise ErrorArreglo(f"{clave} no existe")
        del padre[k]
        return f"quitado {clave}"
    if op == "poner":
        padre[k] = valor
        return f"{clave} = {json.dumps(valor, ensure_ascii=False)}"
    raise ErrorArreglo(f"operación desconocida: {op}")


def preparar(plan, base_home=None):
    """Valida el plan entero y calcula el resultado sin escribir nada. Devuelve la lista de cambios."""
    pasos = plan.get("pasos") or []
    if not isinstance(pasos, list) or len(pasos) > 30:
        raise ErrorArreglo("plan inválido")
    cambios, nuevos = [], {}  # nuevos: contenido en memoria de cada archivo ya tocado por un paso anterior
    for i, paso in enumerate(pasos, 1):
        tipo = paso.get("tipo")
        if tipo == "ajuste" and not paso.get("archivo"):
            p = ((Path(base_home) if base_home else H) / ".claude" / "settings.json").resolve()
        else:
            p = ruta(paso.get("archivo") or "", base_home)
        if tipo not in ("editar", "crear", "papelera", "ajuste") or not permitido(p, tipo, base_home):
            raise ErrorArreglo(f"paso {i}: no se puede tocar {p}")
        if tipo == "papelera":
            if not p.exists():
                raise ErrorArreglo(f"paso {i}: no existe {p}")
            objetivo = p.parent if p.name == "SKILL.md" else p
            cambios.append({"tipo": "papelera", "archivo": str(objetivo), "texto": f"mover a la papelera: {objetivo}"})
            continue
        if tipo == "crear":
            if p.exists() or str(p) in nuevos:
                raise ErrorArreglo(f"paso {i}: {p} ya existe")
            texto = str(paso.get("contenido", ""))
            texto_ok = texto
            desc = f"crear {p}"
        else:
            actual = nuevos.get(str(p))
            if actual is None:
                if not p.exists() and tipo == "editar":
                    raise ErrorArreglo(f"paso {i}: no existe {p}")
                actual = p.read_text("utf-8-sig") if p.exists() else "{}"
            if tipo == "editar":
                antes, despues = str(paso.get("antes", "")), str(paso.get("despues", ""))
                if not antes or actual.count(antes) != 1:
                    raise ErrorArreglo(f"paso {i}: el texto a reemplazar no aparece exactamente una vez en {p.name}")
                texto_ok = actual.replace(antes, despues)
                desc = f"editar {p}"
            else:
                try:
                    datos = json.loads(actual or "{}")
                except ValueError:
                    raise ErrorArreglo(f"paso {i}: {p} no es JSON válido; no lo toco")
                desc = f"{p.name}: " + _ajustar(datos, paso)
                texto_ok = json.dumps(datos, ensure_ascii=False, indent=2) + "\n"
        if p.suffix == ".json":
            json.loads(texto_ok)
        if p.suffix == ".md" and not frontmatter_ok(texto_ok):
            raise ErrorArreglo(f"paso {i}: el encabezado de {p.name} quedaría roto")
        nuevos[str(p)] = texto_ok
        cambios.append({"tipo": tipo, "archivo": str(p), "texto": desc})
    return cambios, nuevos


def aplicar(plan, datos_dir, base_home=None):
    cambios, nuevos = preparar(plan, base_home)
    if not cambios:
        raise ErrorArreglo("el plan no tiene cambios")
    ident = time.strftime("%Y%m%d-%H%M%S")
    carpeta = Path(datos_dir) / "respaldos" / "arreglos" / ident
    carpeta.mkdir(parents=True, exist_ok=True)
    manifiesto = []
    for archivo, texto in nuevos.items():
        p = Path(archivo)
        reg = {"archivo": archivo, "existia": p.exists()}
        if p.exists():
            reg["copia"] = str(carpeta / f"{len(manifiesto)}-{p.name}")
            shutil.copy2(p, reg["copia"])
        manifiesto.append(reg)
    for c in cambios:
        if c["tipo"] == "papelera":
            destino = Path(datos_dir) / "papelera" / ident / Path(c["archivo"]).name
            manifiesto.append({"archivo": c["archivo"], "papelera": str(destino)})
    (carpeta / "manifiesto.json").write_text(json.dumps({"resumen": plan.get("resumen", ""), "cambios": manifiesto}, ensure_ascii=False, indent=1), "utf-8")
    for archivo, texto in nuevos.items():
        p = Path(archivo)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".centro-tmp")
        tmp.write_text(texto, "utf-8")
        tmp.replace(p)
    for m in manifiesto:
        if "papelera" in m:
            Path(m["papelera"]).parent.mkdir(parents=True, exist_ok=True)
            shutil.move(m["archivo"], m["papelera"])
    registrar(datos_dir, {"id": ident, "fecha": time.strftime("%Y-%m-%d %H:%M"), "resumen": plan.get("resumen", ""), "cambios": [c["texto"] for c in cambios], "estado": "aplicado"})
    return ident, [c["texto"] for c in cambios]


def deshacer(ident, datos_dir):
    if not re.fullmatch(r"\d{8}-\d{6}", str(ident)):
        raise ErrorArreglo("id inválido")
    carpeta = Path(datos_dir) / "respaldos" / "arreglos" / ident
    man = json.loads((carpeta / "manifiesto.json").read_text("utf-8"))
    hecho = []
    for m in reversed(man["cambios"]):
        if "papelera" in m:
            if Path(m["papelera"]).exists() and not Path(m["archivo"]).exists():
                shutil.move(m["papelera"], m["archivo"])
                hecho.append(f"recuperado {m['archivo']}")
        elif m["existia"]:
            shutil.copy2(m["copia"], m["archivo"])
            hecho.append(f"restaurado {m['archivo']}")
        elif Path(m["archivo"]).exists():
            Path(m["archivo"]).unlink()
            hecho.append(f"borrado {m['archivo']} (lo había creado el arreglo)")
    registrar(datos_dir, {"id": ident, "estado": "deshecho"})
    return hecho


def registrar(datos_dir, entrada):
    f = Path(datos_dir) / "arreglos.json"
    try:
        lista = json.loads(f.read_text("utf-8"))
    except Exception:
        lista = []
    previo = next((x for x in lista if x.get("id") == entrada["id"]), None)
    if previo:
        previo.update(entrada)
    else:
        lista.append(entrada)
    f.write_text(json.dumps(lista[-200:], ensure_ascii=False, indent=1), "utf-8")


def historial(datos_dir):
    try:
        return json.loads((Path(datos_dir) / "arreglos.json").read_text("utf-8"))
    except Exception:
        return []

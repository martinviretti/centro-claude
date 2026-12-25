"""Aplica arreglos concretos a la configuración de Claude Code, con respaldo y deshacer.

Un plan (lo propone Claude en solo lectura, lo aplica este módulo) es:
  {"resumen": str, "por_que": str, "fuente": url, "pasos": [paso, ...]}
Pasos posibles:
  {"tipo": "editar",   "archivo": ruta, "antes": texto exacto (una sola vez), "despues": texto}
  {"tipo": "crear",    "archivo": ruta, "contenido": texto}           (archivo nuevo)
  {"tipo": "papelera", "archivo": ruta}                                (skill, agente o comando: se mueve, no se borra)
  {"tipo": "ajuste",   "archivo": settings.json (opcional), "op": "agregar|quitar|poner",
                       "clave": "permissions.deny", "valor": ...}      (JSON por clave, solo claves de la lista blanca)

El plan es entrada NO confiable (lo escribe un modelo que leyó archivos de terceros). Por eso:
  - solo toca configuración de Claude Code dentro de la carpeta de usuario, con rutas absolutas;
  - en settings.json solo cierra cosas (agrega deny/ask, apaga plugins y skills, quita allow) y como única
    apertura acepta una regla allow concreta de Bash o WebFetch;
  - valida el plan entero antes de escribir y, si algo falla a mitad de camino, vuelve todo atrás;
  - cada arreglo tiene id único, respaldo propio y se deshace solo si nadie tocó esos archivos después.
"""
import hashlib, json, os, re, secrets, shutil, threading, time
from pathlib import Path

H = Path.home()
CL = H / ".claude"
MD_SUELTOS = {"CLAUDE.md", "CLAUDE.local.md", "REVIEW.md"}
CARPETAS_CL = {"skills", "agents", "commands", "rules", "output-styles"}
SETTINGS = {"settings.json", "settings.local.json"}
INTERNAS = {"plugins", "projects", "scheduled-tasks"}  # carpetas de ~/.claude que maneja Claude Code
PROHIBIDO = re.compile(r"(^|[\\/])(\.env[^\\/]*|\.credentials\.json|credentials[^\\/]*|.*secret[^\\/]*|.*\.(pem|key|p12|pfx))$", re.I)
ID_RX = re.compile(r"\d{8}-\d{6}-[0-9a-f]{6}")
MAX_RESPALDOS = 100
BOM = b"\xef\xbb\xbf"
candado = threading.Lock()  # el servidor atiende pedidos en paralelo: aplicar y deshacer van de a uno

# Claves de settings.json que un arreglo puede tocar, y cómo.
CLAVES_LISTA = {"permissions.allow", "permissions.deny", "permissions.ask"}
CLAVES_MAPA = {"enabledPlugins": bool, "skillOverrides": str}  # enabledPlugins.<plugin> = true/false; skillOverrides.<skill> = "off"


class ErrorArreglo(Exception):
    pass


def ruta(p, base_home=None):
    """Solo rutas absolutas o que empiezan con ~/ (una relativa dependería del directorio del servidor)."""
    h = Path(base_home) if base_home else H
    t = str(p)
    if re.match(r"^~[\\/]", t):
        p = h / t[2:]
    else:
        p = Path(t)
        if not t or not p.is_absolute():
            raise ErrorArreglo(f"ruta no absoluta: {t or '(vacía)'}")
    return p.resolve()


def permitido(p: Path, tipo, base_home=None):
    """Qué archivos puede tocar cada tipo de paso."""
    h = (Path(base_home) if base_home else H).resolve()
    try:
        rel = p.relative_to(h)
    except ValueError:
        return False
    partes = tuple(x.lower() for x in rel.parts)  # Windows y macOS no distinguen mayúsculas
    nombre = p.name.lower()
    if PROHIBIDO.search(str(p)) or ".git" in partes or not partes:
        return False
    if partes[0] == ".claude" and len(partes) > 1 and partes[1] in INTERNAS:
        return False
    if tipo == "ajuste":
        return nombre in SETTINGS and len(partes) >= 2 and partes[-2] == ".claude"
    if nombre in SETTINGS:
        return False  # settings solo por "ajuste", así no hace falta leer el archivo entero
    if nombre in {m.lower() for m in MD_SUELTOS} and tipo != "papelera":
        return True
    if ".claude" in partes:
        i = len(partes) - 1 - partes[::-1].index(".claude")
        resto = partes[i + 1:]
        # siempre adentro de una carpeta de tipo: skills/x, agents/x.md (nunca la carpeta skills entera)
        return len(resto) >= 2 and resto[0] in CARPETAS_CL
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


def regla_allow_segura(v):
    """Única apertura posible: un comando de Bash concreto o un dominio de WebFetch. Nada de comodines,
    encadenar comandos ni reglas de Read/Edit/Write (una de Edit sobre settings.json abriría todo lo demás)."""
    if not isinstance(v, str):
        return False
    m = re.fullmatch(r"Bash\(([^()*]+)\)", v)
    if m:
        return not re.search(r"[;&|<>`$\n\r]", m.group(1)) and bool(m.group(1).strip())
    return re.fullmatch(r"WebFetch\(domain:[A-Za-z0-9.-]+\.[A-Za-z]{2,}\)", v) is not None


def _ajustar(datos, paso):
    op, clave, valor = paso.get("op"), paso.get("clave"), paso.get("valor")
    if not isinstance(clave, str) or not re.fullmatch(r"[A-Za-z0-9_$.:@/-]{1,160}", clave):
        raise ErrorArreglo(f"clave inválida: {clave}")
    if clave in CLAVES_LISTA:
        lista = datos.setdefault("permissions", {}) if isinstance(datos.get("permissions", {}), dict) else None
        if lista is None:
            raise ErrorArreglo("permissions no es un objeto")
        k = clave.split(".")[1]
        actual = lista.setdefault(k, [])
        if not isinstance(actual, list):
            raise ErrorArreglo(f"{clave} no es una lista")
        if not isinstance(valor, str) or not valor.strip():
            raise ErrorArreglo(f"{clave}: el valor tiene que ser una regla de texto")
        if op == "agregar":
            if k == "allow" and not regla_allow_segura(valor):
                raise ErrorArreglo(f"no agrego la regla allow amplia {valor}: tiene que nombrar un comando o archivo concreto, sin *")
            if valor not in actual:
                actual.append(valor)
            return f"agregado a {clave}: {valor}"
        if op == "quitar":
            if k != "allow":
                raise ErrorArreglo(f"no quito reglas de {clave}: eso abriría permisos; hacelo a mano si lo querés")
            if valor not in actual:
                raise ErrorArreglo(f"{valor} no está en {clave}")
            actual.remove(valor)
            return f"quitado de {clave}: {valor}"
        raise ErrorArreglo(f"{clave} solo admite agregar o quitar")
    base, _, item = clave.partition(".")
    if base in CLAVES_MAPA and item:
        mapa = datos.setdefault(base, {})
        if not isinstance(mapa, dict):
            raise ErrorArreglo(f"{base} no es un objeto")
        if op == "poner":
            if base == "enabledPlugins" and valor is not False:
                raise ErrorArreglo("enabledPlugins solo acepta false: un arreglo apaga plugins, no los prende (un plugin puede traer hooks)")
            if base == "skillOverrides" and valor != "off":
                raise ErrorArreglo('skillOverrides solo acepta "off" (para prender una skill, quitá la clave)')
            mapa[item] = valor
            return f"{clave} = {json.dumps(valor, ensure_ascii=False)}"
        raise ErrorArreglo(f"{base} solo admite poner (quitar la clave volvería a prender algo)")
    raise ErrorArreglo(f"clave no permitida: {clave} (solo permisos allow/deny/ask, enabledPlugins y skillOverrides)")


def _leer(p: Path):
    """Texto con saltos \\n, más el formato original (BOM y tipo de salto) para respetarlo al escribir."""
    crudo = p.read_bytes()
    bom = crudo.startswith(BOM)
    texto = crudo[len(BOM) if bom else 0:].decode("utf-8")
    nl = "\r\n" if "\r\n" in texto else "\n"
    return texto.replace("\r\n", "\n"), {"bom": bom, "nl": nl}


def _bytes(texto, formato):
    b = texto.replace("\r\n", "\n").replace("\n", formato["nl"]).encode("utf-8")
    return (BOM + b) if formato["bom"] else b


def _texto(paso, campo, i, vacio=False):
    v = paso.get(campo, "")
    if not isinstance(v, str) or (not vacio and not v):
        raise ErrorArreglo(f"paso {i}: '{campo}' tiene que ser texto")
    return v.replace("\r\n", "\n")


def preparar(plan, base_home=None):
    """Valida el plan entero y calcula el resultado sin escribir nada. Devuelve (cambios, nuevos)."""
    try:
        return _preparar(plan, base_home)
    except ErrorArreglo:
        raise
    except (TypeError, AttributeError, KeyError, ValueError, OSError) as e:
        raise ErrorArreglo(f"plan inválido: {type(e).__name__}: {e}")


def _preparar(plan, base_home):
    if not isinstance(plan, dict):
        raise ErrorArreglo("el plan tiene que ser un objeto JSON")
    pasos = plan.get("pasos") or []
    if not isinstance(pasos, list) or len(pasos) > 30 or not all(isinstance(x, dict) for x in pasos):
        raise ErrorArreglo("'pasos' tiene que ser una lista de objetos (máximo 30)")
    cambios, nuevos, formatos, papeleras = [], {}, {}, []
    for i, paso in enumerate(pasos, 1):
        tipo = paso.get("tipo")
        if tipo not in ("editar", "crear", "papelera", "ajuste"):
            raise ErrorArreglo(f"paso {i}: tipo desconocido {tipo}")
        if tipo == "ajuste" and not paso.get("archivo"):
            p = ((Path(base_home) if base_home else H) / ".claude" / "settings.json").resolve()
        else:
            archivo = paso.get("archivo")
            if not isinstance(archivo, str):
                raise ErrorArreglo(f"paso {i}: 'archivo' tiene que ser una ruta")
            p = ruta(archivo, base_home)
        if tipo == "papelera":
            objetivo = p.parent if p.name == "SKILL.md" else p
            if not permitido(objetivo, tipo, base_home) or not permitido(p, tipo, base_home):
                raise ErrorArreglo(f"paso {i}: no se puede mandar a la papelera {objetivo}")
            if not objetivo.exists():
                raise ErrorArreglo(f"paso {i}: no existe {objetivo}")
            for otro in papeleras:
                if otro == objetivo or otro in objetivo.parents or objetivo in otro.parents:
                    raise ErrorArreglo(f"paso {i}: {objetivo} ya va a la papelera en otro paso")
            papeleras.append(objetivo)
            cambios.append({"tipo": "papelera", "archivo": str(objetivo), "texto": f"mover a la papelera: {objetivo}"})
            continue
        if not permitido(p, tipo, base_home):
            raise ErrorArreglo(f"paso {i}: no se puede tocar {p}")
        clave = str(p)
        if tipo == "crear":
            if p.exists() or clave in nuevos:
                raise ErrorArreglo(f"paso {i}: {p} ya existe")
            texto_ok = _texto(paso, "contenido", i)
            formatos[clave] = {"bom": False, "nl": "\n"}
            desc = f"crear {p}"
        else:
            actual = nuevos.get(clave)
            if actual is None:
                if p.exists():
                    actual, formatos[clave] = _leer(p)
                elif tipo == "editar":
                    raise ErrorArreglo(f"paso {i}: no existe {p}")
                else:
                    actual, formatos[clave] = "{}", {"bom": False, "nl": "\n"}
            if tipo == "editar":
                antes, despues = _texto(paso, "antes", i), _texto(paso, "despues", i, vacio=True)
                if actual.count(antes) != 1:
                    raise ErrorArreglo(f"paso {i}: el texto a reemplazar no aparece exactamente una vez en {p.name}")
                texto_ok = actual.replace(antes, despues)
                desc = f"editar {p}"
            else:
                try:
                    datos = json.loads(actual or "{}")
                except ValueError:
                    raise ErrorArreglo(f"paso {i}: {p} no es JSON válido; no lo toco")
                if not isinstance(datos, dict):
                    raise ErrorArreglo(f"paso {i}: {p} no es un objeto JSON")
                desc = f"{p.name}: " + _ajustar(datos, paso)
                texto_ok = json.dumps(datos, ensure_ascii=False, indent=2) + "\n"
        if p.suffix == ".json":
            json.loads(texto_ok)
        if p.suffix == ".md" and not frontmatter_ok(texto_ok):
            raise ErrorArreglo(f"paso {i}: el encabezado de {p.name} quedaría roto")
        nuevos[clave] = texto_ok
        cambios.append({"tipo": tipo, "archivo": clave, "texto": desc})
    for obj in papeleras:  # nada se edita adentro de algo que se va a la papelera
        for archivo in nuevos:
            if Path(archivo) == obj or obj in Path(archivo).parents:
                raise ErrorArreglo(f"{archivo} se edita y también va a la papelera")
    return cambios, {k: _bytes(v, formatos[k]) for k, v in nuevos.items()}


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _carpetas_faltantes(p: Path):
    falta = []
    for d in p.parents:
        if d.exists():
            break
        falta.append(str(d))
    return falta  # de la más profunda a la más alta


def _revertir(manifiesto):
    """Vuelve atrás lo que se llegó a hacer (al fallar aplicar o al deshacer). Devuelve (hecho, pendiente)."""
    hecho, pendiente = [], []
    for m in reversed(manifiesto):
        try:
            if "papelera" in m:
                if not m.get("movido"):
                    continue
                if Path(m["papelera"]).exists() and not Path(m["archivo"]).exists():
                    os.rename(m["papelera"], m["archivo"])
                    hecho.append(f"recuperado {m['archivo']}")
                else:
                    pendiente.append(f"no pude recuperar {m['archivo']}: quedó en {m['papelera']}")
                continue
            if not m.get("escrito"):
                continue
            if m["existia"]:
                shutil.copy2(m["copia"], m["archivo"])
                hecho.append(f"restaurado {m['archivo']}")
            elif Path(m["archivo"]).exists():
                Path(m["archivo"]).unlink()
                hecho.append(f"borrado {m['archivo']} (lo había creado el arreglo)")
            for d in m.get("carpetas_creadas", []):
                try:
                    Path(d).rmdir()  # solo si quedó vacía
                except OSError:
                    pass
        except OSError as e:
            pendiente.append(f"no pude volver atrás {m['archivo']}: {e}")
    return hecho, pendiente


def aplicar(plan, datos_dir, base_home=None):
    with candado:
        cambios, nuevos = preparar(plan, base_home)
        if not cambios:
            raise ErrorArreglo("el plan no tiene cambios")
        raiz = Path(datos_dir) / "respaldos" / "arreglos"
        raiz.mkdir(parents=True, exist_ok=True)
        while True:
            ident = time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3)
            carpeta = raiz / ident
            try:
                carpeta.mkdir()
                break
            except FileExistsError:
                continue
        resumen = plan.get("resumen", "") if isinstance(plan.get("resumen", ""), str) else ""
        manifiesto = []
        for n, (archivo, contenido) in enumerate(nuevos.items()):
            p = Path(archivo)
            reg = {"archivo": archivo, "existia": p.exists(), "sha_escrito": _sha(contenido), "carpetas_creadas": _carpetas_faltantes(p)}
            if p.exists():
                reg["copia"] = str(carpeta / f"{n}-{p.name}")
                shutil.copy2(p, reg["copia"])
            manifiesto.append(reg)
        for n, c in enumerate(x for x in cambios if x["tipo"] == "papelera"):
            destino = Path(datos_dir) / "papelera" / ident / f"{n}-{Path(c['archivo']).name}"
            manifiesto.append({"archivo": c["archivo"], "papelera": str(destino)})
        guardar_manifiesto = lambda: (carpeta / "manifiesto.json").write_text(json.dumps({"resumen": resumen, "cambios": manifiesto}, ensure_ascii=False, indent=1), "utf-8")
        guardar_manifiesto()
        registrar(datos_dir, {"id": ident, "fecha": time.strftime("%Y-%m-%d %H:%M"), "resumen": resumen, "cambios": [c["texto"] for c in cambios], "estado": "aplicando"})
        try:
            for reg in manifiesto:
                if "papelera" in reg:
                    continue
                p = Path(reg["archivo"])
                p.parent.mkdir(parents=True, exist_ok=True)
                reg["escrito"] = True
                _reemplazar(p, nuevos[reg["archivo"]])
            for reg in manifiesto:
                if "papelera" in reg:
                    Path(reg["papelera"]).parent.mkdir(parents=True, exist_ok=True)
                    # rename y no shutil.move: o se mueve entero o no se mueve. shutil.move, si hay un archivo
                    # abierto adentro, copia todo y deja la carpeta original a medio borrar.
                    os.rename(reg["archivo"], reg["papelera"])
                    reg["movido"] = True
        except Exception as e:
            hecho, pendiente = _revertir(manifiesto)
            for reg in manifiesto:
                if "papelera" in reg and not reg.get("movido") and Path(reg["papelera"]).exists():
                    pendiente.append(f"revisá {reg['archivo']}: quedó algo en {reg['papelera']}")
            guardar_manifiesto()
            registrar(datos_dir, {"id": ident, "estado": "fallido" if not pendiente else "fallido, revisar a mano", "detalle": pendiente})
            raise ErrorArreglo(f"falló al escribir ({e}); volví todo atrás" + (f", salvo: {'; '.join(pendiente)}" if pendiente else ""))
        guardar_manifiesto()
        registrar(datos_dir, {"id": ident, "estado": "aplicado"})
        _rotar(raiz, datos_dir)
        return ident, [c["texto"] for c in cambios]


def deshacer(ident, datos_dir):
    with candado:
        if not ID_RX.fullmatch(str(ident)):
            raise ErrorArreglo("id inválido")
        estado = next((x.get("estado") for x in historial(datos_dir) if x.get("id") == ident), None)
        if estado != "aplicado":
            raise ErrorArreglo(f"ese arreglo no se puede deshacer (estado: {estado or 'desconocido'})")
        carpeta = Path(datos_dir) / "respaldos" / "arreglos" / ident
        try:
            man = json.loads((carpeta / "manifiesto.json").read_text("utf-8"))
        except (OSError, ValueError):
            registrar(datos_dir, {"id": ident, "estado": "respaldo vencido"})
            raise ErrorArreglo("ya no está el respaldo de ese arreglo (se guardan los últimos %d); no se puede deshacer" % MAX_RESPALDOS)
        # si alguien tocó esos archivos después (otro arreglo o una edición a mano), no piso su cambio
        cambiados = []
        for m in man["cambios"]:
            if "sha_escrito" in m:
                p = Path(m["archivo"])
                if not p.exists() or _sha(p.read_bytes()) != m["sha_escrito"]:
                    cambiados.append(p.name)
        if cambiados:
            raise ErrorArreglo("estos archivos cambiaron después del arreglo: " + ", ".join(cambiados)
                               + ". Deshacé primero los arreglos más nuevos, o restauralos a mano desde " + str(carpeta))
        hecho, pendiente = _revertir(man["cambios"])
        registrar(datos_dir, {"id": ident, "estado": "deshecho" if not pendiente else "deshecho a medias", "detalle": pendiente})
        return hecho + pendiente


def _rotar(raiz: Path, datos_dir):
    """Los respaldos copian archivos enteros (settings.json incluido): se guardan los últimos MAX_RESPALDOS."""
    viejos = sorted((d for d in raiz.iterdir() if d.is_dir() and ID_RX.fullmatch(d.name)), key=lambda d: d.name)[:-MAX_RESPALDOS]
    for d in viejos:
        shutil.rmtree(d, ignore_errors=True)
        if any(x.get("id") == d.name and x.get("estado") == "aplicado" for x in historial(datos_dir)):
            registrar(datos_dir, {"id": d.name, "estado": "respaldo vencido"})


def recuperar(datos_dir):
    """Al arrancar el servidor: si un arreglo quedó "aplicando" (el proceso se cortó a mitad), lo vuelve atrás."""
    with candado:
        for x in historial(datos_dir):
            if x.get("estado") != "aplicando" or not ID_RX.fullmatch(str(x.get("id", ""))):
                continue
            ident = x["id"]
            try:
                man = json.loads((Path(datos_dir) / "respaldos" / "arreglos" / ident / "manifiesto.json").read_text("utf-8"))["cambios"]
            except (OSError, ValueError, KeyError):
                registrar(datos_dir, {"id": ident, "estado": "fallido, revisar a mano", "detalle": ["se cortó a mitad y no encontré su respaldo"]})
                continue
            for m in man:  # no se sabe hasta dónde llegó: se revierte lo que haya pasado
                if "papelera" in m:
                    m["movido"] = Path(m["papelera"]).exists()
                elif m["existia"] and Path(m.get("copia", "")).is_file():
                    m["escrito"] = True
                elif not m["existia"] and Path(m["archivo"]).exists() and _sha(Path(m["archivo"]).read_bytes()) == m["sha_escrito"]:
                    m["escrito"] = True
            hecho, pendiente = _revertir(man)
            registrar(datos_dir, {"id": ident, "estado": "fallido" if not pendiente else "fallido, revisar a mano",
                                  "detalle": ["se cortó a mitad; lo volví atrás al arrancar"] + pendiente})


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
    _reemplazar(f, json.dumps(lista[-200:], ensure_ascii=False, indent=1).encode("utf-8"))


def _reemplazar(destino: Path, contenido: bytes):
    """Escritura atómica. En Windows, reemplazar falla si otro proceso (el antivirus, un indexador) tiene el
    archivo abierto un instante: se reintenta unas veces antes de rendirse."""
    tmp = destino.with_name(destino.name + ".centro-tmp")
    tmp.write_bytes(contenido)
    for intento in range(10):
        try:
            tmp.replace(destino)
            return
        except PermissionError:
            if intento == 9:
                tmp.unlink(missing_ok=True)
                raise
            time.sleep(0.05 * (intento + 1))


def historial(datos_dir):
    try:
        return json.loads((Path(datos_dir) / "arreglos.json").read_text("utf-8"))
    except Exception:
        return []

"""Centro de comando Claude Code: relevamiento de SOLO LECTURA de tu Claude Code.

Qué lee:
  - ~/.claude/settings.json y settings.local.json: solo permisos, modo, modelo, plugins, skillOverrides y la lista de hooks.
    De "env" solo los nombres de las variables, nunca sus valores.
  - ~/.claude.json: contadores de uso de skills y plugins, método de instalación y la lista de carpetas donde usaste Claude Code.
  - ~/.claude/skills, ~/.claude/agents, ~/.claude/commands, los plugins instalados y su encabezado (nombre, descripción, largo).
  - Cada CLAUDE.md (global, de cada proyecto conocido y los que encuentre en tu carpeta de usuario), .claude/ de cada proyecto
    y la cantidad de memorias automáticas y rutinas programadas.
  - Las últimas 50 sesiones (~/.claude/projects/*.jsonl): SOLO nombres de herramientas, skills, subagentes y horas activas.
Qué NO lee: contenido de tus conversaciones, valores de variables de entorno, headers o tokens de MCP, documentos ni código.
No cambia nada. Escribe conexion.json (o la ruta de --salida) con lo que el tablero necesita.

Uso:  python centro_claude.py
"""
import json, os, re, glob, time, sys, shutil
from collections import Counter
from pathlib import Path

AQUI = Path(__file__).resolve().parent
H = Path.home()
CL = H / ".claude"
VENTANA_SESIONES = 50
DIAS_VIEJO = 120
KIT = 1


def avisar(texto):
    """Avance para el tablero (lo muestra mientras mide). Va por stderr con un prefijo: no ensucia la salida."""
    print("@@" + texto, file=sys.stderr, flush=True)


def cargar(p):
    try:
        return json.loads(Path(p).read_text("utf-8-sig")), None
    except FileNotFoundError:
        return None, "no existe"
    except json.JSONDecodeError as e:
        return None, f"no parsea (línea {e.lineno}, col {e.colno})"
    except Exception as e:
        return None, str(e)[:80]


def fm(p):
    """frontmatter de un .md: (dict|None, error, lineas_del_cuerpo)"""
    s = Path(p).read_text("utf-8", errors="replace")
    m = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n?(.*)$", s, re.S)
    if not m:
        return None, "sin encabezado", s.count("\n")
    try:
        import yaml
        d = yaml.safe_load(m.group(1))
        if not isinstance(d, dict):
            return None, "encabezado inválido", m.group(2).count("\n")
        return d, None, m.group(2).count("\n")
    except ImportError:
        bloque = m.group(1)
        # sin PyYAML: detectamos el error típico (": " sin comillas dentro de un valor)
        for linea in bloque.splitlines():
            mm = re.match(r"^(\w[\w-]*):\s+(.*)$", linea)
            if mm and not mm.group(2).startswith(("'", '"', "|", ">")) and ": " in mm.group(2):
                return None, "YAML roto: ': ' sin comillas en " + mm.group(1), m.group(2).count("\n")
        return dict(re.findall(r"^(\w[\w-]*):\s*(.*)$", bloque, re.M)), None, m.group(2).count("\n")
    except Exception as e:
        return None, "YAML roto: " + str(e).split("\n")[0][:120], m.group(2).count("\n")


def tok(*txt):
    return round(sum(len(str(t or "")) for t in txt) / 4)


def fecha(ms):
    if not ms:
        return None
    return time.strftime("%Y-%m-%d", time.localtime(ms / 1000 if ms > 1e11 else ms))


def casa(p):
    return str(p).replace(str(H), "~")


SEG = json.loads((AQUI / "segmentos.json").read_text("utf-8"))


def segmento(clave, nombre, desc):
    for k in (clave, nombre, nombre.split(":")[-1]):
        if k in SEG["items"]:
            return SEG["items"][k]
    t = f"{nombre} {desc}".lower()
    for seg, rx in SEG["reglas"]:
        if re.search(rx, t):
            return seg
    return "otros"


# ---------- configuración (solo claves puntuales)
user, err_user = cargar(CL / "settings.json")
user = user or {}
local, err_local = cargar(CL / "settings.local.json")
local = local or {}
cj, err_cj = cargar(H / ".claude.json")
cj = cj or {}
perm = user.get("permissions") or {}
skill_off = {k for k, v in (user.get("skillOverrides") or {}).items() if v == "off"}
plugins_on = user.get("enabledPlugins") or {}
skill_uso = cj.get("skillUsage") or {}
plugin_uso = cj.get("pluginUsage") or {}

# ---------- sesiones: ventana de uso (solo nombres de herramientas)
avisar("Leyendo tus últimas sesiones (solo qué herramientas y skills se usaron)")
archivos = sorted(glob.glob(str(CL / "projects" / "*" / "*.jsonl")), key=os.path.getmtime, reverse=True)[:VENTANA_SESIONES]
mt = [os.path.getmtime(f) for f in archivos] or [time.time()]
v_desde, v_hasta = min(mt), max(mt)
uso_skill, uso_mcp, uso_agente, uso_cmd = Counter(), Counter(), Counter(), Counter()
horas_por_sesion = []
for f in archivos:
    horas = set()
    for line in open(f, encoding="utf-8", errors="replace"):
        try:
            o = json.loads(line)
        except Exception:
            continue
        ts = o.get("timestamp")
        if ts:
            horas.add(ts[:13])
        if o.get("type") == "assistant":
            for c in (o.get("message") or {}).get("content") or []:
                if isinstance(c, dict) and c.get("type") == "tool_use":
                    n, i = c.get("name", ""), c.get("input") or {}
                    if n == "Skill":
                        uso_skill[str(i.get("skill"))] += 1
                    elif n.startswith("mcp__"):
                        uso_mcp[n.split("__")[1]] += 1
                    elif n in ("Agent", "Task"):
                        uso_agente[str(i.get("subagent_type") or "general-purpose")] += 1
        elif o.get("type") == "user":
            cont = (o.get("message") or {}).get("content")
            txt = cont if isinstance(cont, str) else " ".join(x.get("text", "") for x in cont or [] if isinstance(x, dict) and x.get("type") == "text")
            for m in re.findall(r"<command-name>/?([^<]+)</command-name>", txt or ""):
                uso_cmd[m.strip()] += 1
    horas_por_sesion.append(len(horas))


def uso_de(nombres):
    total, ultimo, vent = 0, 0, 0
    for n in nombres:
        u = skill_uso.get(n) or {}
        total += u.get("usageCount", 0)
        ultimo = max(ultimo, u.get("lastUsedAt", 0))
        vent += uso_skill.get(n, 0) + uso_cmd.get(n, 0)
    return total, ultimo, vent


comps = []
vistos_id = set()


def agregar(**c):
    base = re.sub(r"[^A-Za-z0-9_-]", "_", f"{c['tipo']}-{c['nombre']}")[:110]
    i, n = base, 2
    while i in vistos_id:
        i, n = f"{base}-{n}", n + 1
    vistos_id.add(i)
    c["id"] = i
    c["segmento"] = segmento(c.pop("clave", c["nombre"]), c["nombre"], c.get("desc", ""))
    c["desc"] = (c.get("desc") or "")[:220]
    comps.append(c)


# ---------- plugins instalados
avisar("Revisando tus skills y plugins")
plugins_inst = ((cargar(CL / "plugins" / "installed_plugins.json")[0] or {}).get("plugins") or {})
rutas_plugin, nombres_plugin_skill = {}, set()
for clave, inst in plugins_inst.items():
    inst = inst[0] if isinstance(inst, list) and inst else inst
    if isinstance(inst, dict) and inst.get("scope", "user") == "user":
        rutas_plugin[clave] = Path(inst.get("installPath", ""))
        if plugins_on.get(clave):
            for p in rutas_plugin[clave].glob("skills/*/SKILL.md"):
                nombres_plugin_skill.add(p.parent.name)

ahora = time.time() * 1000
SK_INFO, AG_INFO, MD_INFO = [], [], []
RX_CUANDO = r"use (when|this|for)|usá|usala|úsala|cuando|when the user|when you|trigger"
RX_NUM = re.compile(r"^\s*(\d+)[.)]\s", re.M)
RX_PASO = re.compile(r"^#+\s*(paso|step)\s*\d+", re.I | re.M)
RX_LISTO = re.compile(r"list[oa] cuando|terminad[oa] cuando|criterio|objetivo|done when|success|goal|definition of done|verif", re.I)


def es_receta(texto):
    """Una secuencia larga de pasos (una lista que llega al 10, u 8 encabezados "Paso N") sin decir el objetivo
    ni cuándo está terminado. Varias listas cortas de criterios no cuentan."""
    largo = max((int(n) for n in RX_NUM.findall(texto)), default=0) >= 10 or len(RX_PASO.findall(texto)) >= 8
    return largo and not RX_LISTO.search(texto)


def skill(p, origen, propia=True):
    d, err, lineas = fm(p)
    nombre = str((d or {}).get("name") or p.parent.name)
    desc = str((d or {}).get("description") or "")
    total, ultimo, vent = uso_de({nombre, p.parent.name})
    flags = []
    if err:
        flags.append(("mal", "Encabezado roto: Claude no lee su nombre ni su descripción y la elige mal"))
    if not err and not re.search(RX_CUANDO, desc, re.I):
        flags.append(("ojo", "La descripción no dice cuándo usarla (la guía oficial lo pide)"))
    if lineas > 500:
        flags.append(("ojo", f"SKILL.md de {lineas} líneas: la guía oficial sugiere menos de 500"))
    receta = propia and es_receta(Path(p).read_text("utf-8", errors="replace"))
    if receta:
        flags.append(("ojo", "¿Receta? Una lista larga de pasos o reglas fijas y no dice el objetivo ni cuándo está listo"))
    if len(desc) > 1024:
        flags.append(("ojo", f"Descripción de {len(desc)} caracteres: muy larga para la lista de skills"))
    if propia and (p.parent.name in nombres_plugin_skill or nombre in nombres_plugin_skill):
        flags.append(("ojo", "Duplicada: un plugin prendido trae una skill con el mismo nombre"))
    dias = (ahora - ultimo) / 86400000 if ultimo else None
    off = nombre in skill_off
    if err:
        rec, por = "arreglar", "Arreglar el encabezado (comillas en la descripción)"
    elif any("Duplicada" in f[1] for f in flags) and not vent:
        rec, por = "apagar", "La versión del plugin la reemplaza"
    elif off:
        rec, por = "mantener", "Ya está apagada"
    elif total == 0 and not vent:
        rec, por = "apagar", "Nunca se usó"
    elif not vent and dias and dias > DIAS_VIEJO and total <= 5:
        rec, por = "revisar", f"{int(dias)} días sin uso y {total} usos en total"
    else:
        rec, por = "mantener", "Se usa" if vent else "Uso ocasional"
    if not propia and rec == "apagar":  # apagarla es global por nombre: mejor revisarla en su proyecto
        rec, por = "revisar", por + " (skill de proyecto: revisala ahí)"
    SK_INFO.append({"nombre": nombre, "desc": desc, "lineas": lineas, "dmi": bool((d or {}).get("disable-model-invocation")), "err": err, "on": not off, "receta": receta})
    agregar(tipo="skill", nombre=nombre, origen=origen, desc=desc, estado="apagada" if off else "prendida",
            usos_total=total, ultimo_uso=fecha(ultimo), usos_ventana=vent, tokens=0 if off else tok(nombre, desc),
            lineas=lineas, flags=flags, rec=rec, por=por)


for p in sorted((CL / "skills").glob("*/SKILL.md")):
    skill(p, "tuya (~/.claude/skills)")

# ---------- plugins
for clave, ruta in sorted(rutas_plugin.items()):
    nombre = clave.split("@")[0]
    prendido = bool(plugins_on.get(clave))
    u = plugin_uso.get(clave) or {}
    total = u.get("usageCount", 0)
    vent = sum(v for k, v in uso_skill.items() if k.startswith(nombre + ":"))
    sk = list(ruta.glob("skills/*/SKILL.md")); ag = list(ruta.glob("agents/*.md")); cm = list(ruta.glob("commands/*.md"))
    t = 0
    for f in sk + ag + cm:
        try:
            d, _, _ = fm(f)
        except Exception:
            d = None
        t += tok((d or {}).get("name", f.stem), (d or {}).get("description", ""))
    hooks = (ruta / "hooks" / "hooks.json").exists()
    flags = [("info", "Trae hooks (scripts que corren solos en cada evento)")] if prendido and hooks else []
    if prendido:
        rec, por = ("mantener", "Se usa") if vent else (("mantener", "Trabaja con hooks; casi no ocupa contexto") if hooks and total else ("apagar", "Prendido y sin uso en la ventana"))
    else:
        rec, por = "mantener", "Ya está apagado"
    agregar(tipo="plugin", nombre=nombre, clave="plugin:" + nombre, origen=clave.split("@")[1] if "@" in clave else "",
            desc=f"{len(sk)} skills · {len(ag)} agentes · {len(cm)} comandos" + (" · hooks" if hooks else ""),
            estado="prendido" if prendido else "apagado", usos_total=total, ultimo_uso=fecha(u.get("lastUsedAt")) if total else None,
            usos_ventana=vent, tokens=t if prendido else 0, flags=flags, rec=rec, por=por)

# ---------- agentes
avisar("Revisando tus agentes y conectores")
for p in sorted((CL / "agents").glob("*.md")):
    d, err, _ = fm(p)
    if not (d or {}).get("name") and not err:
        continue
    nombre = str((d or {}).get("name") or p.stem)
    vent = uso_agente.get(nombre, 0)
    AG_INFO.append({"nombre": nombre, "model": (d or {}).get("model"), "tools": (d or {}).get("tools")})
    agregar(tipo="agente", nombre=nombre, clave="agente:" + nombre, origen="tuyo (~/.claude/agents)",
            desc=str((d or {}).get("description", "")), estado="prendido", usos_total=None, ultimo_uso=None,
            usos_ventana=vent, tokens=tok(nombre, (d or {}).get("description")), modelo=(d or {}).get("model"),
            flags=[("mal", "Encabezado roto: el agente no carga")] if err else [], rec="arreglar" if err else ("mantener" if vent else "revisar"),
            por="Se usa" if vent else "Sin uso en la ventana; los agentes cargan solo su descripción")

# ---------- conectores y servidores MCP vistos en la ventana o configurados
mcp_cfg = set((cj.get("mcpServers") or {}).keys())
RX_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
for sid in sorted(set(uso_mcp) | mcp_cfg):
    # solo conectores de claude.ai y servidores MCP que configuraste vos (no los internos de la app)
    if not (sid in mcp_cfg or RX_UUID.match(sid) or sid.startswith("claude_ai_")):
        continue
    nombre = SEG.get("conectores", {}).get(sid) or (sid.replace("claude_ai_", "").replace("_", " ") if sid.startswith("claude_ai_") else sid)
    n = uso_mcp.get(sid, 0)
    agregar(tipo="conector", nombre=nombre, clave="conector:" + nombre, origen="MCP de usuario" if sid in mcp_cfg else "claude.ai / app",
            desc="Se carga bajo demanda: casi no ocupa contexto", estado="conectado", usos_total=None, ultimo_uso=None,
            usos_ventana=n, tokens=0, flags=[], rec="mantener" if n else "revisar",
            por="Se usa" if n else "Sin llamadas en la ventana")

# ---------- proyectos: los que Claude Code conoce + CLAUDE.md sueltos en tu carpeta de usuario
avisar("Buscando los CLAUDE.md de tus proyectos")
proyectos = {}
for r in (cj.get("projects") or {}):
    p = Path(r)
    try:
        if p.is_dir() and "scratch-workspaces" not in p.parts and "worktrees" not in p.parts:
            proyectos.setdefault(os.path.normcase(str(p.resolve())), p)
    except Exception:
        pass
NO = {"node_modules", "AppData", "Library", ".git", ".venv", "venv", ".venvs", "__pycache__", ".cache", "site-packages", ".npm", ".claude"}
t0 = time.time()
for raiz, dirs, files in os.walk(H):
    dirs[:] = [d for d in dirs if d not in NO and not d.startswith(".")] if Path(raiz).relative_to(H).parts.__len__() < 4 else []
    if "CLAUDE.md" in files or ".claude" in os.listdir(raiz) if os.access(raiz, os.R_OK) else False:
        p = Path(raiz)
        if p != H:
            proyectos.setdefault(os.path.normcase(str(p.resolve())), p)
    if time.time() - t0 > 25:
        break

mds = [CL / "CLAUDE.md"]
proy_info = []
for p in sorted(proyectos.values(), key=lambda x: str(x).lower()):
    if p == H:
        continue
    cand = [p / "CLAUDE.md", p / ".claude" / "CLAUDE.md", p / "CLAUDE.local.md"]
    mds += [c for c in cand if c.exists()]
    sk = list((p / ".claude" / "skills").glob("*/SKILL.md"))
    ag = list((p / ".claude" / "agents").glob("*.md"))
    rg = list((p / ".claude" / "rules").glob("**/*.md"))
    st_p = (p / ".claude" / "settings.json").exists() or (p / ".claude" / "settings.local.json").exists()
    ev_p = set()
    for f in ("settings.json", "settings.local.json"):
        d, _ = cargar(p / ".claude" / f) if (p / ".claude" / f).exists() else ({}, None)
        ev_p |= set(((d or {}).get("hooks") or {}).keys())
    es_cod = any((p / x).exists() for x in ("package.json", "pyproject.toml", "requirements.txt", "go.mod", "Cargo.toml", "pom.xml", "tests", "src"))
    mcp_p = (p / ".mcp.json").exists()
    for s in sk:
        skill(s, "proyecto " + p.name, propia=False)
    if any(c.exists() for c in cand) or sk or ag or rg or st_p or mcp_p:
        proy_info.append({"nombre": p.name or str(p), "claude_md": sum(c.exists() for c in cand),
                          "skills": len(sk), "agentes": len(ag), "reglas": len(rg), "settings": st_p, "mcp": mcp_p,
                          "codigo": es_cod, "stop_hook": "Stop" in ev_p, "review_md": (p / "REVIEW.md").exists(),
                          "git": (p / ".git").exists()})

for p in mds:
    if not p.exists():
        continue
    txt = p.read_text("utf-8", errors="replace")
    lin = txt.count("\n") + 1
    mayus = bool(re.search(r"\b(NUNCA|SIEMPRE|IMPORTANTE|MUST|NEVER|ALWAYS)\b", txt))
    flags = []
    if lin > 200:
        flags.append(("ojo", f"{lin} líneas: la guía oficial sugiere menos de 200"))
    if mayus:
        flags.append(("info", "Usa MAYÚSCULAS de énfasis: con los modelos actuales no hace falta"))
    base = p.parent.parent if p.parent.name == ".claude" and p.parent != CL else p.parent
    nombre = "global" if p.parent == CL else base.name + (" (local)" if p.name == "CLAUDE.local.md" else "")
    MD_INFO.append({"nombre": nombre, "lineas": lin, "mayus": mayus,
                    "test": bool(re.search(r"\b(test|pytest|pruebas?|npm (run )?test|jest|vitest)\b", txt, re.I)),
                    "codigo": nombre != "global" and any((base / x).exists() for x in ("package.json", "pyproject.toml", "requirements.txt", "go.mod", "Cargo.toml", "pom.xml", "tests", "src"))})
    agregar(tipo="memoria", nombre=f"CLAUDE.md · {nombre}", clave="meta", origen=casa(p),
            desc="Se carga en todas las sesiones" if nombre == "global" else "Se carga en las sesiones de ese proyecto",
            estado="activo", usos_total=None, ultimo_uso=None, usos_ventana=None, tokens=tok(txt), lineas=lin,
            flags=flags, rec="mantener", por="Ajustado" if not flags else "Revisar lo marcado")

# ---------- chequeos de salud
avisar("Calculando los chequeos y el puntaje")
BP = "https://code.claude.com/docs/en/best-practices"
SK = "https://code.claude.com/docs/en/skills"
MEM = "https://code.claude.com/docs/en/memory"
SKBP = "https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices"
chequeos = []


def chk(area, titulo, estado, detalle, ref, peso=1):
    chequeos.append({"area": area, "titulo": titulo, "estado": estado, "detalle": detalle, "ref": ref, "peso": peso})


errs = [f"{n}: {e}" for n, e in (("settings.json", err_user), (".claude.json", err_cj)) if e]
chk("Instalación", "Configuración legible", "bien" if not errs else "mal",
    "settings.json y .claude.json se leen bien" if not errs else "; ".join(errs), BP, 3)
dm = perm.get("defaultMode")
PM = "https://code.claude.com/docs/en/permission-modes"
AMC = "https://code.claude.com/docs/en/auto-mode-config"
chk("Permisos", "Modo auto por defecto", "bien" if dm in (None, "auto") else "ojo",
    "Un clasificador aprueba lo rutinario en vez de preguntarte cada vez" + ("" if dm else " (es el modo de inicio por defecto)")
    if dm in (None, "auto") else f"Hoy: {dm}. El modo auto es el de inicio por defecto y frena lo riesgoso sin preguntarte cada paso.", PM, 2)
reglas_deny = [str(r) for src in (user, local) for r in ((src.get("permissions") or {}).get("deny") or [])]
reglas_ask = [str(r) for src in (user, local) for r in ((src.get("permissions") or {}).get("ask") or [])]
reglas_allow = [str(r) for src in (user, local) for r in ((src.get("permissions") or {}).get("allow") or [])]
RX_SECRETO = r"\.env|secret|credential|\.pem|\.key|\.p12|\.pfx|id_rsa|id_ed25519|\.ssh|\.aws|token"
deny_sec = [r for r in reglas_deny if re.search(RX_SECRETO, r, re.I)]
chk("Permisos", "Reglas deny para secretos", "bien" if deny_sec else "mal",
    f"{len(deny_sec)} reglas deny protegen secretos (.env, llaves, credenciales)" if deny_sec else
    "Ninguna regla deny protege .env, llaves o credenciales. CLAUDE.md es contexto, no garantía: una regla deny vale en todos los modos, incluido el auto.",
    BP + "#limit-access-with-permission-rules-and-the-sandbox", 3)
RX_IRREV = r"--hard|push\s+(\S+\s+)*(--force|-f)\b|push \*|git clean|rm -rf|Remove-Item|gh pr merge|del /f|format "
irrev = [r for r in reglas_deny + reglas_ask if re.search(RX_IRREV, r, re.I)]
falta_git = [n for n, rx in (("reset --hard", r"--hard"), ("push --force", r"push.*(--force|-f\b|\*)"), ("git clean", r"git clean"))
             if not any(re.search(rx, r) for r in reglas_deny + reglas_ask)]
chk("Permisos", "Comandos irreversibles frenados", "bien" if len(irrev) >= 2 and not falta_git else ("ojo" if irrev else "mal"),
    (f"{len(irrev)} reglas deny o ask frenan comandos que no se deshacen." if irrev else "Ninguna regla deny o ask frena reset --hard, push --force, git clean o borrados recursivos.")
    + (f" Sin regla: {', '.join(falta_git)}." if irrev and falta_git else "") + " El modo auto ya bloquea varios por defecto, pero es un modelo que puede equivocarse.", BP + "#enforce-the-rules-that-cant-have-exceptions", 2)
am = user.get("autoMode") or {}
sin_def = [k for k, v in am.items() if isinstance(v, list) and v and "$defaults" not in v]
chk("Permisos", "Configuración del modo auto sin perder lo de fábrica", "mal" if sin_def else "bien",
    (f"Estas listas de autoMode no incluyen \"$defaults\" y reemplazan las reglas de fábrica (por ejemplo, el bloqueo de force push): {', '.join(sin_def)}" if sin_def else
     ("autoMode configurado y conserva \"$defaults\"" if am else "Sin autoMode propio: usás las reglas de fábrica. Si el clasificador frena cosas rutinarias, /auto-mode-setup arma la parte de entorno.")),
    AMC, 2 if am else 1)
RX_INTERP = r"^(Bash|PowerShell)\((python3?|py|node|npx|bunx|bash|sh|zsh|pwsh|powershell|cmd|curl|wget|npm run|make|uv run|deno)\b[^)]*\*"
amplias = [r for r in reglas_allow if r in ("Bash", "Bash(*)", "PowerShell", "PowerShell(*)") or re.search(RX_INTERP, r)]
chk("Permisos", "Permisos allow acotados", "bien" if not amplias and len(reglas_allow) <= 40 else "ojo",
    (f"{len(reglas_allow)} reglas allow a nivel usuario" + (f"; {len(amplias)} dejan correr intérpretes o descargas sin que el clasificador los vea: {', '.join(amplias[:6])}" if amplias else "")
     + ". Las reglas allow viejas de \"no volver a preguntar\" se resuelven antes del clasificador; conviene limpiarlas o activar autoMode.classifyAllShell.") if amplias or len(reglas_allow) > 40
    else f"{len(reglas_allow)} reglas allow, ninguna abre intérpretes ni descargas", AMC, 1)
cod_git = [x for x in proy_info if x["codigo"] and x["git"]]
con_stop = [x["nombre"] for x in cod_git if x["stop_hook"]]
if cod_git:
    chk("Verificación", "Proyectos de código con chequeo obligatorio", "bien" if len(con_stop) >= max(1, len(cod_git) // 2) else ("ojo" if con_stop else "info"),
        f"{len(con_stop)} de {len(cod_git)} repos de código tienen un hook Stop que corre las pruebas antes de que Claude dé por terminado. Sin eso, la verificación depende de que Claude se acuerde.",
        BP + "#enforce-the-check-with-a-stop-hook", 1)
if sys.platform == "win32":
    chk("Permisos", "Sandbox", "info", "Windows nativo no tiene sandbox de Claude Code (existe en macOS, Linux y WSL2): tus reglas deny y hooks son la única barrera dura.",
        "https://code.claude.com/docs/en/sandboxing", 0)
else:
    sb = bool((user.get("sandbox") or {}).get("enabled"))
    chk("Permisos", "Sandbox", "bien" if sb else "ojo", "Sandbox prendido: limita lo que tocan los comandos" if sb else "Sandbox apagado: /sandbox limita archivos y red de los comandos a nivel sistema operativo.",
        "https://code.claude.com/docs/en/sandboxing", 1)
exe = shutil.which("claude")
nativo = (H / ".local" / "bin" / ("claude.exe" if os.name == "nt" else "claude")).exists()
chk("Instalación", "Claude Code de la terminal", "bien" if nativo else "ojo",
    "Instalación nativa, se actualiza sola" if nativo else
    (f"La terminal usa {casa(exe)}; la instalación nativa se actualiza sola (claude install)." if exe else "No hay claude en la terminal (si usás solo la app de escritorio, ignoralo)"),
    "https://code.claude.com/docs/en/setup", 2)
skills = [c for c in comps if c["tipo"] == "skill"]
rotas = [c["nombre"] for c in skills if any(f[0] == "mal" for f in c["flags"])]
chk("Skills", "Encabezados de skills válidos", "bien" if not rotas else "mal",
    "Todas se leen bien" if not rotas else f"{len(rotas)} con encabezado roto: {', '.join(rotas)}", SK, 3)
lista = sum(c["tokens"] for c in comps if c["tipo"] in ("skill", "plugin") and c["estado"] in ("prendida", "prendido"))
chk("Contexto", "Tamaño de la lista de skills", "bien" if lista < 4000 else ("ojo" if lista < 8000 else "mal"),
    f"~{lista:,} tokens est. de descripciones".replace(",", ".") + ". Cuando pasa el presupuesto (~1% del contexto), se recortan y Claude elige peor.", SK, 2)
dups = [c["nombre"] for c in skills if any("Duplicada" in f[1] for f in c["flags"]) and c["estado"] == "prendida"]
chk("Skills", "Sin skills duplicadas", "bien" if not dups else "ojo",
    "Ninguna" if not dups else f"{len(dups)} se pisan con un plugin: {', '.join(dups)}", SK, 1)
sin_uso = [c["nombre"] for c in comps if c["rec"] == "apagar" and c["estado"] in ("prendida", "prendido")]
chk("Contexto", "Nada prendido sin uso", "bien" if not sin_uso else "ojo",
    "Todo lo prendido se usa" if not sin_uso else f"{len(sin_uso)} componentes sin uso: {', '.join(sin_uso[:8])}{'…' if len(sin_uso) > 8 else ''}", BP, 2)
sin_cuando = [c["nombre"] for c in skills if any("cuándo usarla" in f[1] for f in c["flags"]) and c["estado"] == "prendida"]
chk("Skills", "Descripciones que dicen cuándo usarla", "bien" if not sin_cuando else "ojo",
    "Todas lo dicen" if not sin_cuando else f"{len(sin_cuando)} no lo dicen: {', '.join(sin_cuando[:12])}{'…' if len(sin_cuando) > 12 else ''}", SKBP, 1)
largos = [c["nombre"] for c in comps if c["tipo"] == "memoria" and any(f[0] == "ojo" for f in c["flags"])]
chk("Memoria", "CLAUDE.md cortos (menos de 200 líneas)", "bien" if not largos else "ojo",
    "Todos cortos" if not largos else ", ".join(largos), MEM, 1)
gp = uso_agente.get("general-purpose", 0); tot_ag = sum(uso_agente.values()) or 1
chk("Costo", "Subagentes con el modelo justo", "bien" if gp / tot_ag < 0.5 else "ojo",
    f"{gp} de {sum(uso_agente.values())} subagentes fueron general-purpose (heredan tu modelo). Para tareas simples conviene uno más barato.", BP, 1)
largas = sum(1 for h in horas_por_sesion if h >= 8)
chk("Hábitos", "Sesiones cortas y /clear entre temas", "bien" if largas <= len(archivos) * 0.2 else "ojo",
    f"{largas} de {len(archivos)} sesiones estuvieron activas 8 horas o más. Empezar de cero al cambiar de tema mantiene el contexto limpio.", BP, 1)
hooks_on = [c["nombre"] for c in comps if c["tipo"] == "plugin" and c["estado"] == "prendido" and "hooks" in c["desc"]]
hooks_user = [ev for src in (user, local) for ev in (src.get("hooks") or {})]
chk("Rendimiento", "Hooks livianos", "bien" if not hooks_on and not hooks_user else "info",
    "Sin hooks" if not hooks_on and not hooks_user else f"Hooks activos: {', '.join(hooks_on + hooks_user)}. Si notás lentitud, son los primeros sospechosos.",
    "https://code.claude.com/docs/en/hooks", 0)

pts = {"bien": 1, "info": 1, "ojo": 0.5, "mal": 0}
puntaje = round(100 * sum(pts[c["estado"]] * c["peso"] for c in chequeos) / max(1, sum(c["peso"] for c in chequeos)))

# ---------- buenas prácticas: estado de cada una contra tu configuración
avisar("Comparando tu configuración con las buenas prácticas")
sys.path.insert(0, str(AQUI))
import rutina  # la lista base más lo que sumó o retiró la rutina de esta persona
PB = rutina.completas(sys.argv[sys.argv.index("--datos") + 1] if "--datos" in sys.argv else None)


def evaluar(clave):
    on = [x for x in SK_INFO if x["on"]]
    if clave == "md_200":
        m = [x["nombre"] for x in MD_INFO if x["lineas"] > 200]
        return ("cumple" if not m else "no"), (f"Tus {len(MD_INFO)} CLAUDE.md están por debajo de 200 líneas" if not m else f"Pasan de 200 líneas: {', '.join(m)}")
    if clave == "md_mayus":
        m = [x["nombre"] for x in MD_INFO if x["mayus"]]
        return ("cumple" if not m else "parcial"), ("Ninguno usa MAYÚSCULAS de énfasis" if not m else f"{len(m)} de {len(MD_INFO)} usan énfasis en mayúsculas: {', '.join(m[:6])}{'…' if len(m) > 6 else ''}")
    if clave == "md_test":
        cod = [x for x in MD_INFO if x["codigo"]]
        if not cod:
            return "manual", "No encontré proyectos de código con CLAUDE.md"
        sin = [x["nombre"] for x in cod if not x["test"]]
        return ("cumple" if not sin else "parcial"), (f"Los {len(cod)} proyectos de código dicen cómo correr las pruebas" if not sin else f"{len(sin)} de {len(cod)} proyectos de código no dicen cómo correr las pruebas: {', '.join(sin[:6])}")
    if clave == "sk_cuando":
        m = [x["nombre"] for x in on if not x["err"] and not re.search(RX_CUANDO, x["desc"], re.I)]
        return ("cumple" if not m else "parcial"), (f"Tus {len(on)} skills prendidas lo dicen" if not m else f"{len(m)} de {len(on)} no dicen cuándo usarla: {', '.join(m[:12])}{'…' if len(m) > 12 else ''}")
    if clave == "sk_1024":
        m = [f"{x['nombre']} ({len(x['desc'])})" for x in on if len(x["desc"]) > 1024]
        return ("cumple" if not m else "no"), ("Todas entran en 1.024 caracteres" if not m else f"Se pasan: {', '.join(m)}")
    if clave == "sk_tercera":
        m = [x["nombre"] for x in on if re.match(r"\s*(I |I'm|You |Te |Podés|Puedo|Te ayudo|Usá esta)", x["desc"])]
        return ("cumple" if not m else "parcial"), ("Ninguna habla en primera o segunda persona" if not m else f"En primera o segunda persona: {', '.join(m)}")
    if clave == "sk_500":
        m = [f"{x['nombre']} ({x['lineas']})" for x in on if x["lineas"] > 500]
        return ("cumple" if not m else "parcial"), ("Todos los SKILL.md tienen menos de 500 líneas" if not m else f"Más de 500 líneas: {', '.join(m)}")
    if clave == "sk_efectos":
        rx = r"deploy|publica|publish|enviar|send|commit|push|post(ea|s? to)|subir"
        m = [x["nombre"] for x in on if re.search(rx, x["nombre"] + " " + x["desc"][:300], re.I) and not x["dmi"]]
        return ("cumple" if not m else "parcial"), ("Ninguna skill con efectos se dispara sola" if not m else f"Revisá si estas publican o mandan algo y si conviene ponerles disable-model-invocation: {', '.join(m)}")
    if clave == "sin_uso":
        return ("cumple" if not sin_uso else "no"), ("Todo lo prendido se usa" if not sin_uso else f"{len(sin_uso)} prendidos sin uso en la ventana")
    if clave == "sub_modelo":
        con = [x["nombre"] for x in AG_INFO if x["model"]]
        return ("parcial" if gp / tot_ag >= 0.5 else "cumple"), f"Tus {len(AG_INFO)} agentes propios: {len(con)} fijan modelo. {round(gp / tot_ag * 100)}% de los subagentes fueron general-purpose, que usa tu mismo modelo."
    if clave == "sub_tools":
        con = [x["nombre"] for x in AG_INFO if x["tools"]]
        return ("cumple" if len(con) == len(AG_INFO) else "parcial"), f"{len(con)} de {len(AG_INFO)} agentes propios limitan sus herramientas"
    if clave == "ctx_clear":
        return ("cumple" if largas <= len(archivos) * 0.2 else "no"), f"{largas} de {len(archivos)} sesiones estuvieron activas 8 horas o más"
    if clave == "perm_deny":
        n = len(perm.get("deny", [])); a = len(perm.get("ask", []))
        return ("cumple" if n else "no"), f"Tenés {n} reglas deny y {a} reglas ask a nivel usuario"
    if clave == "perm_auto":
        n = len(perm.get("deny", []))
        return ("cumple" if dm in (None, "auto") and n else "parcial"), f"Modo por defecto: {dm or 'auto (de fábrica)'}; {n} reglas deny como red de seguridad"
    if clave == "hooks":
        return ("cumple" if len(hooks_on) <= 1 else "parcial"), (f"Plugins con hooks prendidos: {', '.join(hooks_on)}" if hooks_on else "Sin hooks de plugins")
    if clave == "mcp_off":
        m = [c["nombre"] for c in comps if c["tipo"] == "conector" and c["rec"] != "mantener"]
        return ("cumple" if not m else "parcial"), ("Todos los conectores se usan" if not m else f"Sin uso en la ventana: {', '.join(m)}")
    if clave == "deny_secretos":
        return ("cumple" if deny_sec else "no"), (f"{len(deny_sec)} reglas deny protegen secretos: {', '.join(deny_sec[:5])}" if deny_sec else "Ninguna regla deny protege .env, llaves o credenciales")
    if clave == "deny_irrev":
        return ("cumple" if len(irrev) >= 2 and not falta_git else ("parcial" if irrev else "no")), (f"Frenados: {', '.join(irrev[:5])}" + (f". Sin regla: {', '.join(falta_git)}" if falta_git else "") if irrev else "Ninguna regla deny o ask frena comandos irreversibles")
    if clave == "automode_defaults":
        return ("no" if sin_def else "cumple"), (f"Listas sin \"$defaults\": {', '.join(sin_def)}" if sin_def else ("autoMode conserva \"$defaults\"" if am else "Usás las reglas de fábrica del modo auto"))
    if clave == "allow_amplias":
        return ("cumple" if not amplias else "parcial"), (f"{len(reglas_allow)} reglas allow; amplias: {', '.join(amplias[:6])}" if amplias else f"{len(reglas_allow)} reglas allow, ninguna amplia")
    if clave == "stop_hook":
        if not cod_git:
            return "manual", "No encontré repos de código"
        return ("cumple" if len(con_stop) >= max(1, len(cod_git) // 2) else ("parcial" if con_stop else "no")), f"{len(con_stop)} de {len(cod_git)} repos de código con hook Stop" + (f": {', '.join(con_stop[:6])}" if con_stop else "")
    if clave == "review_md":
        rv = [x["nombre"] for x in cod_git if x["review_md"]]
        if not cod_git:
            return "manual", "No encontré repos de código"
        return ("cumple" if rv else "parcial"), (f"Con REVIEW.md: {', '.join(rv[:6])}" if rv else f"Ninguno de tus {len(cod_git)} repos de código tiene REVIEW.md")
    if clave == "sk_receta":
        m = [x["nombre"] for x in on if x["receta"]]
        return ("cumple" if not m else "parcial"), ("Ninguna skill propia es una receta de pasos fijos" if not m else f"Revisá si son recetas (listas largas de pasos o reglas, sin objetivo ni criterio de listo): {', '.join(m[:8])}")
    if clave == "rutinas":
        rt = sorted(p.parent.name for p in (CL / "scheduled-tasks").glob("*/SKILL.md"))
        return ("cumple" if rt else "parcial"), (f"{len(rt)} tareas programadas locales" if rt else "No tenés tareas programadas locales (las de la nube no se ven desde acá)")
    if clave == "plan_defecto":
        return ("parcial" if dm == "plan" else "cumple"), ("Arrancás siempre en plan mode" if dm == "plan" else f"Modo de inicio: {dm or 'auto (de fábrica)'}")
    if clave == "sandbox":
        if sys.platform == "win32":
            return "manual", "Windows nativo no tiene sandbox; existe en WSL2"
        sb = bool((user.get("sandbox") or {}).get("enabled"))
        return ("cumple" if sb else "no"), ("Sandbox prendido" if sb else "Sandbox apagado")
    return "manual", "No se puede medir solo: depende de cómo trabajás"


buenas = {x["id"]: list(evaluar(x["chequeo"])) for x in PB["practicas"]}

# ---------- resumen de configuración para el asistente (sin secretos)
hooks_det = []
for src, n in ((user, "usuario"), (local, "usuario local")):
    for ev, grupos in (src.get("hooks") or {}).items():
        for g in grupos or []:
            hooks_det.append({"evento": ev, "matcher": (g or {}).get("matcher", ""), "de": n, "cantidad": len((g or {}).get("hooks", []))})
config = {
    "modo_por_defecto": dm or "default", "modelo": user.get("model"), "esfuerzo": user.get("effortLevel"),
    "permisos": {"allow": len(perm.get("allow", [])), "ask": len(perm.get("ask", [])), "deny": perm.get("deny", [])[:40],
                 "local_allow": len(((local.get("permissions") or {}).get("allow")) or [])},
    "env_nombres": sorted((user.get("env") or {}).keys()),
    "plugins_prendidos": sorted(k for k, v in plugins_on.items() if v),
    "skills_apagadas": sorted(skill_off),
    "hooks": hooks_det,
    "mcp_usuario": sorted(mcp_cfg),
    "claude_md": [{"nombre": m["nombre"], "lineas": m["lineas"]} for m in MD_INFO],
    "proyectos": proy_info[:120],
    "memorias_automaticas": len(list((CL / "projects").glob("*/memory/MEMORY.md"))),
    "rutinas": sorted(p.parent.name for p in (CL / "scheduled-tasks").glob("*/SKILL.md")),
    "output_styles": sorted(p.stem for p in (CL / "output-styles").glob("*.md")),
    "instalacion": {"metodo": cj.get("installMethod"), "nativa": nativo, "so": sys.platform, "inicios": cj.get("numStartups")},
}

resumen = {
    "kit": KIT, "generado": time.strftime("%Y-%m-%d %H:%M"),
    "ventana": {"sesiones": len(archivos), "desde": time.strftime("%Y-%m-%d", time.localtime(v_desde)),
                "hasta": time.strftime("%Y-%m-%d", time.localtime(v_hasta))},
    "puntaje": puntaje, "tokens_lista": lista, "chequeos": chequeos, "buenas": buenas, "buenas_revisado": PB["revisado"],
    "subagentes": dict(uso_agente.most_common(8)),
}
# claves cortas para que el traspaso a la base sea liviano (el tablero las expande)
CORTAS = {"id": "i", "tipo": "t", "nombre": "n", "origen": "o", "desc": "d", "estado": "e", "usos_total": "ut", "ultimo_uso": "uu",
          "usos_ventana": "uv", "tokens": "k", "lineas": "l", "flags": "f", "rec": "r", "por": "p", "segmento": "s", "modelo": "m"}
items = []
for c in comps:
    c = dict(c, desc=(c.get("desc") or "")[:140])
    items.append({CORTAS[k]: v for k, v in c.items() if k in CORTAS and v not in (None, "", [])})
docs = [{"path": "resumen", "data": resumen}, {"path": "config", "data": config}]
PAGINA = 40
for i in range(0, len(items), PAGINA):
    docs.append({"path": f"lists/inventario/p{i // PAGINA}", "data": {"items": items[i:i + PAGINA]}})

salida = {"kit": KIT, "generado": resumen["generado"], "paginas_inventario": (len(items) + PAGINA - 1) // PAGINA, "docs": docs}
SALIDA = Path(sys.argv[sys.argv.index("--salida") + 1]) if "--salida" in sys.argv else AQUI / "conexion.json"
SALIDA.parent.mkdir(parents=True, exist_ok=True)
SALIDA.write_text(json.dumps(salida, ensure_ascii=False, separators=(",", ":")), "utf-8")
tam = SALIDA.stat().st_size
print(f"Listo. Puntaje {puntaje}/100 · {len(comps)} componentes · {len(proy_info)} proyectos con configuración · ventana de {len(archivos)} sesiones.")
print(f"conexion.json: {len(docs)} documentos, {tam/1000:.0f} KB. No se leyó contenido de conversaciones ni secretos.")

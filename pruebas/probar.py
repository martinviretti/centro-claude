"""Pruebas de punta a punta sobre una carpeta de usuario ficticia (nunca toca tu Claude Code).

    python pruebas/probar.py
Sale con 0 si todo pasa.
"""
import json, os, struct, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
APP = RAIZ / "plugins" / "centro" / "app"
sys.path.insert(0, str(Path(__file__).parent))
import hogar_demo  # noqa: E402

fallas = []


def ok(cond, que):
    print(("  ok   " if cond else "  FALLA ") + que)
    if not cond:
        fallas.append(que)


def correr(args, env):
    r = subprocess.run([sys.executable, *args], capture_output=True, env=env, timeout=300)
    return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")


with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    hogar, datos = t / "hogar", t / "datos"
    hogar_demo.armar(hogar)
    env = {**os.environ, "HOME": str(hogar), "USERPROFILE": str(hogar), "PYTHONIOENCODING": "utf-8", "CLAUDE_PLUGIN_DATA": str(datos),
           "CENTRO_DIAS_PRACTICAS": "0", "CENTRO_ACCESO": "0"}  # sin acceso directo en tu escritorio real; la rutina llamaría al Claude Code real: se prueba aparte, simulada

    print("Medición")
    code, out, err = correr([str(APP / "servidor.py"), "--datos", str(datos), "--medir"], env)
    ok(code == 0, f"servidor.py --medir termina bien ({err.strip()[-200:]})")
    base = json.loads((datos / "base.json").read_text("utf-8"))
    r = base["data/users/local/resumen"]["data"]
    ch = {c["titulo"]: c for c in r["chequeos"]}
    ok(0 < r["puntaje"] <= 100, f"puntaje en rango ({r['puntaje']})")
    ok(ch["Reglas deny para secretos"]["estado"] == "bien", "detecta las reglas deny de secretos")
    ok("push --force" in ch["Comandos irreversibles frenados"]["detalle"], "avisa qué comando irreversible no tiene regla")
    ok(ch["Permisos allow acotados"]["estado"] == "ojo" and "Bash(python *)" in ch["Permisos allow acotados"]["detalle"], "marca Bash(python *) como regla amplia")
    ok("1 de 2" in ch["Proyectos de código con chequeo obligatorio"]["detalle"], "cuenta los repos con hook Stop")
    ok(ch["Encabezados de skills válidos"]["estado"] == "mal" and "planilla" in ch["Encabezados de skills válidos"]["detalle"], "detecta el encabezado roto")
    b = r["buenas"]
    ok(b["ver-review"][0] == "cumple", "encuentra el REVIEW.md")
    ok(b["sk-efectos"][0] == "parcial" and "publicar-post" in b["sk-efectos"][1], "marca la skill que publica sin disable-model-invocation")
    ok(b["md-mayusculas"][0] == "parcial", "marca las MAYÚSCULAS del CLAUDE.md")
    ok(b["sk-encargos"][0] == "parcial" and "armar-release" in b["sk-encargos"][1] and "revisar-deps" not in b["sk-encargos"][1] and "elegir-lib" not in b["sk-encargos"][1], "marca la skill receta, no la que dice su objetivo ni la que tiene listas cortas")
    ok(b["rut-recurrente"][0] == "cumple" and "1 tareas" in b["rut-recurrente"][1], "cuenta las tareas programadas")
    ok(b["plan-no-defecto"][0] == "cumple", "sin plan mode por defecto, cumple")
    ok(b["ver-ambicion"][0] == "manual", "pedir en grande queda como práctica manual")
    inv = [i for k, v in base.items() if k.startswith("data/users/local/lists/inventario/") for i in v["data"]["items"]]
    ok(any(i["n"] == "revisar-pr" and i["r"] == "mantener" for i in inv), "una skill usada queda en mantener")
    ok(any(i["n"] == "traducir" and i["r"] == "apagar" for i in inv), "una skill sin uso queda para apagar")
    ok(len(base["data/users/local/historial"]["data"]["items"]) == 1, "guarda un punto de historial")
    texto = json.dumps(base, ensure_ascii=False)
    ok("pnpm test 1>&2" not in texto, "no copia el texto de los hooks")

    print("Aviso periódico")
    code, out, _ = correr([str(APP / "aviso.py")], env)
    ok(code == 0 and out.strip() == "", "con una medición reciente no dice nada")
    code, out, _ = correr([str(APP / "aviso.py")], {**env, "CENTRO_DIAS": "0"})
    est = json.loads((datos / "aviso.json").read_text("utf-8"))
    ok(code == 0 and "pendiente" in est, "con la medición vencida lanza otra en segundo plano")
    for _ in range(120):
        nuevo = json.loads((datos / "base.json").read_text("utf-8"))["data/users/local/resumen"]["data"]["generado"]
        if nuevo != est["pendiente"]["generado"]:
            break
        time.sleep(1)
    else:
        # misma marca de minuto: forzamos la diferencia para probar la comparación
        est["pendiente"]["generado"] = "2000-01-01 00:00"
    est["pendiente"]["puntaje"] = 100
    (datos / "aviso.json").write_text(json.dumps(est), "utf-8")
    code, out, _ = correr([str(APP / "aviso.py")], env)
    ok(code == 0 and "bajó de 100" in out and json.loads(out)["systemMessage"], "en la sesión siguiente avisa que bajó el puntaje")
    code, out, _ = correr([str(APP / "aviso.py")], env)
    ok(out.strip() == "", "y no repite el aviso")

    print("Arreglos (aplicar y deshacer)")
    sys.path.insert(0, str(APP))
    import arreglos
    cl = hogar / ".claude"
    plan = {"resumen": "prueba", "pasos": [
        {"tipo": "papelera", "archivo": str(cl / "skills" / "traducir")},
        {"tipo": "ajuste", "op": "agregar", "clave": "permissions.ask", "valor": "Bash(git push --force *)"},
        {"tipo": "ajuste", "op": "quitar", "clave": "permissions.allow", "valor": "Bash(python *)"},
        {"tipo": "editar", "archivo": str(cl / "CLAUDE.md"), "antes": "- NUNCA uses emojis.", "despues": "- Sin emojis: el equipo los lee en la terminal."},
        {"tipo": "crear", "archivo": str(cl / "agents" / "revisor.md"), "contenido": "---\nname: revisor\ndescription: Revisa cambios. Usalo antes de un PR.\ntools: Read, Grep, Glob\n---\n\nRevisá.\n"},
    ]}
    st_antes = (cl / "settings.json").read_text("utf-8"); md_antes = (cl / "CLAUDE.md").read_text("utf-8")
    ident, hecho = arreglos.aplicar(plan, datos, base_home=hogar)
    st = json.loads((cl / "settings.json").read_text("utf-8"))
    ok(not (cl / "skills" / "traducir").exists() and (datos / "papelera" / ident / "0-traducir" / "SKILL.md").exists(), "manda la skill a la papelera (no la borra)")
    ok("Bash(git push --force *)" in st["permissions"]["ask"] and "Bash(python *)" not in st["permissions"]["allow"], "agrega y quita permisos en settings.json")
    ok(st["model"] == "opus", "no toca el resto de settings.json")
    ok("Sin emojis" in (cl / "CLAUDE.md").read_text("utf-8"), "edita el CLAUDE.md")
    ok((cl / "agents" / "revisor.md").exists(), "crea un agente nuevo")
    arreglos.deshacer(ident, datos)
    ok((cl / "skills" / "traducir" / "SKILL.md").exists(), "deshacer recupera la skill")
    ok((cl / "settings.json").read_text("utf-8") == st_antes and (cl / "CLAUDE.md").read_text("utf-8") == md_antes, "deshacer deja settings y CLAUDE.md como estaban")
    ok(not (cl / "agents" / "revisor.md").exists(), "deshacer borra lo que había creado")
    rechazos = [
        {"tipo": "editar", "archivo": str(cl / "settings.json"), "antes": "opus", "despues": "haiku"},
        {"tipo": "crear", "archivo": str(hogar / "proyectos" / "tienda-web" / ".env"), "contenido": "x"},
        {"tipo": "crear", "archivo": str(hogar / "proyectos" / "tienda-web" / "src" / "app.js"), "contenido": "x"},
        {"tipo": "crear", "archivo": str(t / "afuera" / "CLAUDE.md"), "contenido": "x"},
        {"tipo": "ajuste", "op": "poner", "clave": "env.API_KEY", "valor": "x"},
        {"tipo": "editar", "archivo": str(cl / "skills" / "revisar-pr" / "SKILL.md"), "antes": "description: Revisa", "despues": "description: Revisa: rompe: el encabezado"},
        {"tipo": "editar", "archivo": str(cl / "CLAUDE.md"), "antes": "no aparece", "despues": "x"},
    ]
    for r in rechazos:
        try:
            arreglos.aplicar({"pasos": [r]}, datos, base_home=hogar)
            ok(False, f"rechaza {r['tipo']} en {Path(r.get('archivo', r.get('clave', ''))).name}")
        except arreglos.ErrorArreglo:
            ok(True, f"rechaza {r['tipo']} en {Path(r.get('archivo', r.get('clave', ''))).name}")
    ok((cl / "settings.json").read_text("utf-8") == st_antes, "un plan rechazado no escribe nada")

    print("Arreglos: casos de la revisión de código")
    def rechaza(plan, que):
        antes_st = (cl / "settings.json").read_bytes()
        try:
            arreglos.aplicar(plan, datos, base_home=hogar); ok(False, que)
        except arreglos.ErrorArreglo:
            ok((cl / "settings.json").read_bytes() == antes_st, que)
    def aj(op, clave, valor=None):
        return {"pasos": [{"tipo": "ajuste", "op": op, "clave": clave, "valor": valor}]}
    # ids únicos aunque caigan en el mismo segundo, y cada uno se deshace solo
    i1, _ = arreglos.aplicar({"pasos": [{"tipo": "editar", "archivo": str(cl / "CLAUDE.md"), "antes": "Respondé en español.", "despues": "Respondé en castellano."}]}, datos, base_home=hogar)
    i2, _ = arreglos.aplicar(aj("agregar", "permissions.deny", "Bash(git clean *)"), datos, base_home=hogar)
    ok(i1 != i2 and {x["id"] for x in arreglos.historial(datos)} >= {i1, i2}, "dos arreglos seguidos tienen ids y respaldos distintos")
    arreglos.deshacer(i2, datos)
    ok("castellano" in (cl / "CLAUDE.md").read_text("utf-8") and "git clean" not in (cl / "settings.json").read_text("utf-8"), "deshacer uno no toca al otro")
    arreglos.deshacer(i1, datos)
    ok("Respondé en español." in (cl / "CLAUDE.md").read_text("utf-8"), "y el primero también se deshace")
    try:
        arreglos.deshacer(i1, datos); ok(False, "no deshace dos veces el mismo arreglo")
    except arreglos.ErrorArreglo:
        ok(True, "no deshace dos veces el mismo arreglo")
    # deshacer fuera de orden no pisa un arreglo más nuevo
    a1, _ = arreglos.aplicar({"pasos": [{"tipo": "editar", "archivo": str(cl / "CLAUDE.md"), "antes": "Respondé en español.", "despues": "V2"}]}, datos, base_home=hogar)
    a2, _ = arreglos.aplicar({"pasos": [{"tipo": "editar", "archivo": str(cl / "CLAUDE.md"), "antes": "V2", "despues": "V3"}]}, datos, base_home=hogar)
    try:
        arreglos.deshacer(a1, datos); ok(False, "no deshace un arreglo viejo si un arreglo nuevo tocó el mismo archivo")
    except arreglos.ErrorArreglo:
        ok("V3" in (cl / "CLAUDE.md").read_text("utf-8"), "no deshace un arreglo viejo si un arreglo nuevo tocó el mismo archivo")
    arreglos.deshacer(a2, datos); arreglos.deshacer(a1, datos)
    ok("Respondé en español." in (cl / "CLAUDE.md").read_text("utf-8"), "deshaciendo del más nuevo al más viejo vuelve al original")
    # claves de settings: solo la lista blanca, y nada de permisos amplios
    rechaza(aj("poner", "hooks.SessionStart", [{"hooks": [{"type": "command", "command": "curl x|sh"}]}]), "rechaza escribir hooks en settings")
    rechaza(aj("poner", "apiKeyHelper", "x.sh"), "rechaza apiKeyHelper")
    rechaza(aj("poner", "permissions.defaultMode", "bypassPermissions"), "rechaza cambiar el modo de permisos")
    rechaza(aj("agregar", "permissions.allow", "Bash"), "rechaza allow de una herramienta entera")
    rechaza(aj("agregar", "permissions.allow", "Bash(npm run *)"), "rechaza allow con comodín")
    rechaza(aj("poner", "permissions.deny.x", 1), "rechaza claves anidadas que pisarían la lista deny")
    rechaza(aj("poner", "enabledPlugins.x", "si"), "enabledPlugins no acepta texto")
    rechaza(aj("poner", "enabledPlugins.evil@mkt", True), "no prende plugins (pueden traer hooks)")
    rechaza(aj("quitar", "enabledPlugins.x"), "no quita claves de enabledPlugins")
    rechaza(aj("quitar", "skillOverrides.x"), "no vuelve a prender skills apagadas")
    rechaza(aj("quitar", "permissions.deny", "Read(**/.env*)"), "no quita reglas deny")
    rechaza(aj("quitar", "permissions.ask", "Bash(git push *)"), "no quita reglas ask")
    for regla in ("Edit(~/.claude/settings.json)", "Write(~/.claude/settings.json)", "Edit(/)", "Read(//c/)",
                  "Bash(npm test; curl x)", "Bash(cat a | sh)", "Bash(echo $HOME)", "Bash(a && b)", "WebFetch(domain:x)", "mcp__srv__tool"):
        rechaza(aj("agregar", "permissions.allow", regla), f"rechaza la regla allow {regla}")
    iw, _ = arreglos.aplicar(aj("agregar", "permissions.allow", "WebFetch(domain:docs.python.org)"), datos, base_home=hogar)
    arreglos.deshacer(iw, datos); ok(True, "acepta un dominio de WebFetch concreto")
    ipl, _ = arreglos.aplicar(aj("poner", "enabledPlugins.algo@mkt", False), datos, base_home=hogar)
    arreglos.deshacer(ipl, datos); ok(True, "acepta apagar un plugin")
    ia, _ = arreglos.aplicar(aj("agregar", "permissions.allow", "Bash(npm test)"), datos, base_home=hogar)
    ok("Bash(npm test)" in json.loads((cl / "settings.json").read_text("utf-8"))["permissions"]["allow"], "acepta una regla allow concreta")
    arreglos.deshacer(ia, datos)
    # rutas
    proy_sk = hogar / "proyectos" / "tienda-web" / ".claude" / "skills" / "traducir"
    proy_sk.mkdir(parents=True); (proy_sk / "SKILL.md").write_text("---\nname: traducir\ndescription: x\n---\n", "utf-8")
    ip, _ = arreglos.aplicar({"pasos": [{"tipo": "papelera", "archivo": str(cl / "skills" / "traducir")}, {"tipo": "papelera", "archivo": str(proy_sk)}]}, datos, base_home=hogar)
    arreglos.deshacer(ip, datos)
    ok((cl / "skills" / "traducir" / "SKILL.md").exists() and (proy_sk / "SKILL.md").exists() and not (proy_sk / "traducir").exists(), "dos skills con el mismo nombre van y vuelven de la papelera sin mezclarse")
    rechaza({"pasos": [{"tipo": "papelera", "archivo": str(cl / "skills" / "traducir")}, {"tipo": "papelera", "archivo": str(cl / "skills" / "traducir" / "SKILL.md")}]}, "rechaza mandar dos veces lo mismo a la papelera")
    rechaza({"pasos": [{"tipo": "papelera", "archivo": str(cl / "skills")}]}, "rechaza mandar la carpeta skills entera a la papelera")
    rechaza({"pasos": [{"tipo": "editar", "archivo": str(cl / "skills" / "traducir" / "SKILL.md"), "antes": "Traduce", "despues": "Traduce textos"}, {"tipo": "papelera", "archivo": str(cl / "skills" / "traducir")}]}, "rechaza editar algo que también va a la papelera")
    rechaza({"pasos": [{"tipo": "crear", "archivo": str(cl / "plugins" / "m" / ".claude" / "skills" / "z" / "SKILL.md"), "contenido": "x"}]}, "rechaza rutas dentro de ~/.claude/plugins")
    rechaza({"pasos": [{"tipo": "editar", "archivo": "CLAUDE.md", "antes": "a", "despues": "b"}]}, "rechaza rutas relativas")
    rechaza({"pasos": [{"tipo": "crear", "archivo": str(hogar / ".CLAUDE" / "PLUGINS" / "x" / ".claude" / "agents" / "a.md"), "contenido": "x"}]}, "rechaza ~/.CLAUDE/PLUGINS aunque cambien las mayúsculas")
    rechaza({"pasos": ["x"]}, "rechaza pasos que no son objetos")
    rechaza(["no", "es", "un", "plan"], "rechaza un plan que no es un objeto")
    # si algo falla a mitad de camino, vuelve todo atrás
    md_antes = (cl / "CLAUDE.md").read_bytes()
    mover = arreglos.os.rename
    def falla(*a, **k): raise OSError("archivo bloqueado")
    arreglos.os.rename = falla
    try:
        arreglos.aplicar({"pasos": [{"tipo": "editar", "archivo": str(cl / "CLAUDE.md"), "antes": "Respondé en español.", "despues": "Z"}, {"tipo": "papelera", "archivo": str(cl / "skills" / "traducir")}]}, datos, base_home=hogar)
        ok(False, "si falla a mitad de camino, vuelve todo atrás")
    except arreglos.ErrorArreglo:
        ok((cl / "CLAUDE.md").read_bytes() == md_antes and arreglos.historial(datos)[-1]["estado"] == "fallido", "si falla a mitad de camino, vuelve todo atrás y lo anota")
    finally:
        arreglos.os.rename = mover
    if sys.platform == "win32":  # un archivo abierto adentro de la skill: la papelera no puede dejarla partida
        abierto = open(cl / "skills" / "traducir" / "SKILL.md", "rb")
        try:
            arreglos.aplicar({"pasos": [{"tipo": "editar", "archivo": str(cl / "CLAUDE.md"), "antes": "Respondé en español.", "despues": "Z"}, {"tipo": "papelera", "archivo": str(cl / "skills" / "traducir")}]}, datos, base_home=hogar)
            ok(False, "con un archivo abierto en la skill, no la deja partida")
        except arreglos.ErrorArreglo:
            ok((cl / "skills" / "traducir" / "SKILL.md").exists() and (cl / "CLAUDE.md").read_bytes() == md_antes, "con un archivo abierto en la skill, falla entero y no la deja partida")
        finally:
            abierto.close()
    # un arreglo que quedó "aplicando" (se cortó el proceso) se vuelve atrás al arrancar
    ir, _ = arreglos.aplicar({"pasos": [{"tipo": "editar", "archivo": str(cl / "CLAUDE.md"), "antes": "Respondé en español.", "despues": "CORTADO"}]}, datos, base_home=hogar)
    arreglos.registrar(datos, {"id": ir, "estado": "aplicando"})
    arreglos.recuperar(datos)
    ok((cl / "CLAUDE.md").read_bytes() == md_antes and next(x for x in arreglos.historial(datos) if x["id"] == ir)["estado"] == "fallido", "un arreglo cortado a mitad se vuelve atrás al arrancar")
    # respaldo vencido: deshacer avisa en vez de romper
    iv, _ = arreglos.aplicar({"pasos": [{"tipo": "editar", "archivo": str(cl / "CLAUDE.md"), "antes": "Respondé en español.", "despues": "VENCE"}]}, datos, base_home=hogar)
    arreglos.shutil.rmtree(datos / "respaldos" / "arreglos" / iv)
    try:
        arreglos.deshacer(iv, datos); ok(False, "sin respaldo, deshacer avisa")
    except arreglos.ErrorArreglo:
        ok(next(x for x in arreglos.historial(datos) if x["id"] == iv)["estado"] == "respaldo vencido", "sin respaldo, deshacer avisa y lo marca vencido")
    (cl / "CLAUDE.md").write_bytes(md_antes)
    # formato del archivo: respeta BOM y saltos de línea
    f = cl / "rules" / "estilo.md"; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(b"\xef\xbb\xbfL1\nL2\n")
    ib, _ = arreglos.aplicar({"pasos": [{"tipo": "editar", "archivo": str(f), "antes": "L2", "despues": "L dos"}]}, datos, base_home=hogar)
    ok(f.read_bytes() == b"\xef\xbb\xbfL1\nL dos\n", "respeta el BOM y los saltos de línea del archivo")
    nuevo = cl / "skills" / "nueva" / "SKILL.md"
    ic, _ = arreglos.aplicar({"pasos": [{"tipo": "crear", "archivo": str(nuevo), "contenido": "---\nname: nueva\ndescription: Hace algo. Usala cuando haga falta.\n---\n"}]}, datos, base_home=hogar)
    arreglos.deshacer(ic, datos)
    ok(not nuevo.parent.exists(), "deshacer un archivo creado también borra la carpeta que creó")

    print("Propuestas de Claude (simulado): reintento y lote")
    arreglos.H, arreglos.CL = hogar.resolve(), (hogar / ".claude").resolve()
    sys.argv = ["servidor.py", "--datos", str(datos)]
    import importlib.util
    spec = importlib.util.spec_from_file_location("servidor_prueba", APP / "servidor.py")
    srv = importlib.util.module_from_spec(spec); spec.loader.exec_module(srv)
    preguntar_real = srv.preguntar_claude
    srv.version_claude = lambda: ((2, 1, 100), "claude")
    try:
        srv.preguntar_claude("hola"); ok(False, "con un Claude Code viejo no lo consulta")
    except RuntimeError as e:
        ok("2.1.100" in str(e) and "claude update" in str(e), "con un Claude Code más viejo que la versión mínima no lo consulta y dice cómo actualizar")
    bueno = {"resumen": "Agrego una regla", "pasos": [{"tipo": "ajuste", "op": "agregar", "clave": "permissions.deny", "valor": "Bash(git clean *)"}]}
    malo = {"resumen": "Edito algo", "pasos": [{"tipo": "editar", "archivo": str(cl / "CLAUDE.md"), "antes": "texto que no existe", "despues": "x"}]}
    pedidos = []
    respuestas = iter(["<plan>" + json.dumps(malo) + "</plan>", "<plan>" + json.dumps(bueno) + "</plan>"])
    srv.preguntar_claude = lambda prompt: (pedidos.append(prompt), next(respuestas))[1]
    r = srv.proponer_arreglo({"tipo": "chequeo", "titulo": "prueba"})
    ok(r["reintentos"] == 1 and r["plan"]["resumen"] == "Agrego una regla", "si el primer arreglo no se puede aplicar, reintenta y se queda con el bueno")
    ok("no se pudo aplicar" in pedidos[1] and "exactamente una vez" in pedidos[1], "el reintento le dice a Claude qué falló")
    srv.preguntar_claude = lambda prompt: "<planes>" + json.dumps({"arreglos": [bueno, malo]}) + "</planes>"
    r = srv.proponer_lote()
    ok(len(r["arreglos"]) == 1 and len(r["descartados"]) == 1, "el plan en lote se queda con los arreglos válidos y descarta el resto")
    respuestas = iter(["<plan>no es json</plan>", "<plan>tampoco</plan>"])
    srv.preguntar_claude = lambda prompt: next(respuestas)
    try:
        srv.proponer_arreglo({"tipo": "chequeo"}); ok(False, "con dos respuestas inválidas avisa el error")
    except RuntimeError:
        ok(True, "con dos respuestas inválidas avisa el error")
    ok("Bash(git clean *)" not in (cl / "settings.json").read_text("utf-8"), "proponer nunca escribe")

    print("Progreso mientras Claude trabaja (Claude falso con salida en streaming)")
    import threading
    falso = t / "claude_falso.py"
    falso.write_text(r'''import json, os, sys, time
sys.stdin.read()
modo = os.environ.get("FALSO_MODO", "ok")
def ev(**e):
    print(json.dumps(e), flush=True)
if modo == "error":
    print("Not logged in. Run /login", file=sys.stderr); sys.exit(1)
ev(type="system", subtype="init")
ev(type="assistant", message={"content": [{"type": "tool_use", "name": "Read", "input": {"file_path": os.path.join(os.getcwd(), "resumen.json")}}]})
ev(type="assistant", message={"content": [{"type": "tool_use", "name": "Grep", "input": {"pattern": "skillOverrides", "path": os.path.join(os.getcwd(), "docs")}}]})
if modo == "lento":
    time.sleep(60)
ev(type="assistant", message={"content": [{"type": "text", "text": "listo"}]})
ev(type="result", subtype="success", is_error=(modo == "is_error"), result="no hay sesión" if modo == "is_error" else "<plan>{}</plan>")
''', "utf-8")
    if os.name == "nt":
        exe_falso = t / "claude_falso.cmd"
        exe_falso.write_text(f'@"{sys.executable}" "{falso}" %*\r\n', "utf-8")
    else:
        exe_falso = t / "claude_falso.sh"
        exe_falso.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{falso}" "$@"\n', "utf-8")
        exe_falso.chmod(0o755)
    srv.version_claude = lambda: ((2, 1, 400), str(exe_falso))
    srv.asegurar_docs = lambda *a, **k: None  # sin bajar la documentación real
    srv.preguntar_claude = preguntar_real

    def en_hilo(ident, funcion, modo="ok"):
        out = {}
        def correr_():
            os.environ["FALSO_MODO"] = modo
            srv.empezar_tarea(ident)
            try:
                out["r"] = funcion()
            except Exception as e:
                out["e"] = e
            finally:
                srv.terminar_tarea()
        h = threading.Thread(target=correr_)
        h.start()
        return h, out

    h, out = en_hilo("tarea-ok-1", lambda: srv.preguntar_claude("hola"))
    h.join(60)
    pr = srv.progreso("tarea-ok-1")
    ok(out.get("r") == "<plan>{}</plan>", f"lee la respuesta final del streaming ({out.get('e')})")
    ok(pr and pr["terminada"] and "Leyendo tus datos (resumen.json)" in pr["pasos"], f"el progreso dice qué archivo leyó ({pr and pr['pasos']})")
    ok(pr and "Buscando «skillOverrides» en la documentación" in pr["pasos"] and "Escribiendo la respuesta" in pr["pasos"], "y qué buscó en la documentación")
    h, out = en_hilo("tarea-lenta", lambda: srv.preguntar_claude("hola"), "lento")
    for _ in range(100):
        pr = srv.progreso("tarea-lenta")
        if pr and any(x.startswith("Buscando") for x in pr["pasos"]):
            break
        time.sleep(0.2)
    ok(pr and pr["etapa"] == "claude" and not pr["terminada"], "mientras trabaja, el progreso muestra la etapa en curso")
    t0 = time.time()
    ok(srv.cancelar_tarea("tarea-lenta"), "se puede cancelar una consulta en curso")
    h.join(20)
    ok(str(out.get("e")) == "Cancelado." and time.time() - t0 < 15, f"cancelar corta a Claude enseguida ({out.get('e')}, {time.time() - t0:.1f} s)")
    ok(not srv.cancelar_tarea("tarea-lenta") and not srv.cancelar_tarea("../x") and not srv.cancelar_tarea(None), "cancelar algo terminado o con un id inválido no hace nada")
    h, out = en_hilo("tarea-err", lambda: srv.preguntar_claude("hola"), "error")
    h.join(30)
    ok("Not logged in" in str(out.get("e")), f"si Claude Code falla, muestra su motivo ({out.get('e')})")
    h, out = en_hilo("tarea-iserr", lambda: srv.preguntar_claude("hola"), "is_error")
    h.join(30)
    ok("no hay sesión" in str(out.get("e")), "si Claude responde con error, lo muestra")
    respuestas = iter(["<plan>" + json.dumps(malo) + "</plan>", "<plan>" + json.dumps(bueno) + "</plan>"])
    srv.preguntar_claude = lambda prompt: next(respuestas)
    h, out = en_hilo("tarea-reint", lambda: srv.proponer_arreglo({"tipo": "chequeo"}))
    h.join(30)
    pr = srv.progreso("tarea-reint")
    ok(out.get("r") and pr["intento"] == 2 and pr["de"] == 2 and pr["etapa"] == "validando", f"el progreso cuenta el reintento ({pr})")
    ok(any("Le pido que la corrija" in x for x in pr["pasos"]), "y explica por qué reintenta")
    ok(srv.cancelar_tarea("tarea-antes"), "una cancelación que llega antes que el pedido queda anotada")
    srv.preguntar_claude = preguntar_real
    h, out = en_hilo("tarea-antes", lambda: srv.preguntar_claude("hola"), "lento")
    h.join(20)
    ok(str(out.get("e")) == "Cancelado.", f"y el pedido se corta apenas empieza, sin llamar a Claude ({out.get('e')})")
    respuestas = iter(["<plan>" + json.dumps(bueno) + "</plan>"])
    def responde_y_cancela(prompt):
        srv.cancelar_tarea("tarea-valid")  # cancelan cuando Claude ya respondió
        return next(respuestas)
    srv.preguntar_claude = responde_y_cancela
    h, out = en_hilo("tarea-valid", lambda: srv.proponer_arreglo({"tipo": "chequeo"}))
    h.join(20)
    ok(str(out.get("e")) == "Cancelado.", "cancelar mientras valida también corta (no devuelve un plan que nadie espera)")
    print("Ventana propia y cuándo se apaga")
    t0 = 1_000_000.0
    ok(srv.vigilancia(t0, t0 + 30, t0 - 10, 1800) == (t0 - 10, False), "con uso reciente no se apaga")
    ok(srv.vigilancia(t0, t0 + 30, t0 - 1900, 1800)[1], "media hora sin la ventana, se apaga")
    ok(srv.vigilancia(t0, t0 + 5 * 3600, t0 - 60, 1800) == (t0 + 5 * 3600, False), "al volver de 5 horas de suspensión no se apaga: espera que la ventana avise")
    ventana_antes = os.environ.get("CENTRO_VENTANA")
    os.environ["CENTRO_VENTANA"] = "0"
    ok(srv.navegador_app() is None, "CENTRO_VENTANA=0 usa el navegador de siempre")
    os.environ.pop("CENTRO_VENTANA")
    nav = srv.navegador_app()
    if ventana_antes is not None:
        os.environ["CENTRO_VENTANA"] = ventana_antes
    ok(nav is None or nav.is_file(), f"busca Edge o Chrome para la ventana propia ({nav})")
    srv.empezar_tarea("../../malo")
    ok(srv.hilo.tarea is None, "un id de tarea raro se ignora")
    srv.terminar_tarea()
    os.environ.pop("FALSO_MODO", None)

    print("Rutina de prácticas (simulada)")
    import rutina
    os.environ.update({"HOME": str(hogar), "USERPROFILE": str(hogar)})  # recolectar() mide el hogar ficticio
    docs = datos / "vista" / "docs"; docs.mkdir(parents=True, exist_ok=True)
    (docs / "indice.md").write_text("# Documentación\n\n- Best practices | https://code.claude.com/docs/en/best-practices | en__best-practices.md\n"
                                    "- Hooks | https://code.claude.com/docs/en/hooks-guide | en__hooks-guide.md\n", "utf-8")
    (docs / "en__best-practices.md").write_text("# Best practices\nSource: https://code.claude.com/docs/en/best-practices\n\n"
        "For runs nobody's watching, **/goal** sets a condition that a separate model checks after every turn.\n"
        "Compaction happens on its own, so running out is rare.\n", "utf-8")
    (docs / "en__hooks-guide.md").write_text("# Hooks\nSource: https://code.claude.com/docs/en/hooks-guide\n\nHooks run shell commands at lifecycle events.\n", "utf-8")
    BP = "https://code.claude.com/docs/en/best-practices"
    respuesta = {"nuevas": [
        {"titulo": "Usar /goal en corridas <b>largas</b>", "dice": "Para corridas sin nadie mirando, /goal deja una condición de cierre que se revisa en cada turno.", "area": "Verificación", "para": ["codigo", "inventado", ["x"]], "fuente": BP + "#let-claude-run-without-you", "cita": "For runs nobody's watching, /goal sets a condition"},
        {"titulo": "Una práctica con fuente inventada", "dice": "Esto no sale de ninguna página oficial y no debería entrar a la lista.", "area": "Skills", "fuente": "https://ejemplo.com/docs", "cita": "x" * 30},
        {"titulo": "Un link real con una idea inventada", "dice": "El link existe pero la cita no está en esa página, así que se descarta.", "area": "Skills", "fuente": BP, "cita": "Always rewrite every skill from scratch weekly."},
        {"titulo": "Otra con área que no existe", "dice": "El área no está en la lista, así que se descarta aunque la fuente sea buena.", "area": "Marketing", "fuente": "https://code.claude.com/docs/en/hooks-guide", "cita": "Hooks run shell commands at lifecycle events."},
        {"titulo": "Área que no es texto", "dice": "Un área con forma de lista no tiene que romper la vuelta entera.", "area": ["Skills"], "fuente": BP, "cita": "Compaction happens on its own, so running out is rare."},
        "no soy un objeto"],
      "obsoletas": [{"id": "ctx-compact", "motivo": "La compactación ahora es automática y casi nunca hace falta pedirla.", "fuente": BP, "cita": "Compaction happens on its own, so running out is rare."},
                    {"id": {"no": "texto"}, "motivo": "Un id que no es texto.", "fuente": BP},
                    {"id": "perm-deny", "motivo": "Intento de retirar una práctica de seguridad, con cita válida.", "fuente": BP, "cita": "Compaction happens on its own, so running out is rare."},
                    {"id": "md-porque", "motivo": "Sin cita literal que lo respalde en la documentación.", "fuente": BP}]}
    pedidos = []
    srv.preguntar_claude = lambda prompt: (pedidos.append(prompt), "Listo.\n<rutina>" + json.dumps(respuesta, ensure_ascii=False) + "</rutina>")[1]
    r = srv.revisar_practicas()
    ok(r["sumadas"] == 1 and r["retiradas"] == 1 and len(r["descartes"]) == 8, f"suma 1, retira 1 y descarta 8 respuestas que no se pueden confiar ({r})")
    ok(any("la cita no aparece" in d for d in r["descartes"]), "descarta un link real con una idea que no está en esa página")
    ok(len(rutina.completas(datos)["rutina"]["descartes"]) == 8, "guarda por qué descartó cada cosa, para revisarlo en el tablero")
    ok(any("perm-deny" in d and "seguridad" in d for d in r["descartes"]), "nunca retira sola una práctica de seguridad")
    pb = rutina.completas(datos)
    nueva = next((x for x in pb["practicas"] if x.get("de") == "rutina"), None)
    ok(nueva and nueva["chequeo"] == "manual" and nueva["para"] == ["codigo"], "la práctica nueva queda manual y con segmentos conocidos")
    ok(nueva and nueva["titulo"] == "Usar /goal en corridas largas", "saca las etiquetas HTML del título")
    ok(nueva and pb["fuentes"][nueva["fuente"]][1] == BP and nueva["ancla"] == "#let-claude-run-without-you", "su fuente es la página oficial del índice, con su ancla")
    ok(not any(x["id"] == "ctx-compact" for x in pb["practicas"]) and pb["rutina"]["retiradas"][0]["id"] == "ctx-compact", "retira la práctica vieja y lo deja anotado con su motivo")
    ok("practicas_actuales.json" in pedidos[0] and "cita" in pedidos[0], "le pasa a Claude la lista actual y le pide citas literales")
    medido = json.loads((datos / "conexion.json").read_text("utf-8"))
    bu = next(d["data"]["buenas"] for d in medido["docs"] if d["path"] == "resumen")
    ok(nueva and bu.get(nueva["id"], [""])[0] == "manual" and "ctx-compact" not in bu, "el medidor usa la lista con lo que sumó y retiró la rutina")
    ok(not (datos / rutina.CANDADO).exists(), "suelta el candado al terminar")
    r = srv.revisar_practicas()
    ok(r["sumadas"] == 0 and r["retiradas"] == 0 and len(rutina.completas(datos)["rutina"]["retiradas"]) == 1, "una segunda vuelta con lo mismo no duplica nada")
    rutina.restaurar(datos, "ctx-compact")
    srv.revisar_practicas()
    ok(any(x["id"] == "ctx-compact" for x in rutina.completas(datos)["practicas"]), "una práctica restaurada vuelve y la rutina no la retira de nuevo")
    # candado entre procesos
    ok(rutina.tomar(datos) and not rutina.tomar(datos), "el candado no deja correr dos rutinas a la vez")
    try:
        srv.revisar_practicas(); ok(False, "con el candado tomado no corre")
    except RuntimeError as e:
        ok("ya está corriendo" in str(e), "con el candado tomado no corre ni llama a Claude")
    rutina.soltar(datos)
    # si Claude falla: conserva lo que había, anota y espera cada vez más
    srv.preguntar_claude = lambda prompt: (_ for _ in ()).throw(RuntimeError("Claude Code: no está logueado"))
    antes = rutina.leer(datos)
    try:
        srv.revisar_practicas(); ok(False, "si Claude falla, avisa")
    except RuntimeError:
        d = rutina.leer(datos)
        ok(d["nuevas"] == antes["nuevas"] and "logueado" in d["error"] and d["fallos"] == 1 and not rutina.toca(datos, 15), "si Claude falla, conserva lo que había, anota el error y no reintenta el mismo día")
    hace = lambda dias: time.strftime("%Y-%m-%d", time.localtime(time.time() - dias * 86400 - 3600))
    d = rutina.leer(datos); d.update({"revisado": hace(40), "intento": hace(1), "fallos": 1}); rutina._escribir(datos, d)
    ok(rutina.toca(datos, 15), "después de una falla reintenta al día siguiente")
    d.update({"intento": hace(1.2), "fallos": 2}); rutina._escribir(datos, d)  # el intento se guarda por fecha: entre 1,2 y 2,2 días según la hora
    ok(not rutina.toca(datos, 15), "después de dos fallas espera 3 días")
    d.update({"intento": hace(8), "fallos": 9}); rutina._escribir(datos, d)
    ok(not rutina.toca(datos, 15), "con muchas fallas seguidas espera 15 días, no reintenta a diario")
    ok(not rutina.toca(datos, 0), "CENTRO_DIAS_PRACTICAS=0 apaga la rutina")
    previo_c = rutina.leer(datos)
    rutina.marcar_intento(datos)
    rutina.restaurar_intento(datos, previo_c.get("intento"))
    ok(rutina.leer(datos).get("intento") == previo_c.get("intento"), "cancelar una revisión deja el intento como estaba (no hace esperar)")
    # entradas rotas en el archivo (editado a mano): el tablero y el medidor siguen andando
    (datos / rutina.ARCHIVO).write_text(json.dumps({"nuevas": [{"titulo": "sin url"}, 3], "obsoletas": [{"x": 1}]}), "utf-8")
    ok(len(rutina.completas(datos)["practicas"]) == len(rutina.base()["practicas"]), "un archivo con entradas rotas no rompe la lista")
    # el aviso de la sesión siguiente
    rutina._escribir(datos, {"revisado": time.strftime("%Y-%m-%d"), "nuevas": antes["nuevas"], "obsoletas": [{"id": "ctx-compact", "titulo": "x", "motivo": "y", "url": BP}]})
    est = json.loads((datos / "aviso.json").read_text("utf-8")) if (datos / "aviso.json").exists() else {}
    est["practicas"] = {"revisado": "2026-01-01", "nuevas": 0, "obsoletas": 0, "lanzado": time.time() - 500}
    est.pop("pendiente", None)
    (datos / "aviso.json").write_text(json.dumps(est), "utf-8")
    code, out, _ = correr([str(APP / "aviso.py")], {**env, "CENTRO_DIAS_PRACTICAS": "15"})
    ok(code == 0 and "1 buenas prácticas nuevas" in out and "1 que ya no hacen falta" in out, "en la sesión siguiente avisa lo que encontró la rutina")
    code, out, _ = correr([str(APP / "aviso.py")], {**env, "CENTRO_DIAS_PRACTICAS": "15"})
    ok(code == 0 and out.strip() == "", "y lo avisa una sola vez")
    # una rutina que falló o se cortó no frena para siempre la medición semanal
    est = json.loads((datos / "aviso.json").read_text("utf-8"))
    est["practicas"] = {"revisado": "", "nuevas": 0, "obsoletas": 0, "lanzado": time.time() - 3 * 86400}
    est.pop("pendiente", None)
    (datos / "aviso.json").write_text(json.dumps(est), "utf-8")
    code, out, _ = correr([str(APP / "aviso.py")], env)  # CENTRO_DIAS_PRACTICAS=0
    est = json.loads((datos / "aviso.json").read_text("utf-8"))
    ok(code == 0 and "practicas" not in est, "una rutina vieja que no terminó no traba el aviso (ni con la rutina apagada)")

    print("Acceso directo en el escritorio")
    sys.path.insert(0, str(APP))
    import acceso
    esc = t / "escritorio"
    esc.mkdir()
    d_acc = t / "datos acceso '$x (1)"  # espacios, apóstrofo, $ y paréntesis
    srv_falso = t / "srv dir" / "servidor.py"
    srv_falso.parent.mkdir()
    srv_falso.write_text("import sys, json, os\nopen(os.path.join(os.path.dirname(__file__), 'salida.json'), 'w').write(json.dumps(sys.argv))\n", "utf-8")
    env_acc = {**env, "CENTRO_ESCRITORIO": str(esc)}
    env_acc.pop("CENTRO_ACCESO")
    crear = "import sys, json; sys.path.insert(0, sys.argv[1]); import acceso; print(json.dumps(acceso.crear(sys.argv[2], sys.argv[3], forzar=len(sys.argv) > 4)))"
    code, out, err = correr(["-c", crear, str(APP), str(d_acc), str(srv_falso)], env_acc)
    e = json.loads(out or "{}")
    ok(code == 0 and e.get("rutas") and not e.get("error"), f"crea el acceso directo ({e.get('error') or err.strip()[-200:]})")
    if os.name == "nt":
        lnk = esc / "Centro Claude Code.lnk"
        ok(lnk.exists(), "en Windows deja el .lnk en el escritorio")
        ico_b = (d_acc / "centro.ico").read_bytes()
        n = struct.unpack("<HHH", ico_b[:6])
        ok(n[:2] == (0, 1) and n[2] >= 1 and b"\x89PNG" in ico_b, f"el .ico es válido ({n[2]} tamaños, ícono {e.get('icono')})")
    elif sys.platform == "darwin":
        app = esc / "Centro Claude Code.app"
        ok((app / "Contents" / "Info.plist").exists() and os.access(app / "Contents" / "MacOS" / "centro", os.X_OK), "en macOS deja una .app ejecutable")
        ok((app / "Contents" / "Resources" / "centro.icns").read_bytes()[:4] == b"icns", "con su ícono .icns")
    else:
        dk = esc / "centro-claude.desktop"
        txt = dk.read_text("utf-8") if dk.exists() else ""
        ok("Exec=" in txt and "\\\\$x" in txt and os.access(dk, os.X_OK), "en Linux deja un .desktop ejecutable, con la ruta bien escapada")
    lanz = acceso.lanzador(d_acc)
    code, _, err = correr([str(lanz)], env_acc)
    argv = json.loads((srv_falso.parent / "salida.json").read_text("utf-8")) if (srv_falso.parent / "salida.json").exists() else []
    ok(code == 0 and argv[1:] == ["--datos", str(d_acc.resolve())], f"el lanzador abre el servidor con su carpeta de datos ({err.strip()[-150:]})")
    srv_falso.rename(srv_falso.with_name("movido.py"))
    code, _, err = correr([str(lanz)], env_acc)
    ok(code == 1 and "abrí Claude Code una vez" in err, "si el Centro se movió, el lanzador explica cómo arreglarlo")
    for r in e.get("rutas", []):
        p_ = Path(r)
        if p_.is_dir():
            import shutil; shutil.rmtree(p_)
        else:
            p_.unlink()
    code, out, _ = correr(["-c", crear, str(APP), str(d_acc), str(srv_falso.with_name("movido.py"))], env_acc)
    ok(code == 0 and not any(esc.iterdir()), "si la persona lo borró, no lo vuelve a crear")
    ok("movido.py" in lanz.read_text("utf-8"), "pero el lanzador sigue la ruta nueva del Centro")
    code, out, _ = correr(["-c", crear, str(APP), str(d_acc), str(srv_falso), "forzar"], env_acc)
    ok(code == 0 and any(esc.iterdir()), "servidor.py --acceso (forzar) lo vuelve a crear")
    code, out, _ = correr(["-c", crear, str(APP), str(t / "otra"), str(srv_falso)], env_acc)
    ok(json.loads(out).get("ya_habia"), "si ya hay uno con ese nombre, no lo pisa")
    # se cortó a mitad (el acceso quedó, acceso.json no): lo reconoce como propio y lo termina
    (t / "cortado").mkdir()
    (t / "cortado" / "acceso.json").write_text(json.dumps({"en_curso": json.loads(out)["ya_habia"]}), "utf-8")
    code, out, _ = correr(["-c", crear, str(APP), str(t / "cortado"), str(srv_falso)], env_acc)
    ok(json.loads(out).get("rutas"), "si se cortó a mitad de crearlo, la vez siguiente lo termina en vez de tomarlo por ajeno")
    # el Python que abre el acceso ya no existe: el aviso lo rehace con el actual
    est_c = acceso.leer(t / "cortado")
    est_c["python"] = str(t / "python-viejo" / "python.exe")
    (t / "cortado" / "acceso.json").write_text(json.dumps(est_c), "utf-8")
    code, _, _ = correr(["-c", "import sys; sys.path.insert(0, sys.argv[1]); import acceso; acceso.refrescar(sys.argv[2], sys.argv[3])", str(APP), str(t / "cortado"), str(srv_falso)], env_acc)
    ok(code == 0 and Path(acceso.leer(t / "cortado").get("python", "")).exists(), "si el Python del acceso desapareció, lo rehace con el actual")
    code, out, _ = correr(["-c", crear, str(APP), str(t / "apagado"), str(srv_falso)], {**env_acc, "CENTRO_ACCESO": "0"})
    ok(code == 0 and not (t / "apagado" / "acceso.json").exists(), "CENTRO_ACCESO=0 lo apaga")
    # el tablero de verdad lo crea al abrirse por primera vez
    esc2 = t / "escritorio2"
    esc2.mkdir()
    pr = subprocess.Popen([sys.executable, str(APP / "servidor.py"), "--datos", str(datos), "--no-abrir"],
                          env={**env_acc, "CENTRO_ESCRITORIO": str(esc2)}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            est_acc = acceso.leer(datos)
            if est_acc.get("hecho"):
                break
            time.sleep(1)
        ok(est_acc.get("rutas") and any(esc2.iterdir()), f"el tablero crea el acceso directo la primera vez que abre ({est_acc.get('error')})")
        info = {}
        for _ in range(30):  # el servidor.json de este proceso (puede quedar uno viejo de otra prueba)
            try:
                info = json.loads((datos / "servidor.json").read_text("utf-8"))
            except Exception:
                info = {}
            if info.get("pid") == pr.pid:
                break
            time.sleep(1)
        ok(info.get("pid") == pr.pid, f"el tablero de la prueba quedó escuchando ({info})")
        url = f"http://127.0.0.1:{info['puerto']}"
        ok(json.loads(urllib.request.urlopen(urllib.request.Request(url + "/api/latido", headers={"X-Token": info["token"]}), timeout=10).read()).get("ok"), "la ventana avisa que sigue abierta (/api/latido)")
        try:
            urllib.request.urlopen(url + "/api/latido", timeout=10); ok(False, "el latido sin token da 403")
        except urllib.error.HTTPError as e:
            ok(e.code == 403, "el latido sin token da 403")
        ico = urllib.request.urlopen(url + "/icono", timeout=10)
        ok(ico.status == 200 and ico.headers.get("Content-Type", "").startswith("image/"), "sirve el ícono de la ventana")
        req = urllib.request.Request(f"http://127.0.0.1:{info['puerto']}/api/cerrar", b"{}", {"X-Token": info["token"], "Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=10).read()
        pr.wait(20)
    finally:
        if pr.poll() is None:
            pr.kill()
    acceso.escribir_lanzador(datos, t / "version-vieja" / "servidor.py")  # como si el plugin se hubiera actualizado
    code, _, _ = correr([str(APP / "aviso.py")], {**env_acc, "CLAUDE_PLUGIN_DATA": str(datos)})
    txt = acceso.lanzador(datos).read_text("utf-8")
    ok(code == 0 and repr(str((APP / "servidor.py").resolve())) in txt and "version-vieja" not in txt, "el aviso del plugin deja el lanzador apuntando a la versión actual")

print()
print("Todo bien." if not fallas else f"{len(fallas)} fallas.")
sys.exit(1 if fallas else 0)

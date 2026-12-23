"""Pruebas de punta a punta sobre una carpeta de usuario ficticia (nunca toca tu Claude Code).

    python pruebas/probar.py
Sale con 0 si todo pasa.
"""
import json, os, subprocess, sys, tempfile, time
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
    env = {**os.environ, "HOME": str(hogar), "USERPROFILE": str(hogar), "PYTHONIOENCODING": "utf-8", "CLAUDE_PLUGIN_DATA": str(datos)}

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
    ok(not (cl / "skills" / "traducir").exists() and (datos / "papelera" / ident / "traducir" / "SKILL.md").exists(), "manda la skill a la papelera (no la borra)")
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

    print("Propuestas de Claude (simulado): reintento y lote")
    arreglos.H, arreglos.CL = hogar.resolve(), (hogar / ".claude").resolve()
    sys.argv = ["servidor.py", "--datos", str(datos)]
    import importlib.util
    spec = importlib.util.spec_from_file_location("servidor_prueba", APP / "servidor.py")
    srv = importlib.util.module_from_spec(spec); spec.loader.exec_module(srv)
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

print()
print("Todo bien." if not fallas else f"{len(fallas)} fallas.")
sys.exit(1 if fallas else 0)

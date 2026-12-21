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

print()
print("Todo bien." if not fallas else f"{len(fallas)} fallas.")
sys.exit(1 if fallas else 0)

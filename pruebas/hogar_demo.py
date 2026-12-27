"""Arma una carpeta de usuario ficticia con un Claude Code de ejemplo.

Sirve para las pruebas y para sacar capturas sin datos reales:
    python pruebas/hogar_demo.py <carpeta>
Después se corre el recolector con HOME/USERPROFILE apuntando a esa carpeta.
"""
import json, sys, time
from pathlib import Path


def escribir(p, texto):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(texto, "utf-8")


def skill(cl, nombre, desc, cuerpo="Pasos de la skill.\n", roto=False):
    fm = f"name: {nombre}\ndescription: {desc}\n" if not roto else f"name: {nombre}\ndescription: {desc}: con dos puntos: sin comillas\n"
    escribir(cl / "skills" / nombre / "SKILL.md", f"---\n{fm}---\n\n# {nombre}\n\n{cuerpo}")


def armar(h: Path):
    cl = h / ".claude"
    escribir(cl / "settings.json", json.dumps({
        "model": "opus",
        "permissions": {
            "allow": ["Bash(npm test)", "Bash(git status)", "Bash(python *)", "WebFetch(domain:docs.python.org)"],
            "deny": ["Read(./.env)", "Read(./secrets/**)", "Bash(git * --hard*)"],
        },
        "enabledPlugins": {},
    }, indent=2))
    escribir(cl / "CLAUDE.md", "# Preferencias\n\n- Respondé en español.\n- NUNCA uses emojis.\n- Usá pnpm: el lockfile es de pnpm.\n")
    skill(cl, "informe-semanal", "Arma el informe semanal del equipo a partir de las notas. Usala cuando pidan el informe de la semana.")
    skill(cl, "revisar-pr", "Revisa un pull request contra las convenciones del repo. Usala antes de aprobar un PR.")
    skill(cl, "traducir", "Traduce textos técnicos.")
    skill(cl, "planilla", "Genera planillas", roto=True)
    skill(cl, "publicar-post", "Publica el post del blog en producción. Usala cuando pidan publicar.")
    skill(cl, "armar-release", "Arma la release del producto. Usala cuando pidan una release.",
          "".join(f"{i}. Hacé el paso {i} tal cual.\n" for i in range(1, 15)))
    skill(cl, "revisar-deps", "Revisa dependencias viejas. Usala cuando pidan revisar dependencias.",
          "Objetivo: ninguna dependencia con vulnerabilidades conocidas.\n" + "".join(f"{i}. Paso {i}.\n" for i in range(1, 15)))
    skill(cl, "elegir-lib", "Ayuda a elegir una librería. Usala cuando pidan comparar librerías.",
          "Mirá:\n1. Uso.\n2. Licencia.\n3. Mantenimiento.\n\nY también:\n1. Tamaño.\n2. Tipos.\n3. Docs.\n4. Tests.\n5. Issues.\n\nAdemás:\n1. A.\n2. B.\n3. C.\n4. D.\n")
    escribir(cl / "scheduled-tasks" / "limpieza-semanal" / "SKILL.md", "---\nname: limpieza-semanal\ndescription: Limpia ramas viejas.\n---\n\nLimpiá.\n")
    escribir(cl / "agents" / "buscador.md", "---\nname: buscador\ndescription: Busca en el código. Usalo para búsquedas amplias.\ntools: Read, Grep, Glob\nmodel: haiku\n---\n\nBuscá y resumí.\n")
    escribir(cl / "agents" / "escritor.md", "---\nname: escritor\ndescription: Escribe documentación.\n---\n\nEscribí docs.\n")

    # proyecto de código con hook Stop y otro sin
    for nombre, stop in (("tienda-web", True), ("api-pagos", False)):
        p = h / "proyectos" / nombre
        escribir(p / "package.json", '{"name": "%s", "scripts": {"test": "vitest run"}}' % nombre)
        (p / ".git").mkdir(parents=True, exist_ok=True)
        escribir(p / "CLAUDE.md", f"# {nombre}\n\nPruebas: `pnpm test`.\n")
        if stop:
            escribir(p / ".claude" / "settings.json", json.dumps({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "pnpm test 1>&2 || exit 2"}]}]}}))
    escribir(h / "proyectos" / "api-pagos" / "REVIEW.md", "# Qué mirar\n\nErrores de lógica y seguridad. Como máximo 5 detalles menores.\n")

    ahora = int(time.time() * 1000)
    escribir(h / ".claude.json", json.dumps({
        "installMethod": "native", "numStartups": 120,
        "skillUsage": {"informe-semanal": {"usageCount": 14, "lastUsedAt": ahora - 86400000},
                       "revisar-pr": {"usageCount": 30, "lastUsedAt": ahora - 3600000}},
        "projects": {str(h / "proyectos" / "tienda-web"): {}, str(h / "proyectos" / "api-pagos"): {}},
    }))
    # dos sesiones: solo nombres de herramientas, como las reales
    for i, herramientas in enumerate((["Read", "Edit", "Bash"], ["Grep", "Read", "Agent"])):
        lineas = []
        for j, t in enumerate(herramientas):
            inp = {"subagent_type": "general-purpose"} if t == "Agent" else {}
            lineas.append(json.dumps({"type": "assistant", "timestamp": f"2026-12-1{i}T1{j}:00:00Z",
                                      "message": {"content": [{"type": "tool_use", "name": t, "input": inp}]}}))
        lineas.append(json.dumps({"type": "assistant", "timestamp": f"2026-12-1{i}T12:00:00Z",
                                  "message": {"content": [{"type": "tool_use", "name": "Skill", "input": {"skill": "revisar-pr"}}]}}))
        escribir(cl / "projects" / f"demo-{i}" / f"sesion-{i}.jsonl", "\n".join(lineas) + "\n")


if __name__ == "__main__":
    destino = Path(sys.argv[1]).resolve()
    armar(destino)
    print(f"Carpeta de usuario de ejemplo en {destino}")

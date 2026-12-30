---
name: abrir
description: Abre el tablero local del Centro de comando de Claude Code, que audita skills, plugins, agentes, hooks, conectores y CLAUDE.md contra las buenas prácticas oficiales y deja apagar, arreglar y ordenar con un botón. Usala cuando la persona pida abrir el centro, el tablero o el dashboard de su Claude Code.
---

# Abrir el tablero

Avisá en una línea qué vas a hacer: levantar un tablero en esta PC (solo escucha en 127.0.0.1) que lee la configuración de Claude Code en modo solo lectura. No pidas confirmación: no cambia nada.

1. **Python 3.** Probá en orden, con un tope de 15 segundos cada uno, hasta que uno imprima `Python 3.9` o más nuevo: `py -3 --version`, `python3 --version`, `python --version`. En Windows, `python` puede ser un alias de la Microsoft Store que se cuelga: si no responde, pasá al siguiente. Si ninguno sirve, explicá que hace falta Python 3 (python.org) y pará.

2. **Levantalo separado de esta sesión**, para que siga abierto aunque cierres Claude Code. Con `<python>` el comando que funcionó:
   - Windows (PowerShell):
     `Start-Process -WindowStyle Hidden -FilePath <python> -ArgumentList '"${CLAUDE_PLUGIN_ROOT}/app/servidor.py"','--datos','"${CLAUDE_PLUGIN_DATA}"' -RedirectStandardOutput "${CLAUDE_PLUGIN_DATA}/servidor.log" -RedirectStandardError "${CLAUDE_PLUGIN_DATA}/servidor.err"`
     (si `<python>` es `py -3`, usá `-FilePath py` y sumá `'-3'` como primer argumento).
   - macOS o Linux: `nohup <python> "${CLAUDE_PLUGIN_ROOT}/app/servidor.py" --datos "${CLAUDE_PLUGIN_DATA}" > "${CLAUDE_PLUGIN_DATA}/servidor.log" 2> "${CLAUDE_PLUGIN_DATA}/servidor.err" &`

3. **Esperá a que abra.** Leé `${CLAUDE_PLUGIN_DATA}/servidor.log` cada pocos segundos, hasta 2 minutos (la primera vez mide todo antes de abrir). Cuando aparezca `Tablero abierto en` o `Ya estaba abierto`, el navegador ya se abrió solo. Si no aparece, mostrá las últimas líneas de `servidor.err` y pará.

4. **Cerrá en 2 o 3 líneas:** que el tablero está abierto en su propia ventana (si no se abrió, que abra la URL del log), que mientras la ventana esté abierta no se apaga y que se cierra solo media hora después de cerrarla, que la próxima vez lo puede abrir con el acceso directo **Centro Claude Code** del escritorio (si `${CLAUDE_PLUGIN_DATA}/acceso.json` tiene `rutas`; se crea a los pocos segundos de abrir), y:
   - si `${CLAUDE_PLUGIN_DATA}/base.json` no tiene un documento que termine en `/perfil`, sugerí `/centro:entrevista` para que las recomendaciones se ajusten a su trabajo;
   - si ya tiene perfil, sugerí `/centro:recomendar` para el plan de mejoras.

No muestres el token de la URL salvo que el navegador no se haya abierto.

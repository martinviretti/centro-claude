# Centro de comando de Claude Code

[![Pruebas](https://github.com/martinviretti/centro-claude/actions/workflows/pruebas.yml/badge.svg)](https://github.com/martinviretti/centro-claude/actions/workflows/pruebas.yml) · [English](README.en.md) · [Arquitectura](ARQUITECTURA.md)

Un `/doctor` con tablero: un plugin de Claude Code que audita tu configuración entera, te muestra su estado en un panel local y te recomienda qué mejorar según la documentación oficial de Anthropic y según cómo trabajás vos.

> **In English** ([full README](README.en.md)): a Claude Code plugin that audits your whole setup (skills, plugins, agents, hooks, permissions, MCP, CLAUDE.md), scores it against Anthropic's official best practices, opens a local dashboard to fix things with one click, and tailors recommendations to your work profile through a short interview. It runs on your own Claude Code account (`claude -p`), reads no conversation content or secrets, and checks back weekly in the background.

![Resumen general del tablero](docs/resumen.jpg)

## Qué hace

- **Mide todo tu Claude Code, en solo lectura:** skills, plugins, agentes, hooks, conectores, permisos, cada CLAUDE.md global y de proyecto, y cómo usaste todo eso en tus últimas 50 sesiones. De las sesiones solo cuenta nombres de herramientas; nunca lee lo que hablaste.
- **Lo compara con las buenas prácticas oficiales:** 39 prácticas, más de la mitad medidas en forma automática, cada una con el link a la página oficial. Incluye lo nuevo de diciembre de 2026: reglas `deny` en vez de "nunca" en CLAUDE.md, modo auto con `autoMode` bien configurado, reglas `allow` amplias, hooks `Stop` como verificación obligatoria y `REVIEW.md`. También skills escritas como recetas de pasos fijos en vez de encargos con objetivo, tareas programadas para lo que se repite y plan mode como modo de inicio.
- **Arregla de verdad, desde el tablero:** cada chequeo en rojo, cada buena práctica que no cumplís y cada componente tiene un botón **Arreglar con Claude**. Claude revisa tus archivos y la documentación oficial y propone el cambio exacto: mandar una skill inútil a la papelera, reescribir una descripción, recortar un CLAUDE.md, agregar o quitar un permiso. Ves lo que sale y lo que entra; si lo aplicás, queda respaldo y un botón para deshacer.
- **Plan de arreglos en lote:** un botón le pide a Claude los arreglos que más te sirven según tu perfil (hasta 8). Tildás cuáles querés y se aplican todos, cada uno con su respaldo.
- **Historial con deshacer:** "Arreglos hechos" muestra qué se cambió y cuándo, con un Deshacer en cada uno.
- **Si Claude se equivoca, reintenta:** antes de mostrarte un arreglo, el tablero lo valida. Si no se puede aplicar tal cual, le devuelve el error a Claude y le pide corregirlo.
- **Decisiones rápidas:** también podés marcar en el inventario qué mantener, apagar o arreglar y aplicarlo todo junto.
- **Recomienda según tu perfil:** `/centro:entrevista` te hace unas preguntas sobre tu trabajo, y las recomendaciones se ordenan según eso. Por ejemplo, si manejás datos de clientes, pesan más los permisos y la privacidad.
- **Usa tu cuenta:** el asistente del tablero y las recomendaciones corren con `claude -p` en tu PC. No hay API key ni servidor externo.
- **Te avisa solo:** una vez por semana mide de nuevo en segundo plano. Si el puntaje bajó o apareció algo en rojo, te lo dice al abrir Claude Code. Si no cambió nada, no dice nada.
- **Se mantiene al día solo, con tu cuenta:** cada 15 días tu propio Claude Code baja la documentación oficial y la compara con la lista de prácticas. Suma lo que se recomienda de nuevo y retira lo que la documentación ya da por viejo, siempre citando la página oficial. No depende del autor ni de este repo. Usa algo de tu plan (una consulta cada 15 días); con `CENTRO_DIAS_PRACTICAS=0` se apaga y hay un botón "Revisar ahora" en Buenas prácticas.

![Buenas prácticas comparadas con tu configuración](docs/buenas-practicas.jpg)

![Arreglar con Claude: el cambio exacto antes de aplicarlo](docs/arreglar.jpg)

![Plan de arreglos en lote](docs/plan-arreglos.jpg)

![Historial de arreglos con deshacer](docs/historial.jpg)

![Rutina de prácticas: lo que sumó y retiró tu propio Claude Code](docs/rutina.jpg)

## Instalar

Requisitos: Claude Code 2.1.162 o más nuevo (`claude --version`; se actualiza con `claude update`) y Python 3.9 o más nuevo. Con una versión anterior de Claude Code el tablero mide igual, pero no consulta a Claude: desde esa versión, en Windows, las reglas que le impiden leer secretos también se aplican a sus búsquedas. Solo usa la biblioteca estándar: no hay nada que instalar con pip.

```powershell
claude plugin marketplace add martinviretti/centro-claude
```

```powershell
claude plugin install centro@centro-claude
```

También se puede desde una sesión con `/plugin`.

### Sin instalar el plugin

Hay empresas que solo dejan agregar marketplaces aprobados (en ese caso, `claude plugin marketplace add` da "blocked by enterprise policy"). El tablero funciona igual sin el plugin, porque es un programa local de Python:

1. Bajá el repo (`git clone` o el ZIP de GitHub).
2. **Windows:** doble clic en `abrir.cmd`. **macOS o Linux:** `sh abrir.sh`.
3. La primera vez mide durante un minuto y después abre el navegador. Tus datos quedan en `~/.centro-claude`.
4. Queda un acceso directo **Centro Claude Code** en el escritorio (en macOS, en Aplicaciones) para las próximas veces.

Sin el plugin tenés el tablero completo: decisiones aplicables, buenas prácticas y el asistente, que también entrevista y recomienda. Lo que no tenés son los comandos `/centro:*` ni el aviso semanal. Para lo semanal, cualquier programador de tareas (o una tarea programada de Claude) puede correr `python plugins/centro/app/servidor.py --datos ~/.centro-claude --medir` y comparar el historial.

### Acceso directo en el escritorio

La primera vez que se abre el tablero (con el plugin o sin él) deja **Centro Claude Code** a mano: un `.lnk` en el escritorio de Windows, un `.desktop` en el escritorio y el menú de Linux, y en macOS una app en `~/Applications` (aparece en Launchpad y Spotlight; el escritorio de Mac está protegido y escribir ahí te pediría un permiso que no pediste). Usa el ícono de la app de escritorio de Claude si la tenés instalada; si no, uno propio. Si lo borrás, no vuelve a aparecer. Para recrearlo: `python plugins/centro/app/servidor.py --datos ~/.centro-claude --acceso` (con el plugin, la carpeta de datos es `~/.claude/plugins/data/centro-centro-claude`). `CENTRO_ACCESO=0` evita que se cree.

### Ventana propia

El tablero abre en su propia ventana, sin pestañas ni barra de direcciones, con el modo app de Edge o Chrome. Si no hay ninguno, abre en tu navegador. Mientras la ventana esté abierta, aunque esté minimizada o la PC se haya suspendido, el tablero no se apaga; se cierra solo media hora después de cerrarla. `CENTRO_VENTANA=0` lo abre en el navegador de siempre. En una pestaña común el navegador puede dormirla si queda mucho tiempo en segundo plano; si pasa, el tablero se apaga a la media hora y se vuelve a abrir con el acceso directo.

### Mientras Claude trabaja

Cuando un botón le pide algo a Claude (Arreglar, el plan en lote, revisar las prácticas), el panel muestra en vivo la etapa, cuánto lleva y lo último que hizo ("Leyendo la skill X", "Buscando … en la documentación"). Con **Cancelar**, o cerrando el panel, se corta en el momento y no cambia nada. Al **Aplicar** o **Deshacer** pasa lo mismo: ves cómo se aplica y se vuelve a medir, y al final cuánto cambió tu puntaje.

## Comandos

| Comando | Qué hace |
|---|---|
| `/centro:abrir` | Mide tu Claude Code y abre el tablero en el navegador |
| `/centro:entrevista` | Te entrevista y guarda tu perfil de trabajo |
| `/centro:recomendar` | Arma un plan de mejoras priorizado, con links oficiales, y te ayuda a aplicarlo o a crear skills, agentes y hooks a medida |

## Cómo funciona

La regla de diseño es **Claude propone y el tablero ejecuta**. Claude solo lee: arma el cambio exacto, con su fuente oficial. Lo aplica código determinístico, que valida antes de escribir, solo toca configuración de Claude Code, respalda y permite deshacer. El detalle, con diagramas de cada flujo, decisiones de diseño, seguridad y API local, está en [ARQUITECTURA.md](ARQUITECTURA.md).

| Archivo | Rol |
|---|---|
| `plugins/centro/app/recolectar.py` | Relevamiento de solo lectura. De `env` toma solo los nombres de las variables. No lee headers ni tokens de MCP, ni texto de hooks, ni conversaciones. |
| `plugins/centro/app/servidor.py` | Tablero local: escucha solo en `127.0.0.1` y pide un token por sesión. Llama a `claude -p` en solo lectura y valida sus planes, con reintento. Abre en su propia ventana (modo app de Edge o Chrome) y no se apaga mientras esa ventana esté abierta, aunque la PC se suspenda; se cierra solo media hora después de cerrarla. |
| `plugins/centro/app/arreglos.py` | Aplica los arreglos: valida el plan entero antes de escribir, solo toca configuración de Claude Code (CLAUDE.md, skills, agentes, comandos y permisos por clave), guarda respaldo, manda a la papelera en vez de borrar y deshace. |
| `plugins/centro/app/aplicar.py` | Decisiones rápidas: apaga o prende skills y plugins, y arregla encabezados, con respaldo. |
| `plugins/centro/app/aviso.py` | Hook de inicio de sesión: tarda milisegundos y nunca falla hacia afuera. |
| `plugins/centro/app/index.html` | El tablero, en un solo archivo y sin dependencias. `local.js` y `local2.js` lo conectan con el servidor local. |

**Por qué la documentación va por archivo y no por MCP.** Algunas empresas bloquean los servidores MCP propios por política. El plugin baja `https://code.claude.com/docs/llms-full.txt`, lo parte en una página por archivo y lo renueva cada 7 días. Así el asistente puede buscar y citar la fuente igual.

## Privacidad

- No sale nada de tu PC salvo lo que ya hace Claude Code con tu cuenta, cuando usás el asistente.
- No lee el contenido de tus conversaciones, los valores de variables de entorno, los tokens ni el código de tus proyectos.
- El asistente y el botón Arreglar corren `claude -p` solo con herramientas de lectura (`Read`, `Glob`, `Grep`) y con reglas deny sobre `settings.json`, `.claude.json`, `.env` y credenciales: Claude no puede editar, ejecutar comandos ni leer secretos. Los cambios los aplica el tablero (`arreglos.py`, `aplicar.py`), y solo cuando vos lo confirmás.
- `arreglos.py` rechaza cualquier archivo fuera de la configuración de Claude Code: código, `.env`, carpetas fuera de tu usuario, `settings.json` editado como texto o variables de entorno.
- Trata cada plan como entrada no confiable (Claude pudo leer una skill de terceros con instrucciones escondidas). En `settings.json` un arreglo solo **cierra**: agrega reglas `deny` o `ask`, quita `allow`, apaga plugins y skills. Lo único que puede abrir es un `allow` concreto de Bash o WebFetch, sin comodines, y en el plan en lote esos arreglos vienen sin tildar para que los revises. Nunca toca hooks, `env` ni prende plugins.
- Aplicar es todo o nada: si algo falla a mitad de camino (por ejemplo, un archivo abierto en otro programa), vuelve todo atrás.
- Los respaldos copian archivos enteros, `settings.json` incluido: quedan solo en tu PC, en la carpeta de datos, y se guardan los últimos 100.

## Deshacer

- **Arreglo con Claude:** botón Deshacer en el mismo cuadro o en "Arreglos hechos" (Decisiones), o los respaldos en `respaldos/arreglos/<id>/` (lo borrado está en `papelera/<id>/`). Si después de un arreglo cambiaste el mismo archivo, Deshacer no pisa tu cambio: te avisa y te dice dónde está el respaldo.
- **Decisión aplicada:** marcá la contraria y aplicá de nuevo, o restaurá `respaldos/settings-*.json` desde la carpeta de datos.
- **Encabezado arreglado:** queda un `SKILL.md.bak` al lado del `SKILL.md`.
- **Desinstalar:** `claude plugin uninstall centro@centro-claude`.

## Pruebas

```powershell
python pruebas/probar.py
```

Arma una carpeta de usuario ficticia (`pruebas/hogar_demo.py`) y prueba sobre ella la medición, el aviso semanal, los arreglos (aplicar, deshacer, vuelta atrás si algo falla y más de 30 casos prohibidos) y el reintento y el lote, con un Claude simulado. Nunca toca tu Claude Code real. GitHub Actions corre las mismas pruebas en cada push, en Windows (Python 3.9 y 3.13), Linux (3.10 y 3.13) y macOS (3.13). Además, en máquinas limpias de los tres sistemas, instala Claude Code desde cero e instala el Centro de las dos maneras: como plugin (marketplace, instalación y hook de inicio) y sin plugin (`abrir.cmd` / `abrir.sh`, hasta que el tablero responde y deja el acceso directo en el escritorio). Otro trabajo instala justo la versión mínima de Claude Code, la 2.1.162, y verifica que tenga todos los flags que usa el Centro. Las capturas de este README salen de esa misma carpeta de ejemplo.

## Limitaciones

- En Windows, el aviso semanal necesita Git Bash o PowerShell 7. Con Windows PowerShell 5.1 solo, el hook no corre (Claude Code puede mostrar un aviso de error del hook) y el resto funciona igual.
- El tablero está en castellano.
- No es un producto de Anthropic. Usa la documentación pública y los comandos de Claude Code.

## Licencia

MIT

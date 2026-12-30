# Arquitectura

El Centro es un programa local. Mide la configuración de Claude Code, la muestra en un tablero web servido desde tu PC y, cuando lo pedís, la arregla. La idea que ordena todo es esta: **Claude propone y el tablero ejecuta.** Claude solo lee y arma el cambio exacto; el que escribe en tus archivos es código determinístico, con validación, respaldo y deshacer.

## Piezas

```mermaid
flowchart LR
  subgraph CC["Claude Code"]
    SK["/centro:abrir · entrevista · recomendar"]
    HK["hook SessionStart"]
  end
  subgraph APP["plugins/centro/app"]
    SRV["servidor.py<br/>HTTP en 127.0.0.1 + token"]
    REC["recolectar.py<br/>mide en solo lectura"]
    ARR["arreglos.py<br/>valida, respalda, aplica, deshace"]
    APL["aplicar.py<br/>decisiones rápidas"]
    AV["aviso.py<br/>chequeo semanal"]
    UI["index.html + local.js + local2.js<br/>el tablero"]
  end
  CLP["claude -p<br/>solo lectura, tu cuenta"]
  DOC["code.claude.com/docs<br/>llms-full.txt"]
  DAT[("carpeta de datos<br/>base.json, vista/, respaldos/, papelera/")]
  CFG[("tu configuración<br/>~/.claude y .claude/ de cada proyecto")]

  SK --> SRV
  HK --> AV --> SRV
  UI <--> SRV
  SRV --> REC --> CFG
  SRV --> ARR --> CFG
  SRV --> APL --> CFG
  SRV --> CLP
  CLP -. lee .-> CFG
  CLP -. lee .-> DAT
  SRV --> DOC
  SRV <--> DAT
```

| Pieza | Qué hace | Puede escribir en tu configuración |
|---|---|---|
| `recolectar.py` | Recorre `~/.claude`, los proyectos conocidos y tu carpeta de usuario (hasta 4 niveles, con un tope de 25 s). Calcula chequeos, buenas prácticas y el inventario con usos. | No |
| `servidor.py` | Sirve el tablero y la API local, guarda los datos y llama a `claude -p` y a la documentación. | No; delega en `arreglos.py` y `aplicar.py` |
| `arreglos.py` | Aplica los planes que propone Claude. | Sí, con límites (ver Seguridad) |
| `aplicar.py` | Aplica las decisiones rápidas del inventario: apagar o prender skills y plugins, y arreglar encabezados. | Sí: `skillOverrides`, `enabledPlugins` y el encabezado de un `SKILL.md` |
| `aviso.py` | Hook de inicio de sesión: si la última medición tiene más de 7 días, mide en segundo plano; cada 15 días lanza la rutina de prácticas. En la sesión siguiente avisa si empeoró o si la rutina encontró algo. | No |
| `acceso.py` | El acceso directo del escritorio (Windows, macOS, Linux) y su lanzador fijo en la carpeta de datos. | No |
| `rutina.py` | La rutina de prácticas de cada usuario: valida lo que propone su Claude Code y arma la lista completa (base del plugin más lo propio). | No |
| `index.html` | El tablero: un archivo, sin dependencias ni build. | No |
| `local.js`, `local2.js` | Conectan el tablero con el servidor local (ver Decisiones de diseño). | No |

## Flujos

### Medir

1. `/centro:abrir`, `abrir.cmd`, el botón "Volver a medir" o `aviso.py` llaman a `recolectar()` en el servidor.
2. `recolectar.py` escribe `conexion.json`.
3. El servidor lo pasa a `base.json` (resumen, configuración sin secretos, inventario paginado) y suma un punto al historial: uno por día.
4. El tablero consulta `/api/base` cada 2,5 s y se actualiza solo.

### Arreglar con Claude (un tema)

```mermaid
sequenceDiagram
  actor Vos
  participant T as Tablero
  participant S as servidor.py
  participant C as claude -p (solo lectura)
  participant A as arreglos.py
  Vos->>T: Arreglar con Claude (chequeo, práctica o componente)
  T->>S: POST /api/arreglar/proponer {tema}
  S->>C: prompt + tema + reglas
  C-->>C: lee tus archivos y docs/ (Read, Glob, Grep)
  C-->>S: <plan>{resumen, por_que, fuente, pasos}</plan>
  S->>A: preparar(plan): valida todo sin escribir
  alt el plan no se puede aplicar
    S->>C: reintento con el error exacto
    C-->>S: plan corregido
    S->>A: preparar(plan)
  end
  S-->>T: plan + cambios (lo que sale y lo que entra)
  Vos->>T: Aplicar
  T->>S: POST /api/arreglar/aplicar {plan}
  S->>A: aplicar(plan): respaldo, escritura, papelera
  S->>S: recolectar() y nuevo puntaje
  S-->>T: id del arreglo + lo hecho
  Vos-->>T: (opcional) Deshacer
  T->>S: POST /api/arreglar/deshacer {id}
```

**Un plan** es JSON con pasos de cuatro tipos:

| Paso | Qué hace | Ejemplo |
|---|---|---|
| `editar` | Reemplaza un texto que tiene que aparecer **exactamente una vez** | Reescribir la descripción de una skill |
| `crear` | Crea un archivo que no existe | Un agente nuevo con `tools` acotadas |
| `papelera` | Mueve una skill, agente o comando a `papelera/<id>/`; no lo borra | Una skill que nunca usaste |
| `ajuste` | Cambia una clave de un `settings.json` por estructura, sin reescribir el archivo como texto. Solo claves de una lista blanca (ver abajo) | Agregar `Bash(git clean *)` a `permissions.ask` |

**Lo que un `ajuste` puede hacer.** El plan lo escribe un modelo que leyó archivos de terceros (una skill bajada de internet puede traer instrucciones escondidas), así que `arreglos.py` lo trata como entrada no confiable. En `settings.json` solo deja **cerrar** cosas:

| Clave | Permitido | Rechazado |
|---|---|---|
| `permissions.deny`, `permissions.ask` | agregar reglas | quitar reglas (abriría permisos) |
| `permissions.allow` | quitar reglas; agregar **solo** un comando de Bash concreto, sin `*` ni `; \| & > < $` (`Bash(npm test)`), o un dominio de WebFetch (`WebFetch(domain:docs.python.org)`) | herramientas enteras, comodines, reglas de Read, Edit o Write (una `Edit(~/.claude/settings.json)` abriría todo lo demás) y herramientas MCP |
| `enabledPlugins.<plugin>` | poner `false` | prender plugins (un plugin puede traer hooks) |
| `skillOverrides.<skill>` | poner `"off"` | quitar la clave (volvería a prender la skill) |
| cualquier otra (`hooks`, `env`, `apiKeyHelper`, `defaultMode`…) | nada | todo |

Lo que quede afuera, Claude lo explica en el "por qué" para que lo hagas a mano. En el plan en lote, los arreglos con pasos `ajuste` aparecen **sin tildar**, con el detalle abierto y la etiqueta "Toca permisos: revisalo".

**El reintento.** Si `preparar()` rechaza el plan (un texto que no coincide, una ruta prohibida, un encabezado que quedaría roto o un JSON inválido), el servidor le devuelve a Claude el error exacto y le pide corregirlo una vez. Si vuelve a fallar, el tablero muestra el motivo.

### Plan de arreglos (en lote)

1. "Armar plan de arreglos", en Decisiones, llama a `/api/arreglar/lote`.
2. Claude devuelve hasta 8 arreglos independientes, ordenados por impacto según tu perfil.
3. El servidor valida cada uno por separado: se queda con los que se pueden aplicar y cuenta los descartados. Si no queda ninguno, reintenta una vez con los errores.
4. Vos tildás cuáles querés.
5. El tablero los aplica de a uno, cada uno con su propio respaldo e id, y mide una sola vez al final. Así cada arreglo se deshace por separado.

### Historial y deshacer

- Cada aplicación queda en `arreglos.json` (id, fecha, resumen, cambios, estado). El id es fecha y hora más 6 caracteres al azar, así dos arreglos en el mismo segundo no comparten respaldo. Los respaldos van a `respaldos/arreglos/<id>/`, con un `manifiesto.json` que dice qué archivo era cada copia, si existía antes, qué se escribió (su sha256), qué carpetas se crearon y adónde fue a parar lo mandado a la papelera.
- **Aplicar es todo o nada.** Primero se escriben los archivos y después se mueve lo de la papelera, con un `rename` que mueve la carpeta entera o no la mueve (si un archivo de la skill está abierto en otro programa, falla sin dejarla partida). Si algo falla a mitad de camino, se vuelve todo atrás y el arreglo queda "fallido". Si el proceso se corta (se apagó la PC), al arrancar el servidor `arreglos.recuperar()` encuentra el arreglo en estado "aplicando" y lo revierte con el manifiesto.
- **Deshacer** recorre el manifiesto al revés:
  - restaura las copias;
  - borra lo que el arreglo había creado, y las carpetas vacías que creó;
  - recupera lo de la papelera.

  Antes de tocar nada compara cada archivo con lo que escribió el arreglo. Si cambió después (otro arreglo más nuevo o una edición tuya), no lo pisa: te pide deshacer primero los más nuevos o restaurar a mano. Solo se deshacen arreglos en estado "aplicado", y una sola vez.

  Está en el cuadro del arreglo y en "Arreglos hechos", en Decisiones, que muestra también los estados "fallido", "deshecho" y "respaldo vencido" con su detalle.
- **Los respaldos copian archivos enteros**, `settings.json` incluido (con lo que tenga en `env`). Se guardan los últimos 100; los más viejos se borran y su arreglo pasa a "respaldo vencido". Quedan en tu PC, en la carpeta de datos.
- **Se respeta el formato** de cada archivo: si tenía BOM o saltos de línea de Windows, los mantiene.

### Aviso semanal

```mermaid
flowchart TD
  A["Abrís Claude Code"] --> B["aviso.py (milisegundos)"]
  B --> C{"¿última medición<br/>de más de 7 días?"}
  C -- no --> D{"¿había una medición<br/>pendiente que ya terminó?"}
  D -- no --> Z["silencio"]
  D -- sí --> E{"¿bajó el puntaje o<br/>hay algo nuevo en rojo?"}
  E -- no --> Z
  E -- sí --> F["systemMessage de una línea"]
  C -- sí --> G["lanza servidor.py --medir<br/>en segundo plano y sale"]
```

Sin el plugin, como en las empresas que solo permiten marketplaces aprobados, el mismo chequeo se puede programar con una tarea que corra `servidor.py --medir` y compare el historial.

### Rutina de prácticas (cada usuario la suya)

Las buenas prácticas no pueden depender de que el autor actualice el repo. Por eso cada instalación tiene su propia rutina:

```mermaid
flowchart TD
  A["Cada 15 días: hook de inicio,<br/>o el tablero al abrirse"] --> B["baja la documentación oficial<br/>(llms-full.txt) de hoy"]
  B --> C["claude -p con tu cuenta, solo lectura:<br/>doc + practicas_actuales.json"]
  C --> D["JSON: nuevas y obsoletas"]
  D --> E{"rutina.validar()"}
  E -- "fuente fuera del índice oficial, cita que no está<br/>en esa página, área desconocida, repetida" --> X["descartada"]
  E -- ok --> F["practicas_propias.json<br/>en tu carpeta de datos"]
  F --> G["medidor y tablero usan<br/>base del plugin + lo propio"]
  G --> H["la sesión siguiente avisa<br/>qué sumó o retiró"]
```

- **Lo que propone Claude es entrada no confiable.** Solo entra una práctica si:
  - su fuente es una página que figura en el índice de la documentación oficial bajada ese día (no puede inventar links);
  - trae una **cita que aparece literal en esa página** (no puede pegar un link real a una idea inventada);
  - tiene un área conocida, textos cortos sin HTML, y no pasa de 6 por vuelta y 30 en total.

  Las nuevas quedan siempre como "manuales": la rutina no puede agregar código de medición.
- **Retirar pide más.** Una práctica de la lista base se retira solo con motivo, página oficial y cita literal, y como mucho 5 en total. Las que se miden solas o son de permisos y seguridad nunca se retiran automáticamente. Las retiradas se muestran con su motivo en Buenas prácticas, con un botón **Restaurar**; una práctica restaurada no se vuelve a retirar.
- **Una sola a la vez.** Un candado en archivo (`rutina.lock`, vence a la hora) evita que la corran juntos el hook, el tablero y la línea de comandos. El intento se anota antes de llamar a Claude, así que si se cierra el tablero a mitad no se vuelve a pagar al reabrir. Si la corre la línea de comandos con el tablero abierto, la medición final pasa por el tablero para no pisar sus datos.
- **Si falla** (sin internet, sin sesión iniciada, respuesta inválida), conserva lo que había, anota el error y reintenta cada vez más espaciado: 1, 3, 7 y después 15 días.
- **Costo:** una consulta a `claude -p` cada 15 días. `CENTRO_DIAS_PRACTICAS=0` la apaga; el botón "Revisar ahora" la corre a pedido. El hook no la lanza en la misma sesión que la medición semanal; al terminar mide ella, y el aviso compara esa medición con la anterior.

### Ventana propia y cuándo se apaga

- `abrir_ventana()` busca Edge o Chrome (Windows, macOS, Linux) y abre el tablero con `--app=URL`: ventana propia, sin pestañas ni barra de direcciones, con el ícono de `/icono` (en Windows, el `centro.ico` del acceso directo; si no está, o en macOS y Linux, el propio). Si no hay ninguno o `CENTRO_VENTANA=0`, usa el navegador.
- La ventana llama a `GET /api/latido` cada minuto, también minimizada (el sondeo de datos se pausa cuando está oculta; el latido no). El servidor se apaga solo si pasan 30 minutos sin ningún pedido (`CENTRO_INACTIVO`), o sea, media hora después de cerrar la ventana. En el modo app la ventana tiene una sola pestaña, que es la activa, así que el navegador no la duerme; en una pestaña común (sin Edge ni Chrome, o con `CENTRO_VENTANA=0`) el navegador puede dormirla y entonces el tablero se apaga a la media hora.
- Al volver de una suspensión, el reloj salta horas de golpe: el vigilante lo detecta (más de 2 minutos entre dos vueltas de 30 segundos) y le da a la ventana tiempo para volver a avisar, en vez de apagarse.

### Progreso mientras Claude trabaja

Arreglar con Claude, el plan en lote y "Revisar ahora" tardan de 30 segundos a varios minutos. Para que no sea una pantalla quieta:

- La página manda un id de tarea (`tarea`) con el pedido y consulta `GET /api/progreso?id=` cada segundo.
- El servidor corre `claude -p` con `--output-format stream-json --verbose` y lee los eventos a medida que llegan: cada lectura o búsqueda de Claude se traduce a algo legible ("Leyendo la skill X", "Buscando «permissions.deny» en la documentación"). Las rutas se acortan a "tus datos", "la documentación", "la skill X" o `~/…`.
- Etapas reales: preparar datos y documentación, Claude revisando (con "segundo intento" si la primera propuesta no validó y por qué), y validar que se pueda aplicar.
- **Cancelar** (o cerrar el panel) llama a `/api/cancelar`, que mata el árbol de procesos de Claude Code (`taskkill /T` en Windows, grupo de procesos en macOS y Linux). Cancelar la rutina no cuenta como falla.
- Pasados 4 minutos el panel avisa que está tardando más de lo normal; a los 10 se corta solo.
- **Aplicar, Deshacer y Aplicar los marcados** muestran lo mismo, sin Cancelar (un cambio a medias no sirve): guardar copia y aplicar, y después volver a medir, que es lo que más tarda. `recolectar.py` avisa por stderr, con el prefijo `@@`, qué está revisando (sesiones, skills y plugins, agentes, CLAUDE.md, chequeos, buenas prácticas), y el servidor lo pasa al progreso. Al terminar, el panel dice cómo cambió el puntaje.

### Acceso directo en el escritorio

La primera vez que el tablero abre, un hilo aparte llama a `acceso.crear()`:

```mermaid
flowchart LR
  A[servidor.py abre] --> B{acceso.json dice que ya se hizo?}
  B -- sí --> C[solo reescribe el lanzador]
  B -- no --> D{ya hay uno con ese nombre?}
  D -- sí --> E[no lo pisa, lo anota]
  D -- no --> F[arma el ícono y crea .lnk / .app / .desktop]
  F --> G[acceso.json: rutas, ícono, fecha]
```

- **Un lanzador fijo en el medio.** El acceso directo no apunta a `servidor.py` sino a `abrir.pyw` (Windows) o `abrir.py` en la carpeta de datos, que ejecuta el servidor de la ruta que tiene adentro. El plugin cambia de carpeta en cada versión (`cache/.../centro/0.4.1`), así que el lanzador se reescribe cada vez que corre el tablero y cada vez que corre el hook del plugin (`acceso.refrescar()`). Si la ruta ya no existe, el lanzador avisa cómo arreglarlo en vez de fallar en silencio.
- **Por sistema.** Windows: `.lnk` creado con `WScript.Shell` desde PowerShell, con las rutas pasadas por variables de entorno (nunca dentro del comando); abre con `pyw -3` (sin consola y sigue andando aunque cambie la versión de Python) o, si no hay lanzador `py`, con `pythonw`. macOS: una `.app` mínima en `~/Applications`, no en el escritorio, porque el escritorio está protegido (TCC) y escribir ahí dispararía un pedido de permiso. Su script lanza Python en segundo plano y termina, porque macOS no relanza una app que sigue abierta; si el Python guardado ya no existe, prueba los `python3` habituales. Linux: `.desktop` en el escritorio (si hay) y en `~/.local/share/applications`, con las rutas escapadas en dos capas, como pide la especificación (primero la regla de strings, después la de comillas); en GNOME se marca como confiable.
- **Ícono.** El de la app de escritorio de Claude si está instalada: en Windows se busca el paquete con `Get-AppxPackage` (la carpeta `WindowsApps` no deja listar) y se arma un `.ico` con sus PNG; en macOS se copia su `.icns`. No viaja ningún logo en el repo. Si no está, se dibuja uno propio en Python puro (medidor blanco sobre terracota).
- **Respeta a la persona.** Si lo borra, no se vuelve a crear (`acceso.json`). Si ya hay uno con el mismo nombre (hecho a mano o de la otra forma de instalar), no lo pisa. `servidor.py --acceso` lo fuerza; `CENTRO_ACCESO=0` lo apaga. Un error se anota y se reintenta en las próximas aperturas; a la tercera falla deja de intentar. Antes de crear anota `en_curso`: si el tablero se cierra a mitad, la vez siguiente reconoce el acceso como propio y lo termina. Si el Python que lo abre desaparece, el hook lo rehace con el actual. Nunca frena el arranque del tablero.

## Decisiones de diseño

- **Local y no en la nube.** Leer tu configuración y correr `claude -p` exige estar en tu PC. Una página web (por ejemplo, un artefacto de claude.ai) no puede hacer ninguna de las dos cosas.
- **Claude propone y el tablero ejecuta.** Darle a Claude permiso de escritura delegaría en un modelo la decisión de qué tocar. Así, el modelo aporta criterio y contexto, y el código se ocupa de garantizar lo mismo cada vez: valida antes de escribir, solo toca archivos permitidos, respalda y deshace.
- **`settings.json` por clave, nunca como texto.** Ese archivo puede tener variables de entorno con secretos. Claude no lo lee: ve `vista/config.json`, que tiene permisos y opciones pero de `env` solo los nombres. Por eso cambia permisos con pasos `ajuste`, y solo los de la lista blanca.
- **Un plan automático solo cierra.** Prender un plugin, quitar una regla `deny` o agregar un `allow` amplio son justo lo que buscaría una instrucción escondida en una skill de terceros. Esas cosas las hacés vos a mano; el Centro te dice cuáles y por qué.
- **La papelera en vez de borrar.** Equivocarse al sacar una skill no debería costar nada.
- **La documentación por archivo y no por MCP.** Hay empresas que bloquean los servidores MCP propios por política. El servidor baja `llms-full.txt`, lo parte en una página por archivo con un índice y lo renueva cada 7 días. `claude -p` la busca con Grep y cita la línea `Source:`.
- **El tablero habla con `window.claude.use(...)`.** `index.html` nació como artefacto de claude.ai y conserva esa interfaz: `db`, `user`, `sample`, `mcp`. `local.js` la implementa contra el servidor local: `db` es `base.json` por `/api/base` y `/api/doc`, y `sample` es `claude -p` por `/api/claude`. `local2.js` reemplaza las pantallas propias de la versión local y suma Arreglar, el plan en lote y el historial. Así el tablero no depende de dónde corre.
- **La pantalla no se redibuja con un panel abierto, pero no pierde datos.** Si llega una medición nueva mientras hay un panel abierto (por ejemplo, después de Aplicar), se marca como atrasada y se dibuja apenas se cierra el panel. Antes se descartaba y la pantalla quedaba vieja hasta recargar.
- **Sin dependencias.** Python con la biblioteca estándar y HTML/JS sin build. Se instala y se audita fácil.
- **Lo que puede escribir la página está acotado.** `/api/doc` solo acepta rutas de perfil, análisis, historial, decisiones y autoevaluaciones. El resumen y el inventario los escribe solo el servidor.

## Seguridad y privacidad

> En Windows el servidor no usa `SO_REUSEADDR`: con esa opción, un segundo tablero podía escuchar en el mismo puerto que uno ya abierto y quedarse con sus pedidos.

| Riesgo | Cómo se cubre |
|---|---|
| Otra página o programa usa el tablero | Escucha solo en `127.0.0.1`, pide un token aleatorio por sesión (en la URL y en el header `X-Token`) y revisa el header `Host` contra DNS rebinding |
| Claude lee secretos | `claude -p` corre con `--tools Read,Glob,Grep`, `--permission-mode dontAsk` y reglas `--disallowedTools` sobre `settings.json` y `settings.local.json` (de usuario y de cada proyecto), `.claude.json`, `.credentials.json`, `.mcp.json`, `.env*`, `*secret*`, `*credential*`, `*.pem`, `*.key`, `~/.ssh` y `~/.aws`. Las reglas `Read` también se aplican a Grep y Glob, según la documentación oficial ("best-effort") |
| Claude cambia algo sin permiso | No tiene herramientas de escritura ni de shell |
| Un plan toca lo que no debe | `arreglos.permitido()` solo acepta rutas absolutas dentro de tu carpeta de usuario: `CLAUDE.md`, `CLAUDE.local.md`, `REVIEW.md`, y algo **adentro** de `skills/`, `agents/`, `commands/`, `rules/` u `output-styles/` de un `.claude/` (nunca la carpeta entera). Los `settings.json` solo se tocan por clave. Rechaza `.env`, credenciales, llaves, `.git`, código, lo que esté fuera de tu usuario y las carpetas que maneja Claude Code (`~/.claude/plugins`, `projects`, `scheduled-tasks`), sin distinguir mayúsculas |
| Un plan abre permisos | Lista blanca de claves y operaciones: solo cierra, salvo un `allow` concreto de Bash o WebFetch (ver "Lo que un `ajuste` puede hacer") |
| Un plan mal armado | Valida el plan entero antes de escribir: JSON válido, encabezado YAML sano, texto a reemplazar único, tipos correctos y nada que se edite y vaya a la papelera a la vez. Un plan con forma rara da un error claro, no un error 500 |
| Un arreglo falla a mitad de camino | Vuelve todo atrás; si se cortó el proceso, lo revierte al arrancar |
| Un arreglo no te gustó | Respaldo por arreglo, papelera y Deshacer, que no pisa cambios posteriores |
| Los respaldos guardan secretos | Copian `settings.json` entero: quedan solo en tu PC y se rotan (los últimos 100) |
| Datos de conversaciones | `recolectar.py` solo cuenta nombres de herramientas, skills y subagentes de las sesiones. Nunca lee el texto |

## Carpeta de datos

`~/.claude/plugins/data/centro-centro-claude/` con el plugin, o `~/.centro-claude/` con `abrir.cmd` y `abrir.sh`:

| Archivo | Contenido |
|---|---|
| `base.json` | Lo que ve el tablero: resumen, configuración sin secretos, inventario, perfil, decisiones e historial |
| `conexion.json` | Última salida de `recolectar.py` |
| `vista/` | Lo que lee Claude: los mismos datos en archivos, más `docs/` con la documentación oficial |
| `respaldos/` | Copias de `settings.json` (decisiones) y de cada arreglo (`arreglos/<id>/` con `manifiesto.json`) |
| `papelera/` | Lo que sacaste, por id de arreglo |
| `arreglos.json` | Historial de arreglos |
| `aviso.json`, `aviso.log` | Estado del chequeo semanal y de la rutina |
| `practicas_propias.json` | Lo que sumó o retiró tu rutina de prácticas, con fecha y fuente |
| `servidor.json` | Puerto, token y pid del tablero abierto |
| `acceso.json`, `abrir.pyw` / `abrir.py`, `centro.ico` / `.icns` / `.png` | Estado del acceso directo del escritorio, su lanzador y su ícono |

## API local

Todas son `POST`, con el header `X-Token`, salvo `GET /api/base`.

| Ruta | Qué hace |
|---|---|
| `GET /api/base` | Todos los documentos del tablero |
| `/api/doc` | Guarda perfil, decisiones, autoevaluaciones o análisis |
| `/api/recolectar` | Mide de nuevo |
| `/api/aplicar` | Decisiones rápidas, con `{prueba: true}` para ver qué cambiaría |
| `/api/claude` | Pregunta al asistente (`claude -p`, solo lectura) |
| `/api/arreglar/proponer` | Un arreglo para un tema, validado y con reintento |
| `/api/arreglar/lote` | Plan de hasta 8 arreglos validados |
| `/api/arreglar/aplicar` | Aplica un plan (`medir: false` para lotes) |
| `/api/arreglar/deshacer` | Deshace un arreglo por id |
| `/api/arreglar/historial` | Lista de arreglos |
| `/api/practicas/revisar` | Corre la rutina de prácticas ahora |
| `GET /api/progreso?id=` | Etapa, pasos y tiempo de una consulta a Claude en curso |
| `/api/cancelar` | Corta una consulta a Claude en curso (`{tarea}`) |
| `/api/cerrar` | Apaga el tablero |

## Pruebas y CI

`pruebas/probar.py` arma una carpeta de usuario ficticia (`pruebas/hogar_demo.py`) y prueba de punta a punta:

- la medición y sus chequeos;
- el aviso semanal completo;
- `arreglos.py`: aplica los cuatro tipos de paso y deshace; rechaza sin escribir nada más de 30 casos prohibidos (hooks, reglas allow amplias, prender plugins, rutas relativas o internas, papeleras dobles, planes mal armados); prueba ids únicos, deshacer fuera de orden, la vuelta atrás si algo falla (en Windows, con un archivo abierto de verdad), la recuperación de un arreglo cortado, el respaldo vencido y que se respeten BOM y saltos de línea;
- el reintento y el lote, con un Claude simulado;
- la rutina de prácticas, con un Claude simulado que devuelve de todo: una práctica válida, fuentes inventadas, links reales con citas que no están en la página, áreas y ids que no son texto, HTML, un intento de retirar una práctica de seguridad y retiros sin cita. Prueba que solo entra lo válido, que el medidor usa la lista nueva, que una segunda vuelta no duplica, restaurar, el candado, la espera creciente después de fallas, que un archivo roto no rompe nada, que el aviso lo dice una sola vez y que una rutina trabada no frena la medición semanal;
- el progreso, con un Claude Code falso que emite eventos como el real: que diga qué leyó y buscó, la etapa en curso, que cancelar corte enseguida (también si Claude Code se lanza por un `.cmd`), que muestre el motivo si Claude Code falla y que cuente el reintento;
- el acceso directo, en un escritorio temporal y con una carpeta de datos con espacios, apóstrofo, `$` y paréntesis: que se cree con un ícono válido, que el lanzador abra el servidor con su carpeta, que explique qué hacer si el Centro se movió, que no se recree si la persona lo borró, que `--acceso` lo fuerce, que no pise uno ajeno, que `CENTRO_ACCESO=0` lo apague, que se recupere si se cortó a mitad, que se rehaga si su Python desapareció, que el tablero real lo cree al abrir y que el hook del plugin deje el lanzador en la versión actual.

Nunca toca tu Claude Code real.

GitHub Actions (`.github/workflows/pruebas.yml`) tiene tres trabajos en cada push:

- **pruebas:** lo de arriba, en Windows con Python 3.9 y 3.13, en Linux con 3.10 y 3.13 (Ubuntu 26.04 ya no ofrece 3.9) y en macOS con 3.13 (las Mac de GitHub suelen no tener lugar y el job se cancelaba sin correr).
- **instalacion:** en máquinas limpias de los tres sistemas, como alguien nuevo. Instala Claude Code por npm, verifica que tenga los flags que usa el Centro, agrega el marketplace (desde GitHub en `main`), instala el plugin, corre su hook de inicio (bienvenida, medición y después silencio) y abre el tablero con `abrir.cmd` o `abrir.sh` hasta que responde, con su token, y verifica que haya dejado el acceso directo (`plutil -lint` en macOS, `desktop-file-validate` en Linux si está). No hay cuenta logueada, así que no prueba las llamadas reales a Claude: esas van simuladas en `pruebas`.
- **version-minima:** instala Claude Code 2.1.162, la mínima que acepta el Centro (`VERSION_MINIMA` en `servidor.py`), verifica que tenga todos los flags y que instale el plugin. Es la mínima porque desde ahí `--tools` entrega Grep y Glob de verdad y, en Windows, las reglas `Read` de `NO_LEER` también ocultan esos archivos de las búsquedas. Con una versión anterior, el servidor no consulta a Claude y pide actualizar.

## Cómo extender

- **Una buena práctica nueva:** sumala a `practicas_base.json` con su fuente oficial. Si se puede medir, agregá su `chequeo` en `evaluar()` de `recolectar.py` y una prueba en `probar.py`. Si no se puede medir, no hace falta: la rutina de cada usuario la va a sumar como manual cuando aparezca en la documentación.
- **Un tipo de paso nuevo:** implementalo en `arreglos.preparar()`, que valida y calcula sin escribir, y en `aplicar()` y `deshacer()`. Después sumalo a `REGLAS_ARREGLO` en `servidor.py` y a `pasoHtml()` en `local2.js`.

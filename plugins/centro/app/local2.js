// Versión local: pantallas que cambian respecto del artefacto (medir, aplicar, cómo funciona).
let ocupadoLocal = '', salidaAplicar = '', pruebaHecha = false;
const accionLocal = async (nombre, fn) => {
  if (ocupadoLocal) return;
  ocupadoLocal = nombre; render();
  try { await fn(); } catch (e) { flash(e.code === 'token' ? 'Se perdió la conexión con el tablero: volvé a abrirlo con /centro:abrir.' : 'Falló: ' + e.message); }
  ocupadoLocal = ''; render();
};
document.addEventListener('click', e => {
  const b = e.target.closest('[data-action]'); if (!b) return;
  const a = b.dataset.action;
  if (a === 'medir') accionLocal('medir', async () => { await centroApi('/api/recolectar', {}); flash('Listo: tu Claude Code se midió de nuevo.'); });
  if (a === 'aplicarPrueba') accionLocal('prueba', async () => { salidaAplicar = (await centroApi('/api/aplicar', { prueba: true })).salida; pruebaHecha = true; });
  if (a === 'aplicarYa') accionLocal('aplicar', async () => { salidaAplicar = (await centroApi('/api/aplicar', { prueba: false })).salida; pruebaHecha = false; flash('Decisiones aplicadas. Hay copia de respaldo de tus settings.'); });
  if (a === 'cerrarTablero') centroApi('/api/cerrar', {}).finally(() => { document.body.innerHTML = '<p style="padding:2rem;font:16px system-ui">Tablero cerrado. Abrilo de nuevo con <b>/centro:abrir</b> en Claude Code.</p>'; });
}, true);

const cargando = n => ocupadoLocal === n ? ' (trabajando…)' : '';

conectar = function () {
  return `<section class="panel padded stack doc"><h2>${D ? 'Tus datos' : 'Midiendo tu Claude Code'}</h2>
<p>Este tablero corre en tu PC. Lee tu configuración de Claude Code (solo lectura) y guarda todo en la carpeta de datos del plugin. Nada sale de tu PC, salvo lo que el asistente le manda a Claude con tu cuenta.</p>
${estadoCarga === 'error' ? '<div class="note">Se perdió la conexión con el servidor local. Volvé a abrir el tablero con <b>/centro:abrir</b> en Claude Code.</div>' : ''}
<div class="row wrap">${btn('refresh', 'Volver a medir' + cargando('medir'), 'medir', '', 'primary')}${D ? `<small>Última medición: ${E(date(D.generado))}</small>` : '<small>Si es la primera vez, tocá "Volver a medir". Tarda menos de un minuto.</small>'}</div></section>
<div class="split">${sec2('Qué lee (solo lectura)', ['Tus settings: permisos, modo, modelo, plugins prendidos y la lista de hooks. De las variables de entorno, solo los nombres.', 'Tus skills, agentes, comandos y plugins: nombre, descripción, largo y si el encabezado está roto.', 'Cada CLAUDE.md: global, de cada proyecto donde usaste Claude Code y los que haya en tu carpeta de usuario (hasta 4 niveles).', 'Tus últimas 50 sesiones: solo nombres de herramientas, skills y subagentes usados, y horas activas.'])}
${sec2('Qué NO lee', ['El contenido de tus conversaciones.', 'Valores de variables de entorno, tokens, headers o claves de servidores MCP.', 'Tus documentos, código o archivos de trabajo.', 'No cambia nada al medir: aplicar decisiones es otro paso, que hacés vos desde Decisiones.'])}</div>
<section class="panel padded stack doc"><h2>Cerrar</h2><p>El tablero se apaga solo después de 3 horas sin uso. Para cerrarlo ya:</p><div>${btn('x', 'Cerrar tablero', 'cerrarTablero')}</div></section>`;
};

decisions = function () {
  const list = [...dec].filter(([id, d]) => d.decision && (!queue || (queue === 'done') === !!d.aplicado));
  const pend = [...dec.values()].filter(d => d.decision && (!d.aplicado || d.decision_aplicada !== d.decision)).length;
  const panel = pend || salidaAplicar ? `<section class="panel padded stack"><div class="between wrap"><h2>${pend ? pend + ' decisiones por aplicar' : 'Resultado'}</h2><div class="row wrap">
${pend ? btn('spark', 'Ver qué cambiaría' + cargando('prueba'), 'aplicarPrueba', '', pruebaHecha ? '' : 'primary') : ''}${pend && pruebaHecha ? btn('save', 'Aplicar ahora' + cargando('aplicar'), 'aplicarYa', '', 'primary') : ''}</div></div>
<p>Primero mirás qué cambiaría (no toca nada). Si está bien, lo aplicás: cambia <code>~/.claude/settings.json</code> (skills y plugins prendidos o apagados) y arregla encabezados rotos, siempre con copia de respaldo. Después vuelve a medir solo.</p>
${salidaAplicar ? `<pre class="small" style="white-space:pre-wrap">${E(salidaAplicar)}</pre>` : ''}</section>` : '';
  return panel + `<section class="panel"><div class="ph">${tabs({ '': 'Todas', todo: 'Pendientes', done: 'Aplicadas' }, queue, 'queue')}${link('Abrir inventario', 'go', 'inventory')}</div>${list.map(([id, d]) => `<button class="entry" ${A('component', id)}><div class="between wrap"><b>${E(d.nombre)}</b>${pill(d.decision)}</div><p>${date(d.fecha)} · ${d.aplicado ? 'Aplicada el ' + E(d.aplicado) : 'Pendiente de aplicar'}</p></button>`).join('') || empty('No hay decisiones en esta vista.')}</section>`;
};

avisoDocs = function () {
  return docsOk === false ? `<div class="note">No pude consultar la documentación oficial (<code>${DOCS_URL}</code>). Revisá tu conexión a internet; el asistente igual responde, marcando lo que no pudo verificar.</div>` : '';
};

about = function () {
  return `<section class="panel padded stack doc"><h2>En una línea</h2><p>Este tablero mide la salud de tu Claude Code contra las buenas prácticas oficiales de Anthropic, lo ordena según tu trabajo y te deja decidir y aplicar cambios. Corre en tu PC como plugin de Claude Code. Nada cambia sin que vos lo apliques.</p></section>
<div class="split">
${sec2('Qué podés hacer', [
    '<b>Resumen, Actividad, Evolución:</b> puntaje de salud (12 chequeos ponderados), uso por segmento y su historia.',
    '<b>Inventario:</b> cada skill, plugin, agente, conector y CLAUDE.md con su uso, tokens estimados, problemas y una recomendación. Filtrás, exportás a CSV y decidís.',
    '<b>Decisiones:</b> mirás qué cambiaría y lo aplicás con un botón, con copia de respaldo.',
    '<b>Buenas prácticas:</b> 25 prácticas de la documentación oficial cruzadas con tu configuración, con su link.',
    '<b>Asistente:</b> te entrevista para armar tu perfil, analiza tu configuración y responde preguntas con la documentación oficial. Usa tu Claude Code y tu cuenta.',
    '<b>En Claude Code:</b> <code>/centro:abrir</code> abre este tablero, <code>/centro:entrevista</code> hace la entrevista en la conversación y <code>/centro:recomendar</code> te arma el plan de mejoras y te ayuda a aplicarlo.'])}
${sec2('De dónde salen los datos', [
    '<b>Un script de solo lectura</b> del plugin lee settings (de env solo nombres), skills, agentes, comandos, plugins, cada CLAUDE.md y, de tus últimas 50 sesiones, solo los nombres de herramientas usadas y las horas activas.',
    '<b>No lee</b> el contenido de tus conversaciones, valores de variables de entorno, tokens, headers de MCP, tus documentos ni tu código.',
    '<b>La documentación oficial</b> se consulta en vivo en el servidor oficial de Anthropic (<a href="https://code.claude.com/docs" target="_blank" rel="noopener noreferrer">code.claude.com/docs</a>). El plugin lo trae conectado.'])}
</div>
<div class="split">
${sec2('Qué guarda y dónde', [
    '<b>En la carpeta de datos del plugin</b> (<code>~/.claude/plugins/data/centro-…</code>): la base del tablero (medición, inventario, decisiones, perfil, historial) y las copias de respaldo de tus settings.',
    '<b>En este navegador:</b> tema, filtros y las conversaciones del asistente.'])}
${sec2('Límites', [
    '<b>Es una foto:</b> si cambiás algo a mano, tocá "Volver a medir".',
    '<b>No ve</b> la configuración administrada por tu empresa ni la puede cambiar.',
    '<b>El asistente</b> tarda unos segundos por respuesta: cada consulta corre Claude Code en modo no interactivo, solo con lectura de tus datos y la documentación.',
    '<b>Lo que va a Claude:</b> cuando usás el asistente, los datos que consulta viajan a Claude con tu cuenta, como en cualquier sesión.'])}
</div>
<section class="panel padded stack doc"><h2>Cómo deshacer</h2><ul><li>Una decisión no aplicada: abrí el componente y tocá "Quitar decisión".</li><li>Una aplicada: marcá la contraria (por ejemplo, Mantener) y aplicá de nuevo, o restaurá la copia de <code>respaldos/</code> en la carpeta de datos.</li><li>Un encabezado arreglado: <code>SKILL.md.bak</code> está al lado del <code>SKILL.md</code>.</li><li>Todo el plugin: <code>/plugin</code> → desinstalar. Tus settings quedan como estén.</li></ul></section>`;
};

render();

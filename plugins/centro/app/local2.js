// Versión local: pantallas que cambian respecto del artefacto (medir, aplicar, cómo funciona).
let ocupadoLocal = '', salidaAplicar = '', pruebaHecha = false;
const accionLocal = async (nombre, fn) => {
  if (ocupadoLocal) return;
  ocupadoLocal = nombre; render();
  try { await fn(); } catch (e) { flash(e.code === 'token' ? 'Se perdió la conexión con el tablero: volvé a abrirlo con el acceso directo Centro Claude Code o con /centro:abrir.' : 'Falló: ' + e.message); }
  ocupadoLocal = ''; render();
};
document.addEventListener('click', e => {
  const b = e.target.closest('[data-action]'); if (!b) return;
  const a = b.dataset.action;
  if (a === 'medir') accionLocal('medir', async () => { await centroApi('/api/recolectar', {}); flash('Listo: tu Claude Code se midió de nuevo.'); });
  if (a === 'aplicarPrueba') accionLocal('prueba', async () => { salidaAplicar = (await centroApi('/api/aplicar', { prueba: true })).salida; pruebaHecha = true; });
  if (a === 'aplicarYa') accionLocal('aplicar', async () => { salidaAplicar = (await centroApi('/api/aplicar', { prueba: false })).salida; pruebaHecha = false; flash('Decisiones aplicadas. Hay copia de respaldo de tus settings.'); });
  if (a === 'cerrarTablero') centroApi('/api/cerrar', {}).finally(() => { document.body.innerHTML = '<p style="padding:2rem;font:16px system-ui">Tablero cerrado. Abrilo de nuevo con el acceso directo <b>Centro Claude Code</b> o con <b>/centro:abrir</b> en Claude Code.</p>'; });
}, true);

const cargando = n => ocupadoLocal === n ? ' (trabajando…)' : '';

// ---------- progreso de lo que hace Claude (etapas reales del servidor, lo último que leyó y cancelar) ----------
document.head.insertAdjacentHTML('beforeend', `<style>
.etapas{list-style:none;margin:0;padding:0;display:grid;gap:8px}.etapas li{display:flex;gap:10px;align-items:center;color:var(--muted)}
.etapas li.lista{color:var(--fg)}.etapas li.actual{color:var(--fg);font-weight:600}.etapas .marca{width:16px;text-align:center;flex:none}
.giro{width:14px;height:14px;border:2px solid currentColor;border-right-color:transparent;border-radius:50%;display:inline-block;animation:giro .8s linear infinite}
@keyframes giro{to{transform:rotate(360deg)}}@media (prefers-reduced-motion:reduce){.giro{animation:none;border-right-color:currentColor;opacity:.6}}
.ultimos{margin:6px 0 0;padding-left:18px}.ultimos li{color:var(--muted)}.ultimos li:last-child{color:var(--fg)}
.reloj{font-variant-numeric:tabular-nums;color:var(--muted)}</style>`);
const ETAPAS = {
  arreglo: [['preparando', 'Preparar tus datos y la documentación oficial'], ['claude', 'Claude revisa tus archivos y la documentación'], ['validando', 'Comprobar que el cambio se pueda aplicar tal cual']],
  lote: [['preparando', 'Preparar tus datos, tu perfil y la documentación oficial'], ['claude', 'Claude revisa toda tu configuración'], ['validando', 'Comprobar que cada arreglo se pueda aplicar tal cual']],
  aplicar: [['aplicando', 'Guardar copia y aplicar los cambios'], ['midiendo', 'Volver a medir tu Claude Code']],
  deshacer: [['aplicando', 'Volver los archivos a como estaban'], ['midiendo', 'Volver a medir tu Claude Code']],
  lote_aplicar: [['aplicando', 'Aplicar los arreglos marcados'], ['midiendo', 'Volver a medir tu Claude Code']],
  rutina: [['preparando', 'Bajar la documentación oficial'], ['claude', 'Claude la compara con tu lista de prácticas'], ['validando', 'Verificar cada propuesta contra la documentación'], ['midiendo', 'Volver a medir con la lista nueva']]
};
const nuevaTarea = () => 't' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
const mmss = s => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
let seguido = null;  // {x, etapas, timer}: la consulta que muestra el panel abierto
function progresoHtml(x, etapas, nota, cancelable = true) {
  const s = Math.max(0, Math.round((Date.now() - x.inicio) / 1000));
  const pr = x.pr || { etapa: 'preparando', pasos: [], intento: 1, de: 1 };
  const i = Math.max(0, etapas.findIndex(e => e[0] === pr.etapa));
  const lista = etapas.map(([k, t], j) => `<li class="${j < i ? 'lista' : j === i ? 'actual' : ''}"><span class="marca">${j < i ? '✓' : j === i ? '<span class="giro" aria-hidden="true"></span>' : '○'}</span>${E(t)}${k === 'claude' && j <= i && pr.intento > 1 ? ' (segundo intento)' : ''}</li>`).join('');
  const pasos = [...(x.previos || []), ...(pr.pasos || [])].filter(p => !/^(Preparando|Claude empezó)/.test(p)).slice(-5);
  return `<div id="progreso-claude" data-tarea="${E(x.tarea || '')}" class="stack" aria-live="polite">
<div class="between"><b>${x.cancelando ? 'Cancelando…' : 'Trabajando'}</b><span class="reloj" title="Tiempo transcurrido">${mmss(s)}</span></div>
<ol class="etapas">${lista}</ol>
${pasos.length ? `<div class="note small"><b>Lo último que hizo</b><ul class="ultimos">${pasos.map(p => `<li>${E(p)}</li>`).join('')}</ul></div>` : ''}
${cancelable && s > 240 ? '<div class="note small">Está tardando más de lo normal: puede ser una configuración grande o mucha demanda en Claude. Podés esperar (se corta sola a los 10 minutos) o cancelar.</div>' : ''}
<p><small>${E(nota || 'Solo lee: no cambia nada hasta que lo apruebes.')}${cancelable ? ' Si cerrás este panel, se cancela.' : ''}</small></p>
${cancelable ? `<div class="row wrap">${btn('x', 'Cancelar', 'cancelarTarea')}</div>` : ''}</div>`;
}
function seguir(x, etapas) {
  dejarDeSeguir();
  Object.assign(x, { tarea: nuevaTarea(), inicio: Date.now(), pr: null });
  const tick = async () => {
    if (!seguido || seguido.x !== x) return;
    try { x.pr = await centroApi('/api/progreso?id=' + x.tarea); } catch (e) { /* todavía no llegó al servidor */ }
    const el = document.getElementById('progreso-claude');
    if (el && seguido?.x === x) el.outerHTML = progresoHtml(x, etapas, x.nota, x.cancelable !== false);
  };
  seguido = { x, etapas, timer: setInterval(tick, 1000) };
  return x.tarea;
}
function dejarDeSeguir() { if (seguido) clearInterval(seguido.timer); seguido = null; }
function cancelarSeguido() {
  const s = seguido; if (!s || s.x.cancelando) return;
  s.x.cancelando = true;
  const el = document.getElementById('progreso-claude'); if (el) el.outerHTML = progresoHtml(s.x, s.etapas, s.x.nota);
  centroApi('/api/cancelar', { tarea: s.x.tarea }).catch(() => {});
}
document.addEventListener('click', e => {
  const b = e.target.closest('[data-action=cancelarTarea]'); if (!b) return;
  e.stopPropagation(); cancelarSeguido();
}, true);
$('#detail').addEventListener('close', () => { if (seguido && seguido.x.estado === 'pensando') { seguido.x.cerrado = true; cancelarSeguido(); } });
const sigueVisible = yo => !yo.cerrado && $('#detail').open && !!document.querySelector(`#progreso-claude[data-tarea="${yo.tarea}"]`);
const esCancelado = e => /^Cancelado/.test(e?.message || '');
const cambioPuntaje = (a, d) => (a == null || d == null) ? '' : a === d ? `<p>Tu puntaje sigue en <b>${E(d)}</b>.</p>` : `<p>Tu puntaje pasó de <b>${E(a)}</b> a <b>${E(d)}</b>.</p>`;

conectar = function () {
  return `<section class="panel padded stack doc"><h2>${D ? 'Tus datos' : 'Midiendo tu Claude Code'}</h2>
<p>Este tablero corre en tu PC. Lee tu configuración de Claude Code (solo lectura) y guarda todo en la carpeta de datos del plugin. Nada sale de tu PC, salvo lo que el asistente le manda a Claude con tu cuenta.</p>
${estadoCarga === 'error' ? '<div class="note">Se perdió la conexión con el servidor local. Volvé a abrir el tablero con el acceso directo <b>Centro Claude Code</b> o con <b>/centro:abrir</b> en Claude Code.</div>' : ''}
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

// ---------- Arreglar con Claude ----------
// Claude propone el cambio en solo lectura; vos lo ves; el tablero lo aplica con respaldo y se puede deshacer.
let arreglo = null;
const temaArreglo = (val) => {
  const [tipo, ...resto] = String(val).split(':'); const clave = resto.join(':');
  if (tipo === 'chequeo') { const c = D.chequeos[+clave]; return c && { tipo, titulo: c.titulo, area: c.area, estado: c.estado, detalle: c.detalle, fuente: c.ref }; }
  if (tipo === 'practica') { const p = D.buenas.find(x => x.id === clave); return p && { tipo, titulo: p.titulo, area: p.area, que_dice_la_guia: p.dice, su_caso: p.evidencia, fuente: p.url }; }
  if (tipo === 'componente') { const c = byId(clave); return c && { tipo, nombre: c.nombre, clase: c.tipo, origen: c.origen, descripcion: c.desc, estado: c.estado, usos_en_la_ventana: c.usos_ventana, usos_totales: c.usos_total, ultimo_uso: c.ultimo_uso, recomendacion: c.rec, motivo: c.por, avisos: (c.flags || []).map(f => f[1] || f) }; }
  return null;
};
const preCambio = (t, cl) => `<pre class="small" style="white-space:pre-wrap;margin:0;padding:8px;border-radius:8px;background:${cl === 'sale' ? 'rgba(239,68,68,.12)' : 'rgba(34,197,94,.12)'}">${E(t)}</pre>`;
const pasoHtml = (p, txt) => {
  let det = '';
  if (p.tipo === 'editar') det = `<small>Sale</small>${preCambio(p.antes, 'sale')}<small>Entra</small>${preCambio(p.despues, 'entra')}`;
  else if (p.tipo === 'crear') det = preCambio(p.contenido, 'entra');
  else if (p.tipo === 'ajuste') det = preCambio(`${p.op === 'quitar' ? '−' : '+'} ${p.clave}: ${JSON.stringify(p.valor)}`, p.op === 'quitar' ? 'sale' : 'entra');
  return `<div class="stack note"><b>${E(txt)}</b>${det}</div>`;
};
function pintarArreglo() {
  const a = arreglo; if (!a) return;
  let h = '';
  if (a.estado === 'pensando') h = `<p>Claude está armando el cambio exacto para esto. Suele tardar entre 30 segundos y 3 minutos.</p>${progresoHtml(a, ETAPAS.arreglo, a.nota)}`;
  else if (a.estado === 'cancelado') h = `<div class="note">Cancelado: no se cambió nada.</div>${btn('refresh', 'Probar de nuevo', 'arreglarOtraVez', '', 'primary')}`;
  else if (a.estado === 'aplicando') h = `<p>Aplicando el cambio. Suele tardar entre 10 y 40 segundos, casi todo en volver a medir.</p>${progresoHtml(a, ETAPAS.aplicar, 'Esperá a que termine: no cierres el tablero.', false)}`;
  else if (a.estado === 'deshaciendo') h = `<p>Deshaciendo el cambio.</p>${progresoHtml(a, ETAPAS.deshacer, 'Esperá a que termine: no cierres el tablero.', false)}`;
  else if (a.estado === 'error') h = `<div class="note">No pude preparar el arreglo: ${E(a.error)}</div>${btn('refresh', 'Probar de nuevo', 'arreglarOtraVez', '', 'primary')}`;
  else if (a.estado === 'plan') {
    const p = a.plan, pasos = p.pasos || [];
    h = `<p><b>${E(p.resumen || '')}</b></p><p>${E(p.por_que || '')}</p>${/^https:\/\//.test(p.fuente || '') ? ext(p.fuente) : ''}
${pasos.length ? pasos.map((x, i) => pasoHtml(x, (a.cambios[i] || {}).texto || x.tipo)).join('') + `<p><small>Antes de aplicar se guarda copia de cada archivo; lo que va a la papelera se mueve, no se borra. Después se vuelve a medir.</small></p><div class="row wrap">${btn('save', 'Aplicar' + cargando('arreglo'), 'arreglarAplicar', '', 'primary')}${btn('x', 'Cancelar', 'close')}</div>` : '<div class="note">No hay nada que cambiar.</div>'}`;
  } else if (a.estado === 'hecho') h = `<div class="note"><b>Hecho.</b> Tu Claude Code ya cambió${a.despues == null ? '. No pude volver a medir: tocá "Actualizar datos" para ver el puntaje nuevo.' : ' y se volvió a medir.'}</div>${cambioPuntaje(a.antes, a.despues)}<ul>${a.hecho.map(x => `<li>${E(x)}</li>`).join('')}</ul><div class="row wrap">${btn('refresh', 'Deshacer' + cargando('deshacer'), 'arreglarDeshacer')}${btn('x', 'Cerrar', 'close')}</div><p><small>Rige desde la próxima sesión de Claude Code.</small></p>`;
  else if (a.estado === 'deshecho') h = `<div class="note">Listo, quedó como estaba.${a.despues == null ? ' No pude volver a medir: tocá "Actualizar datos" para ver el puntaje.' : ''}</div>${cambioPuntaje(a.antes, a.despues)}<ul>${a.hecho.map(x => `<li>${E(x)}</li>`).join('')}</ul>${btn('x', 'Cerrar', 'close')}`;
  modal('Arreglar con Claude' + (a.tema.titulo || a.tema.nombre ? ': ' + (a.tema.titulo || a.tema.nombre) : ''), h, true);
}
function proponerArreglo(tema) {
  if (ocupadoLocal) return flash('Esperá a que termine lo que está en curso.');
  const yo = arreglo = { tema, estado: 'pensando', nota: 'Solo lee: no cambia nada hasta que aprietes Aplicar.' };  // cada pedido tiene su objeto: una respuesta vieja no pisa a la nueva
  const tarea = seguir(yo, ETAPAS.arreglo); pintarArreglo();
  // solo se pinta si el panel sigue mostrando este pedido: una respuesta tardía no tapa otro panel ni reabre uno cerrado
  centroApi('/api/arreglar/proponer', { tema, tarea }).then(r => { const ver = sigueVisible(yo); if (seguido?.x === yo) dejarDeSeguir(); Object.assign(yo, { estado: 'plan', plan: r.plan, cambios: r.cambios }); if (arreglo === yo && ver) pintarArreglo(); })
    .catch(e => { const ver = sigueVisible(yo); if (seguido?.x === yo) dejarDeSeguir(); Object.assign(yo, esCancelado(e) ? { estado: 'cancelado' } : { estado: 'error', error: e.message }); if (arreglo === yo && ver) pintarArreglo(); });
}
const repintarSiAbierto = yo => () => { if (arreglo === yo && $('#detail').open) pintarArreglo(); };
// Aplicar o deshacer con el progreso en el panel (no se cancela: un cambio a medias no sirve)
function correrConProgreso(yo, estado, etapas, ocupado, ruta, cuerpo, alTerminar, estadoSiFalla) {
  if (ocupadoLocal) return flash('Esperá a que termine lo que está en curso.');
  Object.assign(yo, { estado, nota: 'Esperá a que termine: no cierres el tablero.', cancelable: false });
  const tarea = seguir(yo, etapas); pintarArreglo();
  accionLocal(ocupado, async () => {
    try { alTerminar(yo, await centroApi(ruta, { ...cuerpo(yo), tarea })); histArreglos = null; }
    catch (err) { yo.estado = estadoSiFalla; throw err; }
    finally { if (seguido?.x === yo) dejarDeSeguir(); }
  }).then(() => { if (arreglo === yo && $('#detail').open) pintarArreglo(); });
}
const botonArreglar = val => `<div class="row wrap" style="margin-top:12px">${btn('spark', 'Arreglar con Claude', 'arreglar', val, 'primary')}</div>`;
document.addEventListener('click', e => {
  const b = e.target.closest('[data-action]'); if (!b) return;
  const a = b.dataset.action, v = b.dataset.val;
  if (a === 'arreglar') { e.stopPropagation(); const t = temaArreglo(v); if (t) proponerArreglo(t); return; }
  if (a === 'arreglarOtraVez' && arreglo) { e.stopPropagation(); proponerArreglo(arreglo.tema); return; }
  if (a === 'arreglarAplicar' && arreglo?.plan) { e.stopPropagation(); correrConProgreso(arreglo, 'aplicando', ETAPAS.aplicar, 'arreglo', '/api/arreglar/aplicar', yo => ({ plan: yo.plan }), (yo, r) => { Object.assign(yo, { estado: 'hecho', id: r.id, hecho: r.hecho, antes: r.antes, despues: r.despues }); flash('Arreglo aplicado. Hay copia de respaldo.'); }, 'plan'); return; }
  if (a === 'arreglarDeshacer' && arreglo?.id) { e.stopPropagation(); correrConProgreso(arreglo, 'deshaciendo', ETAPAS.deshacer, 'deshacer', '/api/arreglar/deshacer', yo => ({ id: yo.id }), (yo, r) => { Object.assign(yo, { estado: 'deshecho', hecho: r.hecho, antes: r.antes, despues: r.despues }); flash('Arreglo deshecho.'); }, 'hecho'); return; }
  // agrega el botón a los detalles de chequeos y componentes, después de que el tablero los abra
  if (a === 'check' || a === 'component') setTimeout(() => {
    const cuerpo = document.querySelector('#detail .dialogbody'); if (!cuerpo || cuerpo.querySelector('[data-action=arreglar]')) return;
    if (a === 'check' && D.chequeos[+v] && D.chequeos[+v].estado !== 'bien') cuerpo.insertAdjacentHTML('beforeend', botonArreglar('chequeo:' + v));
    if (a === 'component' && byId(v)) cuerpo.insertAdjacentHTML('beforeend', botonArreglar('componente:' + v));
  }, 0);
}, true);
// botón en cada buena práctica que no se cumple
const renderBase = render;
render = function () {
  renderBase.apply(this, arguments);
  if (!D?.buenas) return;
  document.querySelectorAll('article.entry').forEach(art => {
    if (art.querySelector('[data-action=arreglar]') || !art.querySelector('.note b')?.textContent.startsWith('Tu caso')) return;
    const p = D.buenas.find(x => x.titulo === art.querySelector('h3')?.textContent);
    if (p && estP(p) !== 'cumple') art.insertAdjacentHTML('beforeend', botonArreglar('practica:' + p.id));
  });
};

// ---------- Plan de arreglos en lote e historial (pantalla Decisiones) ----------
let lote = null, histArreglos = null, cargandoHist = false;
const cargarHistorial = () => {
  if (cargandoHist) return; cargandoHist = true;
  centroApi('/api/arreglar/historial', {}).then(r => { histArreglos = (r.historial || []).slice().reverse(); }).catch(() => { histArreglos = []; })
    .finally(() => { cargandoHist = false; if (section === 'decisions') render(); });
};
function panelArreglos() {
  if (histArreglos === null) cargarHistorial();
  const h = histArreglos || [];
  return `<section class="panel padded stack"><div class="between wrap"><h2>Arreglar con Claude</h2>${btn('spark', 'Armar plan de arreglos', 'planLote', '', 'primary')}</div>
<p>Claude revisa toda tu configuración y propone los arreglos que más te sirven según tu perfil. Elegís cuáles aplicar; cada uno queda con respaldo y se puede deshacer.</p></section>
<section class="panel"><div class="ph"><h2>Arreglos hechos</h2></div>${h.length ? h.map(x => `<article class="entry stack"><div class="between wrap"><b>${E(x.resumen || 'Arreglo')}</b>${x.estado === 'aplicado' ? btn('refresh', 'Deshacer' + cargando('deshacer'), 'deshacerArreglo', x.id) : `<span class="badge info"><i class="dot"></i>${E(x.estado === 'deshecho' ? 'Deshecho' : x.estado || '')}</span>`}</div><small>${E(x.fecha || x.id)}</small>${(x.detalle || []).length ? `<div class="note small">${x.detalle.map(E).join('<br>')}</div>` : ''}${(x.cambios || []).length ? `<ul class="small">${x.cambios.map(c => `<li>${E(c)}</li>`).join('')}</ul>` : ''}</article>`).join('') : empty(histArreglos === null ? 'Cargando…' : 'Todavía no aplicaste arreglos.')}</section>`;
}
const decisionsLocal = decisions;
decisions = function () { return panelArreglos() + decisionsLocal.apply(this, arguments); };

function pintarLote() {
  const l = lote; if (!l) return;
  let h = '';
  if (l.estado === 'pensando') h = `<p>Claude está armando tu plan de arreglos. Suele tardar entre 2 y 6 minutos.</p>${progresoHtml(l, ETAPAS.lote, l.nota)}`;
  else if (l.estado === 'cancelado') h = `<div class="note">Cancelado: no se cambió nada.</div>${btn('refresh', 'Probar de nuevo', 'planLote', '', 'primary')}`;
  else if (l.estado === 'error') h = `<div class="note">No pude armar el plan: ${E(l.error)}</div>${btn('refresh', 'Probar de nuevo', 'planLote', '', 'primary')}`;
  else if (l.estado === 'lista') {
    h = `<p>${l.arreglos.length} arreglos, del que más impacto tiene al que menos. Destildá los que no quieras.</p>` +
      l.arreglos.map((a, i) => { const permisos = (a.plan.pasos || []).some(p => p.tipo === 'ajuste'); return `<label class="entry stack" style="cursor:pointer"><div class="row"><input type="checkbox" data-lote="${i}" ${permisos ? '' : 'checked'}> <b>${E(a.plan.resumen || '')}</b>${permisos ? ' <span class="badge ojo"><i class="dot"></i>Toca permisos: revisalo</span>' : ''}</div><p>${E(a.plan.por_que || '')}</p>${/^https:\/\//.test(a.plan.fuente || '') ? ext(a.plan.fuente) : ''}<details ${permisos ? 'open' : ''}><summary><small>Ver los cambios (${a.cambios.length})</small></summary>${(a.plan.pasos || []).map((p, j) => pasoHtml(p, (a.cambios[j] || {}).texto || p.tipo)).join('')}</details></label>`; }).join('') +
      (l.descartados?.length ? `<p><small>Descarté ${l.descartados.length} propuestas que no se podían aplicar tal cual.</small></p>` : '') +
      `<div class="row wrap">${btn('save', 'Aplicar los marcados', 'loteAplicar', '', 'primary')}${btn('x', 'Cancelar', 'close')}</div>`;
  } else if (l.estado === 'aplicando') h = `<p>Aplicando ${Math.min(l.hechos.length + 1, l.total)} de ${l.total} arreglos y después se vuelve a medir. Suele tardar menos de un minuto.</p>${progresoHtml(l, ETAPAS.lote_aplicar, 'Esperá a que termine: no cierres el tablero.', false)}`;
  else if (l.estado === 'hecho') h = `<div class="note"><b>Listo.</b> Se aplicaron ${l.hechos.filter(x => x.ok).length} de ${l.total} ${l.errorMedir ? 'pero no se pudo volver a medir' : 'y se volvió a medir'}.</div>${l.errorMedir ? `<div class="note small">No pude volver a medir: ${E(l.errorMedir)}. Tocá "Actualizar datos" para ver el puntaje nuevo.</div>` : cambioPuntaje(l.antes, l.despues)}` +
    l.hechos.map(x => `<div class="stack note"><b>${x.ok ? 'Aplicado' : 'No se aplicó'}: ${E(x.resumen)}</b>${x.ok ? `<ul class="small">${x.hecho.map(c => `<li>${E(c)}</li>`).join('')}</ul>` : `<small>${E(x.error)}</small>`}</div>`).join('') +
    `<p><small>Cada uno se puede deshacer desde "Arreglos hechos". Rige desde la próxima sesión de Claude Code.</small></p>${btn('x', 'Cerrar', 'close')}`;
  modal('Plan de arreglos', h, true);
}
document.addEventListener('click', e => {
  const b = e.target.closest('[data-action]'); if (!b) return;
  const a = b.dataset.action, v = b.dataset.val;
  if (a === 'planLote') {
    e.stopPropagation(); if (ocupadoLocal) return flash('Esperá a que termine lo que está en curso.'); lote = { estado: 'pensando', nota: 'Solo lee: no cambia nada hasta que elijas qué aplicar.' }; const yo = lote;
    const tarea = seguir(yo, ETAPAS.lote); pintarLote();
    centroApi('/api/arreglar/lote', { tarea }).then(r => { const ver = sigueVisible(yo); if (seguido?.x === yo) dejarDeSeguir(); Object.assign(yo, { estado: 'lista', arreglos: r.arreglos, descartados: r.descartados }); if (lote === yo && ver) pintarLote(); })
      .catch(err => { const ver = sigueVisible(yo); if (seguido?.x === yo) dejarDeSeguir(); Object.assign(yo, esCancelado(err) ? { estado: 'cancelado' } : { estado: 'error', error: err.message }); if (lote === yo && ver) pintarLote(); });
  }
  if (a === 'loteAplicar' && lote?.estado === 'lista') {
    e.stopPropagation();
    const elegidos = [...document.querySelectorAll('#detail [data-lote]')].filter(x => x.checked).map(x => lote.arreglos[+x.dataset.lote]);
    if (!elegidos.length) return flash('No marcaste ningún arreglo.');
    if (ocupadoLocal) return flash('Esperá a que termine lo que está en curso.');
    ocupadoLocal = 'lote';  // mientras aplica, no se puede deshacer ni aplicar otra cosa
    const yo = lote;
    Object.assign(yo, { estado: 'aplicando', total: elegidos.length, hechos: [], nota: 'Esperá a que termine: no cierres el tablero.', cancelable: false });
    const ver = () => $('#detail').open && (yo === lote);
    const pintarPaso = () => { const el = document.getElementById('progreso-claude'); if (el && ver()) el.outerHTML = progresoHtml(yo, ETAPAS.lote_aplicar, yo.nota, false); };
    dejarDeSeguir();
    Object.assign(yo, { inicio: Date.now(), pr: { etapa: 'aplicando', pasos: [], intento: 1, de: 1 } });
    const reloj = setInterval(pintarPaso, 1000);  // mientras aplica, el avance lo arma la página
    pintarLote();
    (async () => {
      for (const x of elegidos) {
        try { const r = await centroApi('/api/arreglar/aplicar', { plan: x.plan, medir: false }); yo.hechos.push({ ok: true, resumen: x.plan.resumen, hecho: r.hecho }); if (yo.antes == null) yo.antes = r.antes; }
        catch (err) { yo.hechos.push({ ok: false, resumen: x.plan.resumen, error: err.message }); }
        const ult = yo.hechos[yo.hechos.length - 1];
        yo.pr = { ...yo.pr, pasos: [...yo.pr.pasos, (ult.ok ? 'Aplicado: ' : 'No se aplicó: ') + (ult.resumen || '')] };
        if (ver()) pintarLote();
      }
      clearInterval(reloj);
      const inicio = yo.inicio;
      yo.previos = yo.pr.pasos;  // los "Aplicado: …" siguen a la vista mientras mide
      const tarea = seguir(yo, ETAPAS.lote_aplicar);  // al medir, el avance viene del servidor
      yo.inicio = inicio; yo.pr = { etapa: 'midiendo', pasos: [], intento: 1, de: 1 };
      let midio = true;
      try { await centroApi('/api/recolectar', { tarea }); } catch (err) { midio = false; yo.errorMedir = err.message; }
      if (seguido?.x === yo) dejarDeSeguir();
      if (midio) { try { yo.despues = (await centroApi('/api/base')).docs['data/users/local/resumen']?.puntaje; } catch {} } else yo.antes = null;
      ocupadoLocal = ''; yo.estado = 'hecho'; histArreglos = null; if (ver()) pintarLote(); render();
    })();
  }
  if (a === 'deshacerArreglo' && v) {
    e.stopPropagation();
    accionLocal('deshacer', async () => { const r = await centroApi('/api/arreglar/deshacer', { id: v }); flash('Deshecho: ' + (r.hecho[0] || 'listo')); histArreglos = null; });
  }
}, true);

// ---------- Rutina de prácticas (pantalla Buenas prácticas) ----------
// Cada 15 días el Centro le pide a tu Claude Code que compare la documentación oficial con la lista de prácticas.
function panelRutina() {
  const r = PB?.rutina || {};
  const ret = r.retiradas || [];
  const estado = r.revisado
    ? `<p>Tu Centro revisó la documentación oficial por su cuenta el ${date(r.revisado)}${r.nuevas ? ` y sumó ${r.nuevas} ${r.nuevas === 1 ? 'práctica' : 'prácticas'} (marcadas con "Sumada por tu rutina")` : ''}.</p>`
    : '<p>Tu Centro todavía no revisó la documentación por su cuenta.</p>';
  return `<section class="panel padded stack"><div class="between wrap"><h2>Rutina de prácticas</h2>${btn('refresh', 'Revisar ahora' + cargando('rutina'), 'revisarPracticas')}</div>
${estado}<p><small>Cada 15 días tu Claude Code, con tu cuenta y en solo lectura, compara la documentación oficial con esta lista: suma lo nuevo y retira lo que la documentación ya da por viejo. Cada cambio cita su página oficial con una frase literal; lo que se mide solo o es de seguridad nunca se retira automáticamente. Tarda unos minutos y usa algo de tu plan.</small></p>
${r.error ? `<div class="note small">El último intento no terminó: ${E(r.error)}. Se reintenta solo, cada vez más espaciado (1, 3, 7 y 15 días).</div>` : ''}
${(r.descartes || []).length ? `<details><summary><small>Descartadas en la última revisión (${r.descartes.length})</small></summary><ul class="small">${r.descartes.map(x => `<li>${E(x)}</li>`).join('')}</ul></details>` : ''}
${ret.length ? `<details><summary><small>Retiradas porque la documentación cambió (${ret.length})</small></summary><ul class="small">${ret.map(x => `<li><b>${E(x.titulo)}</b>: ${E(x.motivo)} ${/^https:\/\//.test(x.url) ? ext(x.url) : ''} ${btn('refresh', 'Restaurar', 'restaurarPractica', x.id)}</li>`).join('')}</ul></details>` : ''}</section>`;
}
const guidesBase = guides;
guides = function () { return panelRutina() + guidesBase.apply(this, arguments); };
document.addEventListener('click', e => {
  const b = e.target.closest('[data-action]'); if (!b) return;
  if (b.dataset.action === 'restaurarPractica') {
    e.stopPropagation(); const id = b.dataset.val;
    accionLocal('rutina', async () => { await centroApi('/api/practicas/restaurar', { id }); flash('Restaurada: la rutina no la va a volver a retirar.'); setTimeout(() => location.reload(), 1200); });
    return;
  }
  if (b.dataset.action !== 'revisarPracticas') return;
  e.stopPropagation();
  if (ocupadoLocal) return flash('Esperá a que termine lo que está en curso.');
  const yo = { estado: 'pensando', nota: 'Solo lee la documentación: lo que sume o retire se puede deshacer desde acá.' };
  const tarea = seguir(yo, ETAPAS.rutina);
  const pintar = () => modal('Revisando la documentación oficial', `<p>Tu Claude Code compara la documentación oficial con tu lista de buenas prácticas. Suele tardar entre 1 y 4 minutos y usa algo de tu plan.</p>${progresoHtml(yo, ETAPAS.rutina, yo.nota)}`, true);
  pintar();
  accionLocal('rutina', async () => {
    try {
      const r = await centroApi('/api/practicas/revisar', { tarea });
      flash(`Listo: ${r.sumadas > 0 ? r.sumadas + ' nuevas' : 'nada nuevo'}${r.retiradas > 0 ? ', ' + r.retiradas + ' retiradas' : ''}.`);
      setTimeout(() => location.reload(), 1500);  // la lista de prácticas se carga al abrir el tablero
    } catch (err) {
      if (!esCancelado(err)) throw err;
      flash('Revisión cancelada: no cambió nada.');
    } finally {
      const ver = sigueVisible(yo);  // solo cierra su propio panel, nunca el de otro pedido
      if (seguido?.x === yo) dejarDeSeguir();
      yo.estado = 'listo';
      if (ver) $('#detail').close();
    }
  });
}, true);
// marca las prácticas que sumó la rutina
const renderRutina = render;
render = function () {
  renderRutina.apply(this, arguments);
  const propias = new Set((PB?.practicas || []).filter(x => x.de === 'rutina').map(x => x.titulo));
  if (!propias.size) return;
  document.querySelectorAll('article.entry h3').forEach(h => {
    if (propias.has(h.textContent) && !h.querySelector('.badge')) h.insertAdjacentHTML('beforeend', ' <span class="badge info"><i class="dot"></i>Sumada por tu rutina</span>');
  });
};

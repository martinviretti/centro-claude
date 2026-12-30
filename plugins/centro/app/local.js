// Versión local: reemplaza las capacidades de claude.ai (base, usuario, Claude, MCP) por el servidor de tu PC.
(() => {
  const q = new URLSearchParams(location.search);
  if (q.get('t')) { sessionStorage.setItem('centro-token', q.get('t')); history.replaceState(null, '', '/' + location.hash); }
  const TOKEN = sessionStorage.getItem('centro-token') || '';
  async function api(ruta, cuerpo, signal) {
    const r = await fetch(ruta, { method: cuerpo === undefined ? 'GET' : 'POST', signal, cache: 'no-store',
      headers: { 'X-Token': TOKEN, 'Content-Type': 'application/json' }, body: cuerpo === undefined ? undefined : JSON.stringify(cuerpo) });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) { const e = new Error(j.error || ('HTTP ' + r.status)); e.code = r.status === 403 ? 'token' : 'http'; throw e; }
    return j;
  }
  window.centroApi = api;

  // Base: misma forma que la de claude.ai (doc().set/merge/delete, collection().onSnapshot), guardada en base.json
  let docs = {}, rev = 0, oyentes = new Set(), timer = null, caido = false;
  const snap = path => ({ metadata: { fromCache: false }, docs: Object.entries(docs)
    .filter(([k]) => k.startsWith(path + '/') && !k.slice(path.length + 1).includes('/'))
    .map(([k, v]) => ({ id: k.slice(path.length + 1), exists: true, data: () => structuredClone(v) })) });
  async function leer(forzar) {
    try {
      const j = await api('/api/base');
      caido = false;
      if (forzar || j.rev !== rev) { rev = j.rev; docs = j.docs || {}; oyentes.forEach(o => { try { o.cb(snap(o.path)) } catch (e) { console.error(e) } }); }
    } catch (e) {
      if (!caido) { caido = true; oyentes.forEach(o => o.err && o.err(e)); }
    }
  }
  const sondear = () => { clearInterval(timer); timer = setInterval(() => document.hidden || leer(false), 2500); };
  // la ventana avisa que sigue abierta, aunque esté minimizada: así el servidor no se apaga mientras la tengas
  setInterval(() => api('/api/latido').catch(() => {}), 60000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) leer(false); });
  const escribir = async (op, path, data) => { await api('/api/doc', { op, path, data }); await leer(false); };
  const db = {
    doc: path => ({
      set: d => escribir('set', path, d), merge: d => escribir('merge', path, d), update: d => escribir('merge', path, d),
      delete: () => escribir('delete', path),
      get: async () => { await leer(false); return { exists: Object.hasOwn(docs, path), data: () => structuredClone(docs[path]) }; }
    }),
    collection: path => ({
      onSnapshot: (cb, err) => { const o = { path, cb, err }; oyentes.add(o); leer(true); sondear(); return () => oyentes.delete(o); }
    })
  };

  // Claude: cada consulta corre "claude -p" en tu PC, con tu cuenta, con lectura de tus datos y la documentación oficial
  const NOTA_LOCAL = `

NOTA DE LA VERSIÓN LOCAL (manda sobre lo anterior):
- No tenés las herramientas buscar_doc, leer_doc, ver_resumen, listar_componentes, ver_config ni ver_perfil. En su lugar:
  - documentación oficial: está completa en la carpeta docs/ (una página por archivo). docs/indice.md lista cada página con su link oficial. Buscá con Grep en docs/ (palabras clave en inglés) y leé con Read la parte que necesites. Citá el link oficial que figura en la línea "Source:" de la página;
  - datos de esta persona: leé con Read los archivos de la carpeta actual: resumen.json (puntaje, chequeos, buenas prácticas), componentes.json (todo lo instalado, con uso, flags y recomendación), config.json (configuración sin secretos), perfil.json y decisiones.json.
- Para proponer_perfil: terminá tu respuesta con una línea <perfil>{"rol":"...","segmentos":{"id":"m|a|n"},"prioridades":["..."],"clientes":true,"objetivo":"...","como_te_ayuda":"..."}</perfil> (ids válidos más abajo). La página la muestra para que la persona la guarde.
- No modifiques nada: solo leés y respondés.`;
  async function sample(msgs, op = {}) {
    let ids = '';
    try { ids = '\n- Ids de segmentos: ' + D.segmentos.map(x => x.id + ' (' + x.nombre + ')').join(', ') + '. Ids de prioridades: ' + Object.entries(PRIS).map(([k, v]) => k + ' (' + v + ')').join(', ') + '.'; } catch {}
    const partes = msgs.map((m, i) => (m.role === 'user' ? 'PERSONA' : 'ASISTENTE') + ':\n' + m.content + (i === 0 ? NOTA_LOCAL + ids : ''));
    const prompt = partes.join('\n\n---\n\n') + '\n\n---\n\nRespondé el último mensaje de PERSONA, como ASISTENTE.';
    const j = await api('/api/claude', { prompt }, op.signal);
    let text = j.texto || '';
    const m = text.match(/<perfil>([\s\S]*?)<\/perfil>/);
    if (m) {
      text = text.replace(m[0], '').trim();
      const t = (op.tools || []).find(x => x.name === 'proponer_perfil');
      try { if (t) await t.execute(JSON.parse(m[1])); } catch (e) { console.warn('perfil propuesto ilegible', e); }
    }
    op.onText && op.onText({ text });
    return { text, truncated: false };
  }
  const mcp = { callTool: async (server, tool, input) => (await api('/api/docs', { tool, input })).resultado };

  window.claude = {
    local: true,
    use: async nombre => {
      if (nombre === 'db') return db;
      if (nombre === 'user') return { id: async () => 'local' };
      if (nombre === 'sample') return sample;
      if (nombre === 'mcp') return mcp;
      throw Object.assign(new Error('no disponible en la versión local'), { code: 'not_declared' });
    }
  };
})();

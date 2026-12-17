/* JingweiPro without a server: the static online version.
 *
 * app.js asks api('api/...'). On a Pi that is a network request. Here the same
 * questions are answered in this browser: sheets by the engine in a web worker
 * (worker.js), profiles, lists and corrections from localStorage. Nothing
 * leaves the device.
 */
(function () {
  'use strict';
  if (!(window.JW && window.JW.local)) return;

  const reply = (data, status) => new Response(JSON.stringify(data), {
    status: status || 200, headers: { 'Content-Type': 'application/json' },
  });
  const read = (k, d) => { try { const v = JSON.parse(localStorage.getItem(k)); return v === null ? d : v; } catch (e) { return d; } };
  const write = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* private mode: kept for this visit only */ } };
  const isHan = s => /^[㐀-䶿一-鿿豈-﫿〇\u{20000}-\u{2fa1f}]+$/u.test(s);

  // ------------------------------------------------------------ the engine

  let worker = null;
  let count = 0;
  const waiting = new Map();

  function ask(what, args) {
    if (!worker) {
      worker = new Worker('worker.js', { type: 'module' });
      worker.onmessage = e => {
        const w = waiting.get(e.data.n);
        if (!w) return;
        waiting.delete(e.data.n);
        if (e.data.error) w.no(new Error(e.data.error)); else w.yes(e.data.value);
      };
      worker.onerror = e => {           // it did not start: the next question starts a new one
        for (const w of waiting.values()) w.no(new Error(e.message || 'engine'));
        waiting.clear();
        worker.terminate();
        worker = null;
      };
    }
    return new Promise((yes, no) => {
      const n = ++count;
      waiting.set(n, { yes, no });
      worker.postMessage({ n, what, args: args || [] });
    });
  }

  // the PDF of a sheet as an address this page can link to
  const pdfs = new Map();
  async function pdf(id) {
    if (pdfs.has(id)) return pdfs.get(id);
    const bytes = await ask('pdf', [id]);
    const url = URL.createObjectURL(new Blob([bytes], { type: 'application/pdf' }));
    pdfs.set(id, url);
    while (pdfs.size > 6) {
      const old = pdfs.keys().next().value;
      URL.revokeObjectURL(pdfs.get(old));
      pdfs.delete(old);
    }
    return url;
  }

  // ------------------------------------------------------------ what is kept in this browser

  const profiles = () => read('jw.profiles', [{ id: 1, name: '' }]);
  const whoIs = p => { const all = profiles(); return (all.find(x => x.id === p) || all[0]).id; };

  async function answer(path, init) {
    const method = (init && init.method) || 'GET';
    const body = init && init.body ? JSON.parse(init.body) : {};
    const u = new URL(path, 'http://local/');
    const p = u.pathname.slice(1);
    const who = whoIs(parseInt(u.searchParams.get('p'), 10) || 0);
    let m;

    if (p === 'api/sheet' && method === 'POST') return reply(JSON.parse(await ask('sheet', [JSON.stringify(body)])));
    if ((m = /^api\/sheet\/([0-9a-f]{14})\/svg\/(\d{1,3})$/.exec(p))) {
      return new Response(await ask('svg', [m[1], Number(m[2])]), { headers: { 'Content-Type': 'image/svg+xml' } });
    }

    if (p === 'api/profiles' && method === 'GET') return reply({ profiles: profiles() });
    if (p === 'api/profiles' && method === 'POST') {
      const all = profiles();
      const name = String(body.name || '').trim().replace(/\s+/g, ' ').slice(0, 24);
      let id = body.id;
      if (id !== undefined) {
        const one = all.find(x => x.id === id);
        if (!one) return reply({ error: 'unknown profile' }, 404);
        one.name = name;
      } else {
        if (!name) return reply({ error: 'a name is required' }, 400);
        if (all.length >= 24) return reply({ error: 'too many profiles' }, 409);
        id = Math.max(read('jw.lastProfile', 1), ...all.map(x => x.id)) + 1;
        write('jw.lastProfile', id);
        all.push({ id, name });
      }
      write('jw.profiles', all);
      return reply({ ok: true, id, profiles: all });
    }
    if ((m = /^api\/profiles\/(\d+)$/.exec(p)) && method === 'DELETE') {
      const id = Number(m[1]);
      const all = profiles();
      if (all.length <= 1) return reply({ error: 'the last profile stays' }, 409);
      const rest = all.filter(x => x.id !== id);
      write('jw.profiles', rest);
      try { localStorage.removeItem('jw.lists.' + id); localStorage.removeItem('jw.fixes.' + id); } catch (e) { /* private mode */ }
      return reply({ ok: true, profiles: rest });
    }

    if (p === 'api/lists' && method === 'GET') return reply({ lists: read('jw.lists.' + who, []) });
    if (p === 'api/lists' && method === 'POST') {
      const name = String(body.name || '').trim().slice(0, 60);
      const text = String(body.text || '').trim().slice(0, 6000);
      if (!name || !text) return reply({ error: 'name and text are required' }, 400);
      const all = read('jw.lists.' + who, []).filter(x => x.name !== name);
      all.unshift({ id: Date.now(), name, text, updated: Date.now() / 1000 });
      write('jw.lists.' + who, all);
      return reply({ ok: true, lists: all });
    }
    if ((m = /^api\/lists\/(\d+)$/.exec(p)) && method === 'DELETE') {
      const all = read('jw.lists.' + who, []).filter(x => x.id !== Number(m[1]));
      write('jw.lists.' + who, all);
      return reply({ ok: true, lists: all });
    }

    if (p === 'api/fixes' && method === 'GET') return reply({ fixes: read('jw.fixes.' + who, {}) });
    if (p === 'api/fixes' && method === 'POST') {
      const t = String(body.t || '').trim();
      if (!t || t.length > 24 || !isHan(t)) return reply({ error: 't must be Chinese characters' }, 400);
      const all = read('jw.fixes.' + who, {});
      const e = {};
      if (typeof body.p === 'string' && body.p.trim()) e.p = await ask('pinyin', [body.p]);
      if (typeof body.m === 'string') e.m = body.m.trim().slice(0, 120);
      if (e.p || 'm' in e) all[t] = e; else delete all[t];
      write('jw.fixes.' + who, all);
      return reply({ ok: true, fixes: all });
    }

    if (p === 'api/printers') return reply({ printers: [], default: '' });   // no printer of yours is reachable from a web page
    if (p === 'api/books') return reply({ books: [] });
    if (p === 'api/courses') return reply({ courses: [] });
    if (p === 'api/info') return reply(JSON.parse(await ask('info')));
    return reply({ error: 'not found' }, 404);
  }

  window.JWLocal = {
    fetch: (path, init) => answer(path, init).catch(err => reply({ error: String((err && err.message) || err) }, 500)),
    pdf,
  };
})();

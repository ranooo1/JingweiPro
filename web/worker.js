/* The sheet engine of JingweiPro in a web worker: Python (Pyodide) with reportlab and
 * pypinyin, the same code that runs on a Pi. Everything comes from this site.
 *
 * The engine reads its data with jwGet, which must answer at once. So before a
 * sheet is set, the files of its characters are fetched side by side (ahead);
 * jwGet then only hands them over, and asks the network itself for what was
 * not foreseen.
 */
import { loadPyodide } from './pyodide/pyodide.mjs';

const fetched = new Map();          // path -> text or null, waiting to be read
const pathOf = ch => {
  const h = ch.codePointAt(0).toString(16).padStart(4, '0');
  return 'data/c/' + h.slice(0, -2) + '/' + h.slice(-2) + '.json';
};

self.jwGet = path => {
  if (fetched.has(path)) {
    const v = fetched.get(path);
    fetched.delete(path);             // the engine keeps what it has read
    return v;
  }
  const x = new XMLHttpRequest();
  x.open('GET', path, false);
  try { x.send(); } catch (e) { return null; }
  return x.status === 200 ? x.responseText : null;
};

let have = new Set();               // every character there is a file for
const asked = new Set();

async function ahead(text) {
  const jobs = [];
  for (const ch of new Set(text)) {
    if (!have.has(ch)) continue;
    const path = pathOf(ch);
    if (asked.has(path)) continue;
    asked.add(path);
    jobs.push(fetch(path).then(r => (r.ok ? r.text() : null))
      .then(v => { fetched.set(path, v); }, () => { asked.delete(path); }));
  }
  await Promise.all(jobs);
}

const ready = (async () => {
  const py = await loadPyodide({ indexURL: new URL('pyodide/', self.location.href).href });
  const grab = f => fetch(f).then(r => { if (!r.ok) throw new Error(f + ': ' + r.status); return r; });
  const [chars, ...packs] = await Promise.all([
    grab('data/have.txt').then(r => r.text()),
    ...['py/reportlab.whl', 'py/pypinyin.whl', 'py/zitie.zip'].map(f => grab(f).then(r => r.arrayBuffer())),
  ]);
  have = new Set(chars);
  fetched.set('data/have.txt', chars);
  py.FS.mkdirTree('/jw');
  for (const buf of packs) py.unpackArchive(buf, 'zip', { extractDir: '/jw' });
  py.runPython("import sys\nsys.path.insert(0, '/jw')");
  return py.pyimport('zitie.browser');
})();

self.onmessage = async e => {
  const { n, what, args } = e.data;
  try {
    const eng = await ready;
    let value;
    if (what === 'sheet') {
      await ahead(String(JSON.parse(args[0]).text || ''));
      value = eng.sheet(args[0]);
    } else if (what === 'svg') {
      value = eng.svg(args[0], args[1]);
    } else if (what === 'pdf') {
      const b = eng.pdf(args[0]);
      value = b.toJs();
      b.destroy();
    } else if (what === 'pinyin') {
      value = eng.pinyin(args[0]);
    } else if (what === 'info') {
      value = eng.info();
    } else {
      throw new Error('unknown: ' + what);
    }
    self.postMessage({ n, value });
  } catch (err) {
    self.postMessage({ n, error: String((err && err.message) || err) });
  }
};

/* Zitie - phone UI. No framework, no build step.
 *
 * One state object, saved in localStorage. Every change posts the sheet
 * description to the Pi; the answer carries the preview pages (SVG) and the
 * address of the PDF, which is an ordinary link.
 */
(() => {
  'use strict';

  const $ = (s, r = document) => r.querySelector(s);
  const KEY = 'zitie.v1';
  // The work is done on the Pi, which the page asks over the network; or, in the
  // online version, by the same engine running inside this browser (local.js).
  const LOCAL = !!(window.JW && window.JW.local);
  let WHO = 1;                            // the profile in use on this device
  try { WHO = parseInt(localStorage.getItem('zitie.who'), 10) || 1; } catch (e) { /* private mode */ }
  const keyOf = id => (id === 1 ? KEY : KEY + '.p' + id);
  function api(path, init) {
    if (/^api\/(lists|fixes)/.test(path)) path += (path.includes('?') ? '&' : '?') + 'p=' + WHO;
    return LOCAL ? window.JWLocal.fetch(path, init) : fetch(path, init);
  }
  const CELL_W = 186;                     // mm of grid across an A4 page

  // ------------------------------------------------------------ words

  const T = {
    de: {
      code: 'DE', html: 'de',
      modes: { strokes: 'Strichfolge', trace: 'Nachspuren', text: 'Sätze', dictation: 'Diktat', quiz: 'Lesen', blank: 'Leer' },
      unit: { char: 'Zeichen', word: 'Wörter' },
      books: 'Lehrbuch', lists: 'Listen', sheet: 'Blatt', grid: 'Raster',
      l: {
        steps: 'Schritte', trace: 'Grau', rows: 'Übungszeilen', dot: 'Startpunkt', radical: 'Radikal',
        model: 'Vorlage', fade: 'Verblassen', trace_rows: 'Grauzeilen', blank_rows: 'Leerzeilen',
        shuffle: 'Mischen', answers: 'Lösung', pages: 'Seiten', pinyin_lines: 'Pinyin-Zeile',
        cols: 'Feld', gridk: 'Linien', theme: 'Farbe', grey: 'Grauton', pinyin: 'Pinyin',
        meaning: 'Bedeutung', name_line: 'Name, Datum', fill: 'Seite füllen', title: 'Titel',
      },
      v: { cells: 'Felder', strip: 'Leiste', none: 'aus', all: 'alle', half: 'halb', off: 'aus' },
      h: {
        steps: 'Jeder Strich in einem eigenen Feld – oder als kleine Leiste über der Zeile.',
        s_trace: 'So viele graue Zeichen zum Nachspuren folgen auf die Strichfolge.',
        rows: 'Weitere Zeilen zum freien Schreiben je Zeichen.',
        dot: 'Ein Punkt zeigt, wo der neue Strich beginnt.',
        radical: 'Das Radikal im schwarzen Vorbild blau.',
        t_rows: 'Zeilen je Zeichen oder Wort.',
        t_trace: 'Wie viele Felder einer Zeile grau vorgedruckt sind.',
        model: 'Das erste Feld zeigt das Zeichen schwarz.',
        fade: 'Die grauen Zeichen werden nach rechts heller.',
        trace_rows: 'Zeilen mit dem Text in Grau unter jeder Textzeile.',
        blank_rows: 'Leere Zeilen zum Abschreiben unter jeder Textzeile.',
        shuffle: 'Reihenfolge würfeln – aus- und einschalten würfelt neu.',
        answers: 'Hängt ein Blatt mit den Lösungen an.',
        pages: 'Anzahl leerer Seiten.',
        pinyin_lines: 'Schmale Zeile für Pinyin über jeder Reihe.',
        cols: 'Größe eines Felds. Für Anfänger und Kinder ab 15 mm.',
        gridk: 'Hilfslinien: 田 Kreuz, 米 mit Diagonalen, 口 ohne, 回 Innenfeld, 九 Neunerfeld.',
        theme: 'Farbe der Linien. Schwarz für Drucker ohne Farbe.',
        grey: 'Wie dunkel die Zeichen zum Nachspuren gedruckt werden.',
        pinyin: 'Pinyin über den Zeichen.',
        meaning: 'Sprache der Bedeutung neben dem Pinyin.',
        name_line: 'Zeile für Name und Datum oben rechts.',
        fill: 'Den Rest der letzten Seite mit leeren Zeilen füllen.',
        title: 'Überschrift auf dem Blatt.',
        unit_char: 'Jedes Zeichen einzeln.',
        unit_word: 'Wörter bleiben zusammen – mit Leerzeichen trennen.',
        text: 'Zeichen eintippen oder einfügen.',
        text_text: 'Ein Satz oder Vers je Zeile.',
        chip: 'Antippen ändert Pinyin und Bedeutung – für alle Geräte.',
      },
      ph: { char: '你 好 中 文', word: '你好 朋友 老师', text: '床前明月光，\n疑是地上霜。' },
      st: {
        empty: 'Oben chinesische Zeichen eingeben.', chars: n => n + ' Zeichen', words: n => (n === 1 ? '1 Wort' : n + ' Wörter'),
        pages: n => (n === 1 ? '1 Seite' : n + ' Seiten'), cut: 'gekürzt auf 40 Seiten',
        missing: z => z + ': nicht in den Daten, bleibt leer', noorder: z => z + ': ohne Strichfolge, nur als Ganzes',
        offline: 'Keine Verbindung zum Pi – neuer Versuch …', error: 'Der Pi meldet einen Fehler.',
        loading: 'Wird geladen … beim ersten Mal dauert das etwas.', errorL: 'Das Blatt ließ sich nicht setzen – neuer Versuch …',
        saved: 'Gespeichert.', loaded: 'Liste geladen.', fixed: 'Geändert – gilt für alle Geräte.',
      },
      p: {
        print: 'Drucken', copies: 'Kopien', duplex: 'Beidseitig',
        sheets: (n, c) => (n === 1 ? '1 Seite' : n + ' Seiten') + (c > 1 ? ' × ' + c : ''),
        sent: n => 'An ' + n + ' gesendet …', printing: n => n + ' druckt …', done: 'Gedruckt.',
        waiting: 'Wartet auf den Drucker – ist er eingeschaltet?', failed: 'Der Drucker hat den Auftrag nicht angenommen.',
        aborted: 'Der Druck wurde abgebrochen.', busy: 'Gerade erst gedruckt – einen Moment.',
        toomany: 'Zu viele Seiten für einen Auftrag (höchstens 120).',
      },
      vw: { back: 'Zurück', save: 'PDF sichern', saved: 'In den Downloads – von dort teilen oder drucken.' },
      w: { me: 'Ich', name: 'Name', sure: 'Löschen' },
      e: { p: 'Pinyin (auch guo4)', m: 'Bedeutung', reset: 'Zurücksetzen', ok: 'OK' },
      b: {
        ok: 'Einfügen', picked: n => n + ' gewählt', note: 'Zeichen nach Schuljahr. Ungeprüfte Sammlung, ohne Lektionen.', all: 'alle',
        src: { course: 'Kursbuch', school: 'Grundschule' }, vol: n => 'Band ' + n, keep: 'Sichern', edit: 'Zeichen eintragen',
        noteC: 'Leere Lektion: mit + die Zeichen aus dem Buch eintragen.',
      },
      li: { name: 'Name der Liste', save: 'Speichern', empty: 'Noch keine Liste gespeichert.', sure: 'Löschen' },
      credits: 'Quellen', creditsH: 'Daten und Schriften',
      creditsP: 'Alle Zeichen sind Vektorumrisse; das Blatt wird auf dem Raspberry Pi gesetzt.',
      creditsPL: 'Alle Zeichen sind Vektorumrisse; das Blatt wird in diesem Browser gesetzt, nichts wird hochgeladen.',
      schoolP: 'Die Schulbuchlisten sind eine ungeprüfte Sammlung aus dem Netz: je Band, ohne Lektionen.',
      open: 'Adresse',
    },
    en: {
      code: 'EN', html: 'en',
      modes: { strokes: 'Stroke order', trace: 'Tracing', text: 'Sentences', dictation: 'Dictation', quiz: 'Reading', blank: 'Blank' },
      unit: { char: 'Characters', word: 'Words' },
      books: 'Textbook', lists: 'Lists', sheet: 'Sheet', grid: 'Grid',
      l: {
        steps: 'Steps', trace: 'Grey', rows: 'Practice rows', dot: 'Start dot', radical: 'Radical',
        model: 'Model', fade: 'Fade', trace_rows: 'Grey rows', blank_rows: 'Empty rows',
        shuffle: 'Shuffle', answers: 'Answers', pages: 'Pages', pinyin_lines: 'Pinyin line',
        cols: 'Cell', gridk: 'Lines', theme: 'Colour', grey: 'Grey tone', pinyin: 'Pinyin',
        meaning: 'Meaning', name_line: 'Name, date', fill: 'Fill page', title: 'Title',
      },
      v: { cells: 'Cells', strip: 'Strip', none: 'off', all: 'all', half: 'half', off: 'off' },
      h: {
        steps: 'Each stroke in a cell of its own – or as a small strip above the row.',
        s_trace: 'This many grey characters to trace follow the stroke order.',
        rows: 'Extra rows for free writing per character.',
        dot: 'A dot marks where the new stroke begins.',
        radical: 'The radical in the black model in blue.',
        t_rows: 'Rows per character or word.',
        t_trace: 'How many cells of a row are printed in grey.',
        model: 'The first cell shows the character in black.',
        fade: 'The grey characters get lighter to the right.',
        trace_rows: 'Rows with the text in grey under each line.',
        blank_rows: 'Empty rows for copying under each line.',
        shuffle: 'Random order – switch off and on for a new one.',
        answers: 'Adds a page with the answers.',
        pages: 'Number of empty pages.',
        pinyin_lines: 'A narrow line for pinyin above each row.',
        cols: 'Size of one cell. 15 mm and up for beginners and children.',
        gridk: 'Guides: 田 cross, 米 with diagonals, 口 none, 回 inner box, 九 nine squares.',
        theme: 'Colour of the lines. Black for printers without colour.',
        grey: 'How dark the characters to trace are printed.',
        pinyin: 'Pinyin above the characters.',
        meaning: 'Language of the meaning next to the pinyin.',
        name_line: 'A line for name and date at the top right.',
        fill: 'Fill the rest of the last page with empty rows.',
        title: 'Heading on the sheet.',
        unit_char: 'Every character on its own.',
        unit_word: 'Words stay together – separate them with spaces.',
        text: 'Type or paste characters.',
        text_text: 'One sentence or verse per line.',
        chip: 'Tap to change pinyin and meaning – for every device.',
      },
      ph: { char: '你 好 中 文', word: '你好 朋友 老师', text: '床前明月光，\n疑是地上霜。' },
      st: {
        empty: 'Enter Chinese characters above.', chars: n => (n === 1 ? '1 character' : n + ' characters'), words: n => (n === 1 ? '1 word' : n + ' words'),
        pages: n => (n === 1 ? '1 page' : n + ' pages'), cut: 'cut to 40 pages',
        missing: z => z + ': not in the data, stays empty', noorder: z => z + ': no stroke order, whole shape only',
        offline: 'No connection to the Pi – trying again …', error: 'The Pi reports an error.',
        loading: 'Loading … the first time takes a little while.', errorL: 'The sheet could not be set – trying again …',
        saved: 'Saved.', loaded: 'List loaded.', fixed: 'Changed – for every device.',
      },
      p: {
        print: 'Print', copies: 'Copies', duplex: 'Two-sided',
        sheets: (n, c) => (n === 1 ? '1 page' : n + ' pages') + (c > 1 ? ' × ' + c : ''),
        sent: n => 'Sent to ' + n + ' …', printing: n => n + ' is printing …', done: 'Printed.',
        waiting: 'Waiting for the printer – is it switched on?', failed: 'The printer did not accept the job.',
        aborted: 'Printing was cancelled.', busy: 'Just printed – one moment.',
        toomany: 'Too many pages for one job (120 at most).',
      },
      vw: { back: 'Back', save: 'Save PDF', saved: 'In your downloads – share or print from there.' },
      w: { me: 'Me', name: 'Name', sure: 'Delete' },
      e: { p: 'Pinyin (guo4 works too)', m: 'Meaning', reset: 'Reset', ok: 'OK' },
      b: {
        ok: 'Insert', picked: n => n + ' picked', note: 'Characters by school year. Unverified collection, no lessons.', all: 'all',
        src: { course: 'Course book', school: 'Primary school' }, vol: n => 'Volume ' + n, keep: 'Save', edit: 'Enter characters',
        noteC: 'Empty lesson: tap + and type its characters from the book.',
      },
      li: { name: 'Name of the list', save: 'Save', empty: 'No list saved yet.', sure: 'Delete' },
      credits: 'Sources', creditsH: 'Data and fonts',
      creditsP: 'Every character is a vector outline; the sheet is set on the Raspberry Pi.',
      creditsPL: 'Every character is a vector outline; the sheet is set in this browser, nothing is uploaded.',
      schoolP: 'The textbook lists are an unverified collection from the web: per volume, without lessons.',
      open: 'Address',
    },
    zh: {
      code: '中', html: 'zh-Hans',
      modes: { strokes: '笔顺帖', trace: '描字帖', text: '句子', dictation: '看拼音写', quiz: '认读', blank: '空白格' },
      unit: { char: '字', word: '词' },
      books: '课本选字', lists: '我的字表', sheet: '内容', grid: '格子',
      l: {
        steps: '笔顺', trace: '描红', rows: '练习行', dot: '起笔点', radical: '部首',
        model: '范字', fade: '渐淡', trace_rows: '描红行', blank_rows: '空行',
        shuffle: '打乱', answers: '答案', pages: '页数', pinyin_lines: '拼音行',
        cols: '格子大小', gridk: '格线', theme: '颜色', grey: '灰度', pinyin: '拼音',
        meaning: '释义', name_line: '姓名日期', fill: '填满整页', title: '标题',
      },
      v: { cells: '分格', strip: '小条', none: '无', all: '全部', half: '一半', off: '无' },
      h: {
        steps: '每一笔占一格，或在行上方排成小条。',
        s_trace: '笔顺之后的描红字数。',
        rows: '每个字另加的空白练习行。',
        dot: '小圆点标出新笔画的起笔处。',
        radical: '范字的部首用蓝色。',
        t_rows: '每个字或词的行数。',
        t_trace: '一行里有多少格印成灰色。',
        model: '第一格是黑色范字。',
        fade: '灰色的字向右逐渐变淡。',
        trace_rows: '每行文字下面的描红行。',
        blank_rows: '每行文字下面的空行。',
        shuffle: '随机顺序，关掉再打开会重新打乱。',
        answers: '附一页答案。',
        pages: '空白页的数量。',
        pinyin_lines: '每行上方加一条拼音格。',
        cols: '一格的大小。初学者和孩子用 15 毫米以上。',
        gridk: '田字格、米字格、方格、回宫格、九宫格。',
        theme: '格线颜色。黑白打印机选黑色。',
        grey: '描红字的深浅。',
        pinyin: '字上方的拼音。',
        meaning: '拼音旁边释义的语言。',
        name_line: '右上角的姓名和日期。',
        fill: '最后一页剩下的地方用空行填满。',
        title: '字帖上的标题。',
        unit_char: '每个字单独练。',
        unit_word: '词语连在一起，用空格分开。',
        text: '输入或粘贴汉字。',
        text_text: '每行一句。',
        chip: '点一下可以改拼音和释义，所有设备通用。',
      },
      ph: { char: '你 好 中 文', word: '你好 朋友 老师', text: '床前明月光，\n疑是地上霜。' },
      st: {
        empty: '请在上面输入汉字。', chars: n => n + ' 个字', words: n => n + ' 个词',
        pages: n => n + ' 页', cut: '只保留前 40 页',
        missing: z => z + '：没有数据，留空', noorder: z => z + '：没有笔顺，只有整字',
        offline: '连不上树莓派，正在重试…', error: '树莓派出错了。',
        loading: '正在加载…第一次会久一点。', errorL: '字帖没有排好，正在重试…',
        saved: '已保存。', loaded: '已载入。', fixed: '已修改，所有设备通用。',
      },
      p: {
        print: '打印', copies: '份数', duplex: '双面',
        sheets: (n, c) => n + ' 页' + (c > 1 ? ' × ' + c : ''),
        sent: n => '已发送到 ' + n + ' …', printing: n => n + ' 正在打印…', done: '打印完成。',
        waiting: '正在等打印机——打印机开了吗？', failed: '打印机没有接受任务。',
        aborted: '打印被取消了。', busy: '刚刚打印过，请稍等。',
        toomany: '页数太多（一次最多 120 页）。',
      },
      vw: { back: '返回', save: '保存 PDF', saved: '在浏览器的下载里，可以从那里分享或打印。' },
      w: { me: '我', name: '名字', sure: '删除' },
      e: { p: '拼音（也可以写 guo4）', m: '释义', reset: '恢复', ok: '确定' },
      b: {
        ok: '加入', picked: n => '已选 ' + n + ' 个', note: '按年级的生字。未经核对的整理，没有分课。', all: '全选',
        src: { course: '课本', school: '小学语文' }, vol: n => '第' + n + '册', keep: '保存', edit: '输入生字',
        noteC: '还没有生字的课：点 +，照课本输入一次。',
      },
      li: { name: '字表名称', save: '保存', empty: '还没有保存的字表。', sure: '删除' },
      credits: '来源', creditsH: '数据和字体',
      creditsP: '所有汉字都是矢量轮廓，字帖在树莓派上生成。',
      creditsPL: '所有汉字都是矢量轮廓，字帖就在这个浏览器里生成，不会上传任何内容。',
      schoolP: '课本生字表来自网络整理，未经核对：只分册，不分课。',
      open: '地址',
    },
  };
  const LANGS = ['de', 'en', 'zh'];
  const MODES = ['strokes', 'trace', 'text', 'dictation', 'quiz', 'blank'];
  const MODE_ZI = { strokes: '笔', trace: '描', text: '句', dictation: '写', quiz: '读', blank: '格' };

  const DEFAULTS = {
    strokes: { cols: 11, steps: 'cells', trace: 2, rows: 1, dot: true, radical: false },
    trace: { cols: 11, rows: 1, trace: 'all', model: false, fade: false },
    text: { cols: 13, trace_rows: 1, blank_rows: 1 },
    dictation: { cols: 11, answers: false, shuffle: false },
    quiz: { cols: 11, answers: false, shuffle: false },
    blank: { cols: 11, pages: 1, pinyin_lines: false },
  };
  const COMMON = { grid: 'tian', theme: 'red', grey: 2, pinyin: true, meaning: 'de', title: '', name_line: false, fill: true, seed: 1 };

  // what the two option sheets hold, per kind of sheet
  const SHEET_CTL = {
    strokes: [
      { k: 'steps', t: 'seg', o: ['cells', 'strip', 'none'] },
      { k: 'trace', t: 'step', min: 0, max: 12, h: 's_trace' },
      { k: 'rows', t: 'step', min: 0, max: 6 },
      { k: 'dot', t: 'sw' },
      { k: 'radical', t: 'sw' },
    ],
    trace: [
      { k: 'rows', t: 'step', min: 1, max: 8, h: 't_rows' },
      { k: 'trace', t: 'seg', o: ['all', 'half', 3, 1], h: 't_trace' },
      { k: 'model', t: 'sw' },
      { k: 'fade', t: 'sw' },
    ],
    text: [
      { k: 'trace_rows', t: 'step', min: 0, max: 4 },
      { k: 'blank_rows', t: 'step', min: 0, max: 6 },
    ],
    dictation: [{ k: 'shuffle', t: 'sw' }, { k: 'answers', t: 'sw' }],
    quiz: [{ k: 'shuffle', t: 'sw' }, { k: 'answers', t: 'sw' }],
    blank: [{ k: 'pages', t: 'step', min: 1, max: 20 }, { k: 'pinyin_lines', t: 'sw' }],
  };
  const GRID_CTL = [
    { k: 'cols', t: 'size', mode: true },
    { k: 'grid', t: 'seg', o: ['tian', 'mi', 'fang', 'hui', 'jiu'], icon: 'grid', l: 'gridk', h: 'gridk', not: ['quiz'] },
    { k: 'theme', t: 'seg', o: ['red', 'green', 'black'], icon: 'theme' },
    { k: 'grey', t: 'seg', o: [1, 2, 3], icon: 'grey', not: ['blank', 'quiz', 'dictation'] },
    { k: 'pinyin', t: 'sw', not: ['blank', 'quiz', 'dictation'] },
    { k: 'meaning', t: 'seg', o: ['de', 'en', ''], not: ['blank', 'text'] },
    { k: 'name_line', t: 'sw' },
    { k: 'fill', t: 'sw', not: ['blank', 'quiz', 'dictation'] },
    { k: 'title', t: 'text' },
  ];
  const SWATCH = {
    theme: { red: '#d9463e', green: '#2f8f55', black: '#1a1a1a' },
    grey: { 1: '#d4d4d4', 2: '#bcbcbc', 3: '#a0a0a0' },
  };

  // ------------------------------------------------------------ state

  function fresh() {
    const lang = (navigator.language || 'de').toLowerCase().startsWith('zh') ? 'zh'
      : (navigator.language || 'de').toLowerCase().startsWith('de') ? 'de' : 'en';
    return {
      lang, meaningSet: false, duplex: false, printer: '', bookSrc: 'course', courseVol: 1, mode: 'strokes', text: '你 好 中 文', passage: '床前明月光，\n疑是地上霜。', unit: 'char',
      common: Object.assign({}, COMMON, { meaning: lang === 'en' ? 'en' : 'de' }),
      per: JSON.parse(JSON.stringify(DEFAULTS)),
    };
  }

  function load() {
    const s = fresh();
    try {
      const raw = JSON.parse(localStorage.getItem(keyOf(WHO)) || 'null');
      if (raw && typeof raw === 'object') {
        if (LANGS.includes(raw.lang)) s.lang = raw.lang;
        if (MODES.includes(raw.mode)) s.mode = raw.mode;
        if (typeof raw.text === 'string') s.text = raw.text;
        if (typeof raw.passage === 'string') s.passage = raw.passage;
        if (raw.unit === 'word' || raw.unit === 'char') s.unit = raw.unit;
        s.meaningSet = raw.meaningSet === true;
        s.duplex = raw.duplex === true;
        if (typeof raw.printer === 'string') s.printer = raw.printer;
        if (raw.bookSrc === 'school' || raw.bookSrc === 'course') s.bookSrc = raw.bookSrc;
        if (Number.isInteger(raw.courseVol)) s.courseVol = raw.courseVol;
        if (raw.common && typeof raw.common === 'object') {
          for (const k of Object.keys(COMMON)) if (k in raw.common) s.common[k] = raw.common[k];
        }
        if (raw.per && typeof raw.per === 'object') {
          for (const m of MODES) {
            if (raw.per[m] && typeof raw.per[m] === 'object') {
              for (const k of Object.keys(DEFAULTS[m])) if (k in raw.per[m]) s.per[m][k] = raw.per[m][k];
            }
          }
        }
      }
    } catch (e) { /* a broken store is the same as none */ }
    return s;
  }

  const S = load();
  let fixes = {};                         // corrections kept on the Pi, shared by every phone
  let last = null;                        // last answer from the Pi
  let saveTimer = 0;

  function save() {
    clearTimeout(saveTimer);
    saveTimer = setTimeout(() => {
      try { localStorage.setItem(keyOf(WHO), JSON.stringify(S)); } catch (e) { /* private mode */ }
    }, 200);
  }

  const t = () => T[S.lang];
  const get = c => (c.mode || !(c.k in COMMON) ? S.per[S.mode][c.k] : S.common[c.k]);
  function set(c, v) {
    if (c.mode || !(c.k in COMMON)) S.per[S.mode][c.k] = v; else S.common[c.k] = v;
  }

  // ------------------------------------------------------------ small DOM helpers

  function el(tag, props, ...kids) {
    const n = document.createElement(tag);
    if (props) {
      for (const [k, v] of Object.entries(props)) {
        if (v === null || v === undefined || v === false) continue;
        if (k === 'class') n.className = v;
        else if (k === 'text') n.textContent = v;
        else if (k === 'html') n.innerHTML = v;      // only ever our own SVG snippets
        else if (k.startsWith('on')) n.addEventListener(k.slice(2), v);
        else n.setAttribute(k, v === true ? '' : v);
      }
    }
    for (const kid of kids) if (kid !== null && kid !== undefined) n.append(kid);
    return n;
  }

  function gridIcon(kind) {
    const dash = 'stroke-dasharray="1.6 1.6"';
    let inner = '';
    if (kind === 'tian' || kind === 'mi') inner += `<path d="M11 3V19M3 11H19" ${dash}/>`;
    if (kind === 'mi') inner += `<path d="M3 3L19 19M19 3L3 19" ${dash}/>`;
    if (kind === 'hui') inner += `<rect x="7" y="7" width="8" height="8" ${dash}/>`;
    if (kind === 'jiu') inner += `<path d="M8.3 3V19M13.7 3V19M3 8.3H19M3 13.7H19" ${dash}/>`;
    return `<svg viewBox="0 0 22 22" fill="none" stroke="currentColor" stroke-width="1.1" aria-hidden="true">${inner}<rect x="3" y="3" width="16" height="16" stroke-width="1.5"/></svg>`;
  }

  // ------------------------------------------------------------ status line

  let hintTimer = 0;
  let baseStatus = { text: '', warn: false };

  function showStatus(text, warn) {
    for (const p of [$('#status'), $('#v-status')]) {     // the dock, and the full-screen view that covers it
      p.textContent = text;
      p.classList.toggle('warn', !!warn);
    }
  }
  function setBase(text, warn) {
    baseStatus = { text, warn: !!warn };
    if (!hintTimer) showStatus(text, warn);
  }
  function hint(text, ms, warn) {
    if (!text) return;
    clearTimeout(hintTimer);
    showStatus(text, warn);
    hintTimer = setTimeout(() => { hintTimer = 0; showStatus(baseStatus.text, baseStatus.warn); }, ms || 5000);
  }

  // ------------------------------------------------------------ building the fixed parts

  function buildModes() {
    const nav = $('#modes');
    nav.textContent = '';
    for (const m of MODES) {
      nav.append(el('button', {
        class: 'mode', type: 'button', 'data-mode': m, 'aria-pressed': String(S.mode === m),
        onclick: () => { if (S.mode !== m) { S.mode = m; modeChanged(); } },
      }, el('b', { text: MODE_ZI[m], lang: 'zh-Hans' }), el('span', { text: t().modes[m] })));
    }
  }

  function control(c) {
    const L = t();
    const row = el('div', { class: 'ctl' });
    const hintKey = c.h || c.k;
    const say = () => hint(L.h[hintKey]);
    row.append(el('span', { class: 'lab', text: L.l[c.l || c.k] }));
    const cur = get(c);
    if (c.t === 'sw') {
      const b = el('button', {
        class: 'sw-btn', type: 'button', role: 'switch', 'aria-checked': String(!!cur), 'aria-pressed': String(!!cur),
        'aria-label': L.l[c.l || c.k],
        onclick: () => {
          const v = !get(c);
          set(c, v);
          if (c.k === 'shuffle' && v) S.common.seed = 1 + Math.floor(Math.random() * 999999);
          b.setAttribute('aria-pressed', String(v));
          b.setAttribute('aria-checked', String(v));
          say(); changed();
        },
      });
      row.append(b);
    } else if (c.t === 'step' || c.t === 'size') {
      const size = c.t === 'size';
      const min = size ? 6 : c.min;
      const max = size ? 20 : c.max;
      const out = el('output');
      const less = el('button', { type: 'button', text: '−', 'aria-label': '−' });
      const more = el('button', { type: 'button', text: '+', 'aria-label': '+' });
      const paint = () => {
        const v = Number(get(c));
        out.textContent = size ? (CELL_W / v).toFixed(v > 12 ? 1 : 0).replace('.', S.lang === 'de' ? ',' : '.') + ' mm' : String(v);
        // for the cell size "+" means larger cells, that is fewer columns
        less.disabled = size ? v >= max : v <= min;
        more.disabled = size ? v <= min : v >= max;
      };
      const bump = d => () => {
        const v = Math.max(min, Math.min(max, Number(get(c)) + (size ? -d : d)));
        set(c, v); paint(); say(); changed();
      };
      less.addEventListener('click', bump(-1));
      more.addEventListener('click', bump(1));
      paint();
      row.append(el('div', { class: 'step' }, less, out, more));
    } else if (c.t === 'seg') {
      const seg = el('div', { class: 'seg', role: 'group', 'aria-label': L.l[c.l || c.k] });
      for (const o of c.o) {
        let kid;
        let label;
        if (c.icon === 'grid') { kid = { html: gridIcon(o) }; label = { tian: '田', mi: '米', fang: '口', hui: '回', jiu: '九' }[o]; }
        else if (c.icon) { kid = {}; label = String(o); }
        else if (c.k === 'meaning') { kid = { text: o === '' ? L.v.off : o.toUpperCase() }; }
        else { kid = { text: typeof o === 'number' ? String(o) : L.v[o] }; }
        const b = el('button', Object.assign({
          type: 'button', 'aria-pressed': String(String(cur) === String(o)), 'aria-label': label,
          onclick: () => {
            set(c, o);
            if (c.k === 'meaning') S.meaningSet = true;
            for (const x of seg.children) x.setAttribute('aria-pressed', String(x === b));
            say(); changed();
          },
        }, kid));
        if (c.icon && c.icon !== 'grid') b.append(el('span', { class: 'sw', style: 'background:' + SWATCH[c.icon][o] }));
        seg.append(b);
      }
      row.append(seg);
    } else if (c.t === 'text') {
      const inp = el('input', { type: 'text', maxlength: '80', autocomplete: 'off', 'aria-label': L.l[c.k] });
      inp.value = cur || '';
      inp.addEventListener('input', () => { set(c, inp.value); changed(true); });
      inp.addEventListener('focus', say);
      row.append(inp);
    }
    return row;
  }

  function buildControls() {
    const a = $('#c-sheet');
    const b = $('#c-grid');
    a.textContent = '';
    b.textContent = '';
    for (const c of SHEET_CTL[S.mode]) a.append(control(c));
    for (const c of GRID_CTL) if (!(c.not && c.not.includes(S.mode))) b.append(control(c));
  }

  function buildUnit() {
    const box = $('#unit');
    box.textContent = '';
    box.hidden = !['trace', 'dictation', 'quiz'].includes(S.mode);
    for (const u of ['char', 'word']) {
      const b = el('button', {
        type: 'button', text: t().unit[u], 'aria-pressed': String(S.unit === u),
        onclick: () => {
          S.unit = u;
          for (const x of box.children) x.setAttribute('aria-pressed', String(x === b));
          paintText(); hint(t().h['unit_' + u]); changed();
        },
      });
      box.append(b);
    }
  }

  function paintText() {
    const ta = $('#text');
    const isText = S.mode === 'text';
    const want = isText ? S.passage : S.text;
    if (ta.value !== want) ta.value = want;
    ta.placeholder = isText ? t().ph.text : (S.unit === 'word' && S.mode !== 'strokes' ? t().ph.word : t().ph.char);
    ta.rows = isText ? 2 : 1;
    $('#btn-clear').hidden = !want;
    grow();
  }

  function grow() {
    const ta = $('#text');
    ta.style.height = 'auto';
    ta.style.height = Math.min(ta.scrollHeight + 2, Math.round(window.innerHeight * 0.34)) + 'px';
  }

  function paintWords() {
    const L = t();
    document.documentElement.lang = L.html;
    $('#lang').textContent = L.code;
    $('#btn-books').textContent = L.books;
    $('#btn-lists').textContent = L.lists;
    $('#tab-sheet').textContent = L.sheet;
    $('#tab-grid').textContent = L.grid;
    $('#btn-credits').textContent = L.credits;
    $('#e-lp').textContent = L.e.p;
    $('#e-lm').textContent = L.e.m;
    $('#e-reset').textContent = L.e.reset;
    $('#e-ok').textContent = L.e.ok;
    $('#b-ok').textContent = L.b.ok;
    $('#l-name').placeholder = L.li.name;
    $('#l-save').textContent = L.li.save;
    $('#modes').setAttribute('aria-label', L.sheet);
    $('#btn-print').setAttribute('aria-label', L.p.print);
    $('#p-ok').textContent = L.p.print;
    $('#v-back').textContent = L.vw.back;
    $('#v-save').textContent = L.vw.save;
    $('#v-print-l').textContent = L.p.print;
    buildModes();
    buildUnit();
    buildControls();
    paintText();
    paintAddr();
  }

  function modeChanged() {
    for (const b of $('#modes').children) b.setAttribute('aria-pressed', String(b.dataset.mode === S.mode));
    const cur = $('#modes [aria-pressed="true"]');
    if (cur && cur.scrollIntoView) cur.scrollIntoView({ block: 'nearest', inline: 'center', behavior: 'smooth' });
    $('#content').hidden = S.mode === 'blank';
    $('#btn-books').hidden = S.mode === 'text' || !bookSources().length;
    buildUnit();
    buildControls();
    paintText();
    changed();
  }

  // ------------------------------------------------------------ talking to the Pi

  let seq = 0;
  let ctrl = null;
  let debounce = 0;
  let retry = 0;
  let retryDelay = 1500;
  let current = Promise.resolve();        // the render that is under way, for whoever must wait for it

  function spec() {
    const opts = Object.assign({}, S.common, S.per[S.mode], { lang: S.lang });
    return { mode: S.mode, text: S.mode === 'text' ? S.passage : S.text, unit: S.unit, over: fixes, opts };
  }

  function changed(slow) {
    save();
    clearTimeout(debounce);
    debounce = setTimeout(() => { debounce = 0; current = render(); }, slow ? 380 : 60);
  }

  async function render() {
    clearTimeout(retry);
    const my = ++seq;
    if (ctrl) ctrl.abort();
    ctrl = new AbortController();
    $('#pages').classList.add('busy');
    let res;
    try {
      const r = await api('api/sheet', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(spec()), signal: ctrl.signal,
      });
      if (!r.ok) throw new Error('http ' + r.status);
      res = await r.json();
    } catch (e) {
      if (e.name === 'AbortError' || my !== seq) return;
      const http = String(e.message).startsWith('http');
      setBase(LOCAL ? t().st.errorL : http ? t().st.error : t().st.offline, true);
      $('#pages').classList.remove('busy');
      retry = setTimeout(render, retryDelay);
      retryDelay = Math.min(retryDelay * 1.6, 9000);
      return;
    }
    if (my !== seq) return;
    retryDelay = 1500;
    last = res;
    paintPages(res);
    paintChips(res);
    paintStatus(res);
    const a = $('#pdf');
    const has = S.mode === 'blank' || res.items.length > 0;
    if (has) { a.href = LOCAL ? '#' : res.pdf.replace(/^\//, ''); a.setAttribute('aria-disabled', 'false'); }
    else { a.removeAttribute('href'); a.setAttribute('aria-disabled', 'true'); }
    paintPrintBtn();
    $('#pages').classList.remove('busy');
  }

  let lazy = null;

  function paintPages(res) {
    const box = $('#pages');
    if (lazy) lazy.disconnect();
    lazy = 'IntersectionObserver' in window ? new IntersectionObserver(entries => {
      for (const en of entries) {
        if (!en.isIntersecting) continue;
        lazy.unobserve(en.target);
        loadPage(en.target, res.id);
      }
    }, { rootMargin: '600px 0px' }) : null;
    while (box.children.length > res.pages) box.lastChild.remove();
    for (let i = 0; i < res.pages; i++) {
      let div = box.children[i];
      if (!div) { div = el('div', { class: 'page' }); box.append(div); }
      div.dataset.n = String(i);
      if (i < res.svg.length) {
        div.innerHTML = res.svg[i];
      } else {
        div.textContent = '';
        if (lazy) lazy.observe(div); else loadPage(div, res.id);
      }
    }
  }

  async function loadPage(div, id) {
    try {
      const r = await api('api/sheet/' + id + '/svg/' + div.dataset.n);
      if (!r.ok) return;
      const svg = await r.text();
      if (last && last.id === id && div.isConnected) div.innerHTML = svg;
    } catch (e) { /* the next render brings it */ }
  }

  function paintChips(res) {
    const box = $('#chips');
    box.textContent = '';
    if (S.mode === 'blank') return;
    const max = 48;
    res.items.slice(0, max).forEach((it, i) => {
      const b = el('button', {
        class: 'chip' + (it.edited ? ' edited' : '') + (it.missing.length ? ' missing' : ''), type: 'button',
        style: 'animation-delay:' + Math.min(i * 12, 240) + 'ms',
        onclick: () => openEdit(it),
      }, el('b', { text: it.t, lang: 'zh-Hans' }), el('i', { text: it.p }));
      box.append(b);
    });
    if (res.items.length > max) box.append(el('span', { class: 'chip more', text: '+' + (res.items.length - max) }));
  }

  function paintStatus(res) {
    const L = t().st;
    if (S.mode !== 'blank' && !res.items.length) return setBase(L.empty, false);
    const missing = [];
    const noorder = [];
    for (const it of res.items) { missing.push(...it.missing); noorder.push(...it.noorder); }
    if (missing.length) return setBase(L.missing(missing.slice(0, 6).join(' ')), true);
    if (noorder.length && S.mode === 'strokes') return setBase(L.noorder(noorder.slice(0, 6).join(' ')), true);
    const parts = [];
    if (S.mode !== 'blank') {
      const wordy = S.unit === 'word' && S.mode !== 'strokes' && S.mode !== 'text';
      const n = S.mode === 'text' ? (S.passage.match(/[\u3400-\u9fff]/g) || []).length : res.items.length;
      parts.push(wordy ? L.words(n) : L.chars(n));
    }
    parts.push(L.pages(res.pages));
    if (res.truncated) parts.push(L.cut);
    parts.push('A4');
    setBase(parts.join(' · '), res.truncated);
  }

  // ------------------------------------------------------------ drawers

  let openModal = null;

  function closeOpt() {
    for (const d of document.querySelectorAll('.drawer.opt.open')) d.classList.remove('open');
    for (const b of document.querySelectorAll('.tab')) b.setAttribute('aria-expanded', 'false');
  }
  function toggleOpt(id) {
    const d = document.getElementById(id);
    const was = d.classList.contains('open');
    closeOpt();
    if (!was) {
      d.classList.add('open');
      document.querySelector(`.tab[data-drawer="${id}"]`).setAttribute('aria-expanded', 'true');
    }
  }
  function showModal(id) {
    closeOpt();
    if (openModal) hideModal();
    const d = document.getElementById(id);
    d.hidden = false;
    $('#scrim').hidden = false;
    void d.offsetHeight;                   // so the slide-in runs
    d.classList.add('open');
    openModal = d;
  }
  function hideModal() {
    const d = openModal;
    if (!d) return;
    openModal = null;
    d.classList.remove('open');
    $('#scrim').hidden = true;
    setTimeout(() => { if (openModal !== d) d.hidden = true; }, 300);
    if (document.activeElement && d.contains(document.activeElement)) document.activeElement.blur();
  }

  // ------------------------------------------------------------ editor for one item

  let editing = null;

  function openEdit(it) {
    editing = it;
    const zi = $('#e-zi');
    zi.textContent = it.t;
    zi.classList.toggle('long', it.t.length > 2);
    $('#e-p').value = it.p;
    $('#e-m').value = it.m || '';
    const alts = $('#e-alts');
    alts.textContent = '';
    for (const a of it.alts) {
      if (a === it.p) continue;
      alts.append(el('button', { type: 'button', text: a, onclick: () => { $('#e-p').value = a; } }));
    }
    $('#e-reset').disabled = !fixes[it.t];
    showModal('d-edit');
  }

  async function sendFix(body) {
    try {
      const r = await api('api/fixes', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
      if (!r.ok) throw new Error('http');
      fixes = (await r.json()).fixes || {};
      hint(t().st.fixed, 3500);
    } catch (e) {
      // keep it for this phone at least; the next successful save sends the Pi's own set back
      if (body.p || typeof body.m === 'string') fixes[body.t] = Object.assign({}, body.p ? { p: body.p } : {}, typeof body.m === 'string' ? { m: body.m } : {});
      else delete fixes[body.t];
      hint(t().st.offline, 3500);
    }
    render();
  }

  // ------------------------------------------------------------ the finished sheet, full screen
  //
  // On a phone the PDF button does not leave the app: a PDF opened in a browser tab
  // has no way back that everybody finds. The pages are shown here instead, with a
  // Back button; the file itself is a download, the Pi's printer one tap away.

  let viewing = false;
  let vLazy = null;

  function openViewer() {
    if (!last || viewing) return;
    const view = $('#viewer');
    const box = $('#v-pages');
    const res = last;
    box.textContent = '';
    if (vLazy) vLazy.disconnect();
    vLazy = 'IntersectionObserver' in window ? new IntersectionObserver(entries => {
      for (const en of entries) {
        if (!en.isIntersecting) continue;
        vLazy.unobserve(en.target);
        loadPage(en.target, res.id);
      }
    }, { root: view, rootMargin: '800px 0px' }) : null;
    for (let i = 0; i < res.pages; i++) {
      const div = el('div', { class: 'page', 'data-n': String(i) });
      if (i < res.svg.length) div.innerHTML = res.svg[i];
      else if (vLazy) vLazy.observe(div);
      else loadPage(div, res.id);
      box.append(div);
    }
    $('#v-info').textContent = t().st.pages(res.pages) + ' · A4';
    const a = $('#v-save');
    a.setAttribute('download', res.name + '.pdf');
    if (LOCAL) {                          // no server to ask for the file: it is made here, now
      a.removeAttribute('href');
      a.setAttribute('aria-disabled', 'true');
      window.JWLocal.pdf(res.id).then(url => {
        if (!viewing || !last || last.id !== res.id) return;
        a.href = url;
        a.setAttribute('aria-disabled', 'false');
      }, () => hint(t().st.errorL, 6000, true));
    } else {
      a.href = res.pdf.replace(/^\//, '') + '?dl=1';
      a.setAttribute('aria-disabled', 'false');
    }
    $('#v-print').hidden = !printers.length;
    closeOpt();
    view.hidden = false;
    view.scrollTop = 0;
    document.documentElement.classList.add('viewing');
    viewing = true;
    // the phone's own Back (button, edge swipe) closes the view too
    try { history.pushState({ zitieView: true }, ''); } catch (e) { /* no history, no harm */ }
  }

  function closeViewer(fromHistory) {
    if (!viewing) return;
    viewing = false;
    if (openModal) hideModal();
    $('#viewer').hidden = true;
    document.documentElement.classList.remove('viewing');
    if (!fromHistory && history.state && history.state.zitieView) history.back();
  }

  // ------------------------------------------------------------ printing on the Pi's printer

  let printers = [];
  let defaultPrinter = '';
  let copies = 1;
  let jobTimer = 0;

  function paintPrintBtn() {
    const has = !!last && (S.mode === 'blank' || last.items.length > 0);
    $('#btn-print').hidden = !(printers.length && has);
  }

  function chosenPrinter() {
    return printers.find(p => p.name === S.printer) || printers.find(p => p.name === defaultPrinter) || printers[0];
  }

  function paintPrint() {
    const L = t().p;
    const pr = chosenPrinter();
    $('#p-name').textContent = pr.label;
    const list = $('#p-list');
    list.textContent = '';
    list.hidden = printers.length < 2;
    if (printers.length > 1) {
      for (const p of printers) {
        list.append(el('button', {
          type: 'button', text: p.label, 'aria-pressed': String(p === pr),
          onclick: () => { S.printer = p.name; save(); paintPrint(); },
        }));
      }
    }
    const box = $('#p-ctl');
    box.textContent = '';
    const less = el('button', { type: 'button', text: '−', 'aria-label': '−', onclick: () => { copies = Math.max(1, copies - 1); paintPrint(); } });
    const more = el('button', { type: 'button', text: '+', 'aria-label': '+', onclick: () => { copies = Math.min(10, copies + 1); paintPrint(); } });
    less.disabled = copies <= 1;
    more.disabled = copies >= 10 || last.pages * (copies + 1) > 120;
    box.append(el('div', { class: 'ctl' }, el('span', { class: 'lab', text: L.copies }),
      el('div', { class: 'step' }, less, el('output', { text: String(copies) }), more)));
    if (pr.duplex && last.pages > 1) {
      const b = el('button', {
        class: 'sw-btn', type: 'button', role: 'switch', 'aria-checked': String(!!S.duplex), 'aria-pressed': String(!!S.duplex),
        'aria-label': L.duplex,
        onclick: () => { S.duplex = !S.duplex; save(); paintPrint(); },
      });
      box.append(el('div', { class: 'ctl' }, el('span', { class: 'lab', text: L.duplex }), b));
    }
    $('#p-count').textContent = L.sheets(last.pages, copies);
    $('#p-ok').disabled = last.pages * copies > 120;
  }

  async function openPrint() {
    // print what is typed, not what was typed a moment ago
    if (debounce) { clearTimeout(debounce); debounce = 0; current = render(); }
    await current;
    if (!last || !printers.length) return;
    copies = 1;
    paintPrint();
    showModal('d-print');
  }

  async function sendPrint() {
    const L = t().p;
    const pr = chosenPrinter();
    const body = { id: last.id, printer: pr.name, copies, duplex: !!(S.duplex && pr.duplex && last.pages > 1) };
    $('#p-ok').disabled = true;
    hideModal();
    hint(L.sent(pr.label), 8000);
    let r;
    let data;
    try {
      r = await api('api/print', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
      data = await r.json();
    } catch (e) {
      return hint(t().st.offline, 6000, true);
    }
    if (!r.ok) return hint(L[{ busy: 'busy', 'too-many': 'toomany' }[data.error] || 'failed'], 7000, true);
    watchJob(data.job, pr.label, Date.now());
  }

  // follow the job for two minutes, so the status line can say "printed" or "is the printer on?"
  function watchJob(job, label, since) {
    clearTimeout(jobTimer);
    const tick = async () => {
      const L = t().p;
      let d = null;
      try {
        const r = await api('api/print/' + encodeURIComponent(job));
        if (r.ok) d = await r.json();
      } catch (e) { /* asked again in a moment */ }
      const age = Date.now() - since;
      if (d && d.state === 'completed') return hint(L.done, 6000);
      if (d && (d.state === 'canceled' || d.state === 'aborted')) return hint(L.aborted, 8000, true);
      if ((d && (d.waiting || d.state === 'stopped')) || age > 45000) hint(L.waiting, 6000, true);
      else hint(L.printing(label), 6000);
      if (age < 120000) jobTimer = setTimeout(tick, 2500);
    };
    jobTimer = setTimeout(tick, 1500);
  }

  // ------------------------------------------------------------ textbook picker

  let books = null;       // the primary-school volumes: characters per volume
  let courses = [];       // course books: volumes, lessons, and what each lesson teaches
  let bookAt = 0;
  let typing = 0;        // the lesson whose characters are being typed in
  const picked = new Set();
  const NUM = ['', '一', '二', '三', '四', '五', '六'];

  function bookSources() {
    const s = [];
    if (courses.length) s.push('course');
    if (books) s.push('school');
    return s;
  }

  function paintBooks(keepScroll) {
    const L = t().b;
    const drawer = $('#d-books');
    const y = drawer.scrollTop;
    const srcs = bookSources();
    if (!srcs.includes(S.bookSrc)) S.bookSrc = srcs[0];
    const kind = $('#b-kind');
    kind.textContent = '';
    kind.hidden = srcs.length < 2;
    for (const s of srcs) {
      kind.append(el('button', {
        type: 'button', text: L.src[s], 'aria-pressed': String(s === S.bookSrc),
        onclick: () => { S.bookSrc = s; save(); typing = 0; paintBooks(); },
      }));
    }
    if (S.bookSrc === 'course') paintCourse(); else paintSchool();
    drawer.scrollTop = keepScroll ? y : 0;
    countBooks();
    const f = $('#b-lessons .kinput');
    if (f) { f.focus(); f.setSelectionRange(f.value.length, f.value.length); }
  }

  // one chip to tap: a character, or a word of two to four
  function pickChip(it) {
    const n = Array.from(it).length;
    const z = el('button', {
      class: 'zi' + (n > 1 ? ' w' + Math.min(n, 4) : ''), type: 'button', text: it, lang: 'zh-Hans', 'aria-pressed': String(picked.has(it)),
      onclick: () => {
        if (picked.has(it)) picked.delete(it); else picked.add(it);
        z.setAttribute('aria-pressed', String(picked.has(it)));
        countBooks();
      },
    });
    return z;
  }

  function paintCourse() {
    const L = t().b;
    const c = courses[0];
    const v = c.volumes.find(x => x.vol === S.courseVol) || c.volumes[0];
    const terms = $('#b-terms');
    terms.textContent = '';
    for (const x of c.volumes) {
      terms.append(el('button', {
        type: 'button', text: String(x.vol), 'aria-pressed': String(x === v), 'aria-label': L.vol(x.vol),
        onclick: () => { S.courseVol = x.vol; save(); typing = 0; paintBooks(); },
      }));
    }
    const box = $('#b-lessons');
    box.textContent = '';
    for (const le of v.lessons) {
      const items = le.items ? le.items.split(' ') : [];
      const grid = el('div', { class: 'zis' });
      const all = el('button', {
        class: 'zall', type: 'button', text: String(le.no), 'aria-label': L.all, disabled: !items.length,
        onclick: () => {
          const every = items.every(it => picked.has(it));
          for (const it of items) { if (every) picked.delete(it); else picked.add(it); }
          for (const z of grid.children) z.setAttribute('aria-pressed', String(picked.has(z.textContent)));
          countBooks();
        },
      });
      const edit = el('button', {
        class: 'kedit' + (items.length ? '' : ' add'), type: 'button', text: items.length ? '✎' : '+', 'aria-label': L.edit,
        onclick: () => { typing = typing === le.no ? 0 : le.no; paintBooks(true); },
      });
      const row = el('div', { class: 'zgroup' },
        el('div', { class: 'khead' }, all, el('span', { class: 'ktitle', lang: 'zh-Hans', text: le.title }), edit));
      if (typing === le.no) {
        const inp = el('input', {
          class: 'kinput', type: 'text', lang: 'zh-Hans', value: le.items, placeholder: '生 刀 这 笔',
          autocomplete: 'off', autocapitalize: 'off', autocorrect: 'off', spellcheck: 'false', maxlength: '400', enterkeyhint: 'done',
        });
        const keep = () => saveLesson(c.id, v.vol, le.no, inp.value);
        // Enter that only picks a character on a Chinese keyboard is not "done"
        inp.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.isComposing && e.keyCode !== 229) { e.preventDefault(); keep(); } });
        row.append(el('div', { class: 'kform' }, inp, el('button', { class: 'chipbtn solid', type: 'button', text: L.keep, onclick: keep })));
      } else if (items.length) {
        for (const it of items) grid.append(pickChip(it));
        row.append(grid);
      }
      box.append(row);
    }
  }

  // the characters of a lesson, typed in once from the book, kept on the Pi for every phone
  async function saveLesson(course, vol, no, items) {
    try {
      const r = await api('api/courses', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ course, vol, no, items }),
      });
      const d = await r.json();
      if (!r.ok) throw new Error(d.error || 'failed');
      courses = d.courses || courses;
      typing = 0;
      paintBooks(true);
    } catch (e) {
      $('#b-count').textContent = t().st.offline;
    }
  }

  function paintSchool() {
    const L = t().b;
    const terms = $('#b-terms');
    terms.textContent = '';
    books.forEach((b, i) => {
      terms.append(el('button', {
        type: 'button', lang: 'zh-Hans', text: (NUM[b.grade] || b.grade) + (b.term === 1 ? '上' : '下'),
        'aria-pressed': String(i === bookAt), 'aria-label': b.lesson,
        onclick: () => { bookAt = i; paintBooks(); },
      }));
    });
    const box = $('#b-lessons');
    box.textContent = '';
    const chars = Array.from(books[bookAt].chars);
    for (let i = 0; i < chars.length; i += 20) {
      const part = chars.slice(i, i + 20);
      const grid = el('div', { class: 'zis' });
      const all = el('button', {
        class: 'zall', type: 'button', text: (i + 1) + '–' + (i + part.length),
        onclick: () => {
          const every = part.every(ch => picked.has(ch));
          for (const ch of part) { if (every) picked.delete(ch); else picked.add(ch); }
          for (const z of grid.children) z.setAttribute('aria-pressed', String(picked.has(z.textContent)));
          countBooks();
        },
      });
      for (const ch of part) {
        const z = el('button', {
          class: 'zi', type: 'button', text: ch, lang: 'zh-Hans', 'aria-pressed': String(picked.has(ch)),
          onclick: () => {
            if (picked.has(ch)) picked.delete(ch); else picked.add(ch);
            z.setAttribute('aria-pressed', String(picked.has(ch)));
            countBooks();
          },
        });
        grid.append(z);
      }
      box.append(el('div', { class: 'zgroup' }, all, grid));
    }
    void L;
  }

  function countBooks() {
    const L = t().b;
    $('#b-count').textContent = picked.size ? L.picked(picked.size) : S.bookSrc === 'course' ? L.noteC : L.note;
    $('#b-ok').disabled = !picked.size;
  }

  function insertPicked() {
    const chars = new Set(Array.from(S.text));
    const words = new Set(S.text.split(/\s+/));
    const add = Array.from(picked).filter(it => (Array.from(it).length === 1 ? !chars.has(it) : !words.has(it)));
    const base = S.text.trim();
    S.text = (base ? base + ' ' : '') + add.join(' ');
    picked.clear();
    hideModal();
    paintText();
    changed();
  }

  // ------------------------------------------------------------ who is learning
  //
  // Profiles, no passwords: a name to tap. Saved lists and corrections belong to a
  // profile (on the Pi, or in this browser in the online version); the settings of
  // the sheet are kept per profile on each device.

  let profiles = [{ id: 1, name: '' }];
  let renaming = 0;
  const whoName = p => p.name || t().w.me;

  function paintWho() {
    const me = profiles.find(p => p.id === WHO) || profiles[0];
    $('#who').textContent = whoName(me);
    $('#who').setAttribute('aria-label', t().w.name + ': ' + whoName(me));
    $('#w-name').placeholder = t().w.name;
    const box = $('#w-list');
    box.textContent = '';
    for (const p of profiles) {
      const row = el('div', { class: 'lesson saved who-row', 'aria-pressed': String(p.id === WHO) });
      if (renaming === p.id) {
        const inp = el('input', { class: 'kinput', type: 'text', value: p.name, maxlength: '24', autocomplete: 'off', enterkeyhint: 'done', placeholder: t().w.name });
        const keep = () => nameProfile(p.id, inp.value);
        inp.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.isComposing && e.keyCode !== 229) { e.preventDefault(); keep(); } });
        row.append(el('div', { class: 'kform' }, inp, el('button', { class: 'chipbtn solid', type: 'button', text: 'OK', onclick: keep })));
      } else {
        const del = el('button', { class: 'del', type: 'button', text: '×', 'aria-label': t().w.sure });
        del.addEventListener('click', () => {
          if (!del.classList.contains('sure')) {             // lists and corrections go with it: ask twice
            del.classList.add('sure');
            del.textContent = t().w.sure;
            setTimeout(() => { if (del.isConnected) { del.classList.remove('sure'); del.textContent = '×'; } }, 3500);
            return;
          }
          dropProfile(p.id);
        });
        row.append(
          el('button', { class: 'pick', type: 'button', onclick: () => chooseProfile(p.id) }, el('strong', { text: whoName(p) })),
          el('button', { class: 'del', type: 'button', text: '✎', 'aria-label': t().w.name, onclick: () => { renaming = p.id; paintWho(); } }));
        if (profiles.length > 1) row.append(del);          // the last profile stays
      }
      box.append(row);
    }
    const f = box.querySelector('.kinput');
    if (f) { f.focus(); f.setSelectionRange(f.value.length, f.value.length); }
  }

  async function chooseProfile(id, forget) {
    hideModal();
    if (id === WHO) return;
    clearTimeout(saveTimer);
    const was = { lang: S.lang, meaning: S.common.meaning, meaningSet: S.meaningSet };
    try {
      if (forget) localStorage.removeItem(keyOf(WHO)); else localStorage.setItem(keyOf(WHO), JSON.stringify(S));
      localStorage.setItem('zitie.who', String(id));
    } catch (e) { /* private mode */ }
    WHO = id;
    let known = false;
    try { known = localStorage.getItem(keyOf(id)) !== null; } catch (e) { /* private mode */ }
    const mine = load();
    if (!known) { mine.lang = was.lang; mine.common.meaning = was.meaning; mine.meaningSet = was.meaningSet; }
    for (const k of Object.keys(S)) delete S[k];
    Object.assign(S, mine);
    fixes = {};
    lists = [];
    try { const r = await api('api/fixes'); if (r.ok) fixes = (await r.json()).fixes || {}; } catch (e) { /* the sheet comes without them */ }
    paintWords();
    modeChanged();
    paintWho();
    try { const r = await api('api/lists'); if (r.ok) lists = (await r.json()).lists || []; } catch (e) { /* asked again when opened */ }
  }

  async function sendProfile(path, init) {
    try {
      const r = await api(path, init);
      const d = await r.json();
      if (!r.ok) return null;
      profiles = d.profiles || profiles;
      return d;
    } catch (e) { hint(t().st.offline, 5000, true); return null; }
  }
  const asJson = body => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });

  async function addProfile() {
    const inp = $('#w-name');
    const name = inp.value.trim();
    if (!name) { inp.focus(); return; }
    const d = await sendProfile('api/profiles', asJson({ name }));
    if (!d) return;
    inp.value = '';
    chooseProfile(d.id);
  }

  async function nameProfile(id, name) {
    await sendProfile('api/profiles', asJson({ id, name: name.trim() }));
    renaming = 0;
    paintWho();
  }

  async function dropProfile(id) {
    const d = await sendProfile('api/profiles/' + id, { method: 'DELETE' });
    if (!d) return;
    if (id === WHO) chooseProfile(profiles[0].id, true);
    else { try { localStorage.removeItem(keyOf(id)); } catch (e) { /* private mode */ } paintWho(); }
  }

  // ------------------------------------------------------------ saved lists

  let lists = [];

  function paintLists() {
    const L = t().li;
    const box = $('#l-items');
    box.textContent = '';
    if (!lists.length) box.append(el('p', { class: 'empty', text: L.empty }));
    for (const li of lists) {
      const del = el('button', { class: 'del', type: 'button', text: '×', 'aria-label': L.sure });
      del.addEventListener('click', async () => {
        if (!del.classList.contains('sure')) {
          del.classList.add('sure');
          del.textContent = L.sure;
          setTimeout(() => { if (del.isConnected) { del.classList.remove('sure'); del.textContent = '×'; } }, 3500);
          return;
        }
        try {
          const r = await api('api/lists/' + li.id, { method: 'DELETE' });
          if (r.ok) { lists = (await r.json()).lists; paintLists(); }
        } catch (e) { hint(t().st.offline); }
      });
      const pick = el('button', {
        class: 'pick', type: 'button',
        onclick: () => {
          if (/\n/.test(li.text) && S.mode === 'text') S.passage = li.text;
          else if (S.mode === 'text') S.passage = li.text;
          else S.text = li.text;
          hideModal(); paintText(); hint(t().st.loaded, 2500); changed();
        },
      }, el('strong', { text: li.name }), el('span', { text: li.text.replace(/\s+/g, ' ').slice(0, 60), lang: 'zh-Hans' }));
      box.append(el('div', { class: 'lesson saved' }, pick, del));
    }
    paintSave();
  }

  function paintSave() {
    const cur = (S.mode === 'text' ? S.passage : S.text).trim();
    $('#l-save').disabled = !cur || !$('#l-name').value.trim();
  }

  async function saveList() {
    const name = $('#l-name').value.trim();
    const text = (S.mode === 'text' ? S.passage : S.text).trim();
    if (!name || !text) return;
    try {
      const r = await api('api/lists', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name, text }) });
      if (!r.ok) throw new Error('http');
      lists = (await r.json()).lists;
      $('#l-name').value = '';
      paintLists();
    } catch (e) { hint(t().st.offline); }
  }

  // ------------------------------------------------------------ address and credits

  let info = null;

  function paintAddr() {
    const box = $('#addr');
    box.textContent = '';
    if (!info) return;
    const port = info.port && info.port !== 80 ? ':' + info.port : '';
    const seen = new Set();
    const names = [location.host];
    for (const a of info.addresses || []) names.push(a + port);
    for (const n of names) {
      if (!n || seen.has(n)) continue;
      seen.add(n);
      if (box.childNodes.length) box.append(' · ');
      box.append(n);
    }
  }

  function paintCredits() {
    const L = t();
    const box = $('#credits');
    box.textContent = '';
    box.append(el('h2', { text: L.creditsH }), el('p', { text: LOCAL ? L.creditsPL : L.creditsP }));
    let list = [];
    try { list = JSON.parse((info && info.credits) || '[]'); } catch (e) { list = []; }
    for (const c of list) {
      const p = el('p');
      const a = c.url ? el('a', { href: c.url, target: '_blank', rel: 'noopener', text: c.name }) : el('span', { text: c.name });
      p.append(el('strong', {}, a), ' — ' + [c.what, c.by, c.licence].filter(Boolean).join(' · '));
      box.append(p);
    }
    if (LOCAL) box.append(el('p', {}, el('a', { href: 'licenses/README.txt', target: '_blank', rel: 'noopener', text: 'Licences' })));
    else box.append(el('p', { text: L.schoolP }));
    if (info) box.append(el('p', { text: 'JingweiPro ' + info.version + (info.built ? ' · ' + info.built : '') }));
  }

  // ------------------------------------------------------------ wiring

  function wire() {
    const ta = $('#text');
    ta.addEventListener('input', () => {
      if (S.mode === 'text') S.passage = ta.value; else S.text = ta.value;
      $('#btn-clear').hidden = !ta.value;
      grow(); changed(true);
    });
    ta.addEventListener('focus', () => { closeOpt(); hint(S.mode === 'text' ? t().h.text_text : (S.unit === 'word' && S.mode !== 'strokes' ? t().h.unit_word : t().h.text), 4000); });

    $('#who').addEventListener('click', () => { renaming = 0; paintWho(); showModal('d-who'); });
    $('#w-add').addEventListener('click', addProfile);
    $('#w-name').addEventListener('keydown', e => { if (e.key === 'Enter' && !e.isComposing && e.keyCode !== 229) { e.preventDefault(); addProfile(); } });
    $('#lang').addEventListener('click', () => {
      const old = S.lang;
      S.lang = LANGS[(LANGS.indexOf(S.lang) + 1) % LANGS.length];
      // the meaning follows the language until somebody chooses one by hand
      if (!S.meaningSet && S.common.meaning !== '' && (S.lang === 'de' || S.lang === 'en')) S.common.meaning = S.lang;
      void old;
      paintWords();
      paintWho();
      if (openModal && openModal.id === 'd-credits') paintCredits();
      changed();
    });
    $('#btn-clear').addEventListener('click', () => {
      if (S.mode === 'text') S.passage = ''; else S.text = '';
      paintText(); ta.focus(); changed();
    });
    $('#btn-books').addEventListener('click', () => { if (bookSources().length) { typing = 0; paintBooks(); showModal('d-books'); } });
    $('#b-ok').addEventListener('click', insertPicked);
    $('#btn-lists').addEventListener('click', async () => {
      paintLists(); showModal('d-lists');
      try { const r = await api('api/lists'); if (r.ok) { lists = (await r.json()).lists; paintLists(); } } catch (e) { /* offline: show what we have */ }
    });
    $('#l-name').addEventListener('input', paintSave);
    $('#l-name').addEventListener('keydown', e => { if (e.key === 'Enter') saveList(); });
    $('#l-save').addEventListener('click', saveList);
    $('#btn-credits').addEventListener('click', () => { paintCredits(); showModal('d-credits'); });
    $('#btn-print').addEventListener('click', openPrint);
    $('#p-ok').addEventListener('click', sendPrint);
    $('#pdf').addEventListener('click', async e => {
      if (!LOCAL && window.matchMedia('(min-width: 960px)').matches) return;   // on a desktop a new tab is at home
      e.preventDefault();
      if (debounce) { clearTimeout(debounce); debounce = 0; current = render(); }
      await current;
      openViewer();
    });
    $('#v-back').addEventListener('click', () => closeViewer(false));
    $('#v-print').addEventListener('click', openPrint);
    $('#v-save').addEventListener('click', () => hint(t().vw.saved, 7000));
    window.addEventListener('popstate', () => closeViewer(true));
    if (history.state && history.state.zitieView) { try { history.replaceState(null, ''); } catch (e) { /* fine */ } }

    for (const b of document.querySelectorAll('.tab')) b.addEventListener('click', () => toggleOpt(b.dataset.drawer));
    for (const g of document.querySelectorAll('[data-close]')) {
      g.addEventListener('click', () => { if (g.parentElement.classList.contains('modal')) hideModal(); else closeOpt(); });
    }
    $('#scrim').addEventListener('click', hideModal);
    document.addEventListener('keydown', e => {
      if (e.key !== 'Escape') return;
      if (openModal) hideModal(); else if (viewing) closeViewer(false); else closeOpt();
    });
    $('#stage').addEventListener('click', closeOpt);
    $('#chips').addEventListener('pointerenter', () => hint(t().h.chip, 3000), { once: true });

    $('#e-ok').addEventListener('click', () => {
      const it = editing;
      if (!it) return;
      const p = $('#e-p').value.trim();
      const m = $('#e-m').value.trim();
      hideModal();
      if (p === it.p && m === (it.m || '')) return;
      const body = { t: it.t };
      if (p && p !== it.p) body.p = p; else if (fixes[it.t] && fixes[it.t].p) body.p = fixes[it.t].p;
      if (m !== (it.m || '')) body.m = m; else if (fixes[it.t] && typeof fixes[it.t].m === 'string') body.m = fixes[it.t].m;
      sendFix(body);
    });
    $('#e-reset').addEventListener('click', () => { const it = editing; hideModal(); if (it) sendFix({ t: it.t }); });
    for (const id of ['#e-p', '#e-m']) $(id).addEventListener('keydown', e => { if (e.key === 'Enter') $('#e-ok').click(); });

    // the dock's real height decides where the drawers and the page end
    const dock = $('#dock');
    const fit = () => document.documentElement.style.setProperty('--dock-h', dock.offsetHeight + 'px');
    if ('ResizeObserver' in window) new ResizeObserver(fit).observe(dock);
    fit();
    window.addEventListener('resize', grow);
    window.addEventListener('online', render);
    document.addEventListener('visibilitychange', () => { if (!document.hidden && !last) render(); });
  }

  async function boot() {
    wire();
    paintWords();
    $('#content').hidden = S.mode === 'blank';
    $('#btn-books').hidden = true;
    setBase(LOCAL ? t().st.loading : '', false);
    paintWho();
    const grab = async (url, fn) => {
      try { const r = await api(url); if (r.ok) fn(await r.json()); } catch (e) { /* optional */ }
    };
    // who is learning here: a profile that is gone (deleted on another phone) becomes the first one
    await grab('api/profiles', d => { if ((d.profiles || []).length) profiles = d.profiles; });
    if (!profiles.some(p => p.id === WHO)) {
      WHO = profiles[0].id;
      try { localStorage.setItem('zitie.who', String(WHO)); } catch (e) { /* private mode */ }
      const mine = load();
      for (const k of Object.keys(S)) delete S[k];
      Object.assign(S, mine);
      paintWords();
      $('#content').hidden = S.mode === 'blank';
    }
    paintWho();
    // corrections first: the first sheet should already use them
    await grab('api/fixes', d => { fixes = d.fixes || {}; });
    current = render();
    grab('api/printers', d => { printers = d.printers || []; defaultPrinter = d.default || ''; paintPrintBtn(); });
    const showBooks = () => { $('#btn-books').hidden = S.mode === 'text' || !bookSources().length; };
    grab('api/books', d => { books = (d.books || []).length ? d.books : null; showBooks(); });
    grab('api/courses', d => { courses = d.courses || []; showBooks(); });
    grab('api/info', d => { info = d; paintAddr(); });
    grab('api/lists', d => { lists = d.lists || []; });
  }

  boot();
})();

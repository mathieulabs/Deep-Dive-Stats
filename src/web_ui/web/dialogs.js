// Small dialogs inside a page, over it, in its look (no Qt window): a name, a number, two dates, a list of check
// boxes, a yes / no question.
//   DD.ask({title, label, value, ok}) -> Promise: the text typed (trimmed, not empty), or null when cancelled.
//   DD.askInt({title, label, value, min, max}) -> Promise: the number, or null when cancelled.
//   DD.askDates, DD.pickList, DD.confirm: below. DD.openDialog(kind, o): one of them by name; Python asks one with
//   bridge.ask (the page's "ask" event) or, on the main screen, pinned.ask_page.
// Their look comes from the page's theme (the --dd-* colours DD.setTheme sets); the texts go through DD.t.
(function(){
  'use strict';
  const CSS = [
    '.ddq-veil{position:fixed;inset:0;z-index:2147483000;display:flex;align-items:center;justify-content:center;background:rgba(0,0,0,.35)}',
    '.ddq-box{box-sizing:border-box;width:min(360px,calc(100vw - 32px));padding:16px;border:1px solid color-mix(in srgb,var(--dd-text) 13%,transparent);border-radius:12px;background:var(--dd-bg);color:var(--dd-text);box-shadow:0 12px 40px rgba(0,0,0,.35);font:13px -apple-system,"Segoe UI",sans-serif;text-align:left}',
    '.ddq-title{margin:0 0 10px;font-size:15px;font-weight:600}',
    '.ddq-label{margin-bottom:8px;color:var(--dd-text-dim);line-height:1.4}',
    '.ddq-input{box-sizing:border-box;width:100%;height:30px;padding:0 10px;border:1px solid color-mix(in srgb,var(--dd-text) 18%,transparent);border-radius:7px;background:color-mix(in srgb,var(--dd-text) 5%,var(--dd-bg));color:var(--dd-text);font:inherit;outline:none}',
    '.ddq-input:focus{border-color:var(--dd-accent)}',
    '.ddq-input.bad{border-color:#e5484d}',
    '.ddq-acts{display:flex;justify-content:flex-end;gap:8px;margin-top:14px}',
    // (:root:root .ddq-box: above dd.css's ":root:root button:hover", which took the buttons' padding and margin away
    // on hover: they moved)
    ':root:root .ddq-box .ddq-btn,:root:root .ddq-box .ddq-btn:hover,:root:root .ddq-box .ddq-btn:focus,:root:root .ddq-box .ddq-btn:active{box-sizing:border-box;height:28px;min-width:72px;margin:0;padding:0 14px;border:1px solid color-mix(in srgb,var(--dd-text) 18%,transparent);border-radius:7px;background:color-mix(in srgb,var(--dd-text) 5%,var(--dd-bg));color:var(--dd-text);font:inherit;cursor:pointer;transform:none;translate:none;box-shadow:none}',
    ':root:root .ddq-box .ddq-btn:hover{background:color-mix(in srgb,var(--dd-text) 10%,var(--dd-bg))}',
    ':root:root .ddq-box .ddq-btn.ok,:root:root .ddq-box .ddq-btn.ok:hover,:root:root .ddq-box .ddq-btn.ok:focus,:root:root .ddq-box .ddq-btn.ok:active{border-color:var(--dd-accent);background:var(--dd-accent);font-weight:500}',
    ':root:root .ddq-box .ddq-btn.ok:hover{filter:brightness(1.08)}',
    ':root:root .ddq-box .ddq-btn:disabled{opacity:.5;cursor:default;filter:none}',
    // a touch screen (a phone, a tablet): fields and buttons a finger hits, a 16 px text (a phone zooms the page
    // into a smaller field when it gets the focus); a narrow screen: the box almost as wide as it
    'html.dd-touch .ddq-box{font-size:15px}',
    'html.dd-touch .ddq-input{height:40px;font-size:16px}',
    'html.dd-touch:root:root .ddq-box .ddq-btn,html.dd-touch:root:root .ddq-box .ddq-btn:hover,html.dd-touch:root:root .ddq-box .ddq-btn:focus,html.dd-touch:root:root .ddq-box .ddq-btn:active{height:40px;min-width:88px;font-size:15px}',
    '@media (max-width:520px){.ddq-box{width:calc(100vw - 16px)}}',
  ].join('\n');
  // the page's colours (--dd-*) when they are set on a block and not on the page (the main screen's widgets):
  // DD.dialogVars() gives them
  function themed(veil){
    const v = DD.dialogVars ? DD.dialogVars() : null;
    if (v) Object.keys(v).forEach(function(k){ veil.style.setProperty(k, v[k]); });
  }
  function style(){
    if (document.getElementById('ddq-style')) return;
    const s = document.createElement('style');
    s.id = 'ddq-style';
    s.textContent = CSS;
    document.head.appendChild(s);
  }
  function el(tag, cls, text){
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  const T = function(s){ return DD.t ? DD.t(s) : s; };
  // a dialog with one field; check(value) -> the result, or undefined while it is not valid
  function open(o, type, check){
    style();
    return new Promise(function(resolve){
      const veil = el('div', 'ddq-veil'), box = el('div', 'ddq-box');
      themed(veil);
      box.setAttribute('role', 'dialog');
      box.setAttribute('data-nt', '');  // translated here (a value typed stays as it is)
      veil.appendChild(box);
      if (o.title) box.appendChild(el('h2', 'ddq-title', T(o.title)));
      if (o.label) box.appendChild(el('div', 'ddq-label', T(o.label)));
      const input = el('input', 'ddq-input');
      input.type = type;
      if (type === 'number'){
        if (o.min != null) input.min = String(o.min);
        if (o.max != null) input.max = String(o.max);
        input.step = '1';
      }
      input.value = o.value == null ? '' : String(o.value);
      box.appendChild(input);
      const acts = el('div', 'ddq-acts');
      const cancel = el('button', 'ddq-btn', T('Cancel'));
      const ok = el('button', 'ddq-btn ok', T(o.ok || 'OK'));
      ok.style.color = DD.onAccent();
      acts.appendChild(cancel); acts.appendChild(ok);
      box.appendChild(acts);
      function valid(){
        const v = check(input.value);
        ok.disabled = v === undefined;
        input.classList.toggle('bad', v === undefined && input.value !== '');
        return v;
      }
      function close(v){
        document.removeEventListener('keydown', key, true);
        veil.remove();
        resolve(v);
      }
      function key(e){
        if (e.key === 'Escape'){ e.preventDefault(); e.stopPropagation(); close(null); }
        else if (e.key === 'Enter' && !(e.target && e.target.tagName === 'BUTTON')){ e.preventDefault(); e.stopPropagation(); const v = valid(); if (v !== undefined) close(v); }
      }
      input.oninput = valid;
      cancel.onclick = function(){ close(null); };
      ok.onclick = function(){ const v = valid(); if (v !== undefined) close(v); };
      veil.addEventListener('mousedown', function(e){ if (e.target === veil) close(null); });
      document.addEventListener('keydown', key, true);
      document.body.appendChild(veil);
      valid();
      input.focus();
      input.select();
    });
  }

  DD.ask = function(o){
    return open(o || {}, 'text', function(s){ s = String(s).trim(); return s ? s : undefined; });
  };
  DD.askInt = function(o){
    o = o || {};
    return open(o, 'number', function(s){
      if (!/^\s*-?\d+\s*$/.test(String(s))) return undefined;
      const n = parseInt(s, 10);
      if (o.min != null && n < o.min) return undefined;
      if (o.max != null && n > o.max) return undefined;
      return n;
    });
  };

  // Custom Pie / Custom Bar's searches (as in the browser), each with its colour:
  //   DD.editSearches({rows: [{q, c}], max, colors}) -> Promise: the rows kept ([{q, c}]), or null when cancelled.
  const CSS_S = [
    '.ddq-box.ddq-wide{width:min(480px,calc(100vw - 32px))}',
    '.ddq-rows{display:flex;flex-direction:column;gap:6px;max-height:50vh;overflow:auto}',
    '.ddq-row{display:flex;align-items:center;gap:6px}',
    '.ddq-row .ddq-input{flex:1;min-width:0}',
    '.ddq-color{flex:none;width:30px;height:30px;padding:2px;border:1px solid color-mix(in srgb,var(--dd-text) 18%,transparent);border-radius:7px;background:transparent;cursor:pointer}',
    ':root:root .ddq-box .ddq-x,:root:root .ddq-box .ddq-x:hover,:root:root .ddq-box .ddq-x:focus,:root:root .ddq-box .ddq-x:active{flex:none;box-sizing:border-box;width:30px;height:30px;margin:0;padding:0;border:0;border-radius:7px;background:transparent;color:var(--dd-text-dim);font:16px/1 inherit;cursor:pointer;transform:none;translate:none;box-shadow:none}',
    ':root:root .ddq-box .ddq-x:hover{background:color-mix(in srgb,var(--dd-text) 10%,transparent);color:var(--dd-text)}',
    ':root:root .ddq-box .ddq-btn.ddq-add,:root:root .ddq-box .ddq-btn.ddq-add:hover,:root:root .ddq-box .ddq-btn.ddq-add:focus,:root:root .ddq-box .ddq-btn.ddq-add:active{margin-top:8px}',
    '.ddq-acts .ddq-spacer{flex:1}',
  ].join('\n');
  DD.editSearches = function(o){
    o = o || {};
    style();
    if (!document.getElementById('ddq-style-s')){ const s = el('style'); s.id = 'ddq-style-s'; s.textContent = CSS_S; document.head.appendChild(s); }
    const max = o.max || 8, colors = o.colors || ['#5b8def', '#e5484d', '#30a46c', '#f5a524', '#8e4ec6', '#12a594', '#e93d82', '#978365'];
    return new Promise(function(resolve){
      const veil = el('div', 'ddq-veil'), box = el('div', 'ddq-box ddq-wide');
      box.setAttribute('role', 'dialog');
      box.setAttribute('data-nt', '');  // translated here (the searches typed stay as they are)
      veil.appendChild(box);
      box.appendChild(el('h2', 'ddq-title', T(o.title || 'Searches')));
      box.appendChild(el('div', 'ddq-label', T('One slice or series of bars per search, as typed in the browser, within the deck shown.')));
      const list = el('div', 'ddq-rows');
      box.appendChild(list);
      const add = el('button', 'ddq-btn ddq-add', T('Add Search'));
      box.appendChild(add);
      function row(q, c){
        const r = el('div', 'ddq-row'), col = el('input', 'ddq-color'), inp = el('input', 'ddq-input'), x = el('button', 'ddq-x', '×');
        col.type = 'color';
        col.title = T('Color');
        col.value = c || colors[list.children.length % colors.length];
        col.dataset.own = c ? '1' : '';
        col.oninput = function(){ col.dataset.own = '1'; };
        inp.type = 'text'; inp.spellcheck = false; inp.value = q || '';
        inp.placeholder = T('Search, as in the browser');
        x.title = T('Remove');
        x.onclick = function(){ r.remove(); sync(); };
        r.appendChild(col); r.appendChild(inp); r.appendChild(x);
        list.appendChild(r);
        return inp;
      }
      function sync(){
        add.disabled = list.children.length >= max;
        ok.disabled = !list.children.length;
      }
      const acts = el('div', 'ddq-acts');
      const cancel = el('button', 'ddq-btn', T('Cancel'));
      const ok = el('button', 'ddq-btn ok', T(o.ok || 'OK'));
      ok.style.color = DD.onAccent();
      acts.appendChild(cancel); acts.appendChild(ok);
      box.appendChild(acts);
      (o.rows || []).slice(0, max).forEach(function(s){ row(s && s.q, s && s.c); });
      if (!list.children.length) row('', '');
      sync();
      add.onclick = function(){ if (list.children.length < max){ row('', '').focus(); sync(); } };
      function result(){
        return Array.prototype.map.call(list.children, function(r){
          const col = r.querySelector('.ddq-color'), inp = r.querySelector('.ddq-input');
          return {q: inp.value.trim(), c: col.dataset.own ? col.value : ''};
        });
      }
      function close(v){
        document.removeEventListener('keydown', key, true);
        veil.remove();
        resolve(v);
      }
      function key(e){
        if (e.key === 'Escape'){ e.preventDefault(); e.stopPropagation(); close(null); }
        else if (e.key === 'Enter' && !ok.disabled && !(e.target && e.target.tagName === 'BUTTON')){ e.preventDefault(); e.stopPropagation(); close(result()); }
      }
      cancel.onclick = function(){ close(null); };
      ok.onclick = function(){ if (!ok.disabled) close(result()); };
      veil.addEventListener('mousedown', function(e){ if (e.target === veil) close(null); });
      document.addEventListener('keydown', key, true);
      document.body.appendChild(veil);
      const first = list.querySelector('.ddq-input');
      if (first) first.focus();
    });
  };
  // A list of check boxes (the decks a widget reads, the screens it shows on), as the settings' deck picker:
  //   DD.pickList({title, intro, special: [{key, label}], items: [{key, label, depth, count, filtered, path}], on, all})
  //   -> Promise: the keys checked (special ones first, in order), or null when cancelled. on: the keys checked at
  //   first; all: everything checked at first. Texts come translated (data-nt): the deck names stay as they are.
  const CSS_L = [
    '.ddq-box.ddq-list{display:flex;flex-direction:column;width:min(440px,calc(100vw - 32px));max-height:calc(100vh - 48px);padding:16px 16px 0}',
    '.ddq-list .ddq-label{margin-bottom:10px;font-size:12px}',
    '.ddq-list .ddq-input{flex:none;margin-bottom:10px}',
    '.ddq-tree{flex:1;min-height:80px;overflow:auto;border:1px solid color-mix(in srgb,var(--dd-text) 10%,transparent);border-radius:8px}',
    '.ddq-li{display:flex;align-items:center;gap:9px;height:30px;padding-right:10px;cursor:pointer;user-select:none}',
    '.ddq-li:hover{background:color-mix(in srgb,var(--dd-text) 5%,transparent)}',
    '.ddq-li .ddq-name{flex:1;min-width:0;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}',
    '.ddq-li .ddq-count{flex:none;color:var(--dd-text-dim);font-size:12px;font-variant-numeric:tabular-nums}',
    '.ddq-li.special .ddq-name{font-style:italic;opacity:.85}',
    '.ddq-li.dyn .ddq-name{color:var(--dd-accent)}',
    '.ddq-sep{height:1px;margin:2px 0;background:color-mix(in srgb,var(--dd-text) 10%,transparent)}',
    '.ddq-ck{flex:none;-webkit-appearance:none;appearance:none;width:15px;height:15px;margin:0;border:1.5px solid color-mix(in srgb,var(--dd-text) 30%,transparent);border-radius:4px;background:transparent center/11px 11px no-repeat;cursor:pointer;transition:background-color .12s,border-color .12s}',
    '.ddq-ck:checked{border-color:var(--dd-accent);background-color:var(--dd-accent);background-image:url("data:image/svg+xml,%3Csvg xmlns=\'http://www.w3.org/2000/svg\' viewBox=\'0 0 12 12\'%3E%3Cpath d=\'M2.8 6.3l2.2 2.2 4.2-4.6\' fill=\'none\' stroke=\'white\' stroke-width=\'1.8\' stroke-linecap=\'round\' stroke-linejoin=\'round\'/%3E%3C/svg%3E")}',
    '.ddq-list .ddq-acts{align-items:center;margin-top:0;padding:12px 0 14px}',
    '.ddq-acts .ddq-spacer{flex:1}',
    '.ddq-dates{display:grid;grid-template-columns:auto 1fr;align-items:center;gap:8px 12px}',
    '.ddq-dates .ddq-label{margin:0}',
    '.ddq-input[type=date]{color-scheme:light dark}',
    'html.dd-touch .ddq-li{height:44px}',
    'html.dd-touch .ddq-ck{width:20px;height:20px;background-size:14px 14px}',
    'html.dd-touch .ddq-list .ddq-acts{gap:6px}',
    '@media (max-width:520px){.ddq-box.ddq-list{width:calc(100vw - 16px);max-height:calc(100vh - 16px);padding:14px 12px 0}' +
      ' .ddq-list .ddq-acts .ddq-btn{min-width:0;flex:none}}',
  ].join('\n');
  function styleL(){
    style();
    if (!document.getElementById('ddq-style-l')){ const s = el('style'); s.id = 'ddq-style-l'; s.textContent = CSS_L; document.head.appendChild(s); }
  }
  // the veil, the box and the keys of a dialog: close(v) resolves and takes it away
  function shell(cls, resolve, onEnter){
    const veil = el('div', 'ddq-veil'), box = el('div', 'ddq-box' + (cls ? ' ' + cls : ''));
    themed(veil);
    box.setAttribute('role', 'dialog');
    box.setAttribute('data-nt', '');
    veil.appendChild(box);
    function close(v){
      document.removeEventListener('keydown', key, true);
      veil.remove();
      resolve(v);
    }
    function key(e){
      if (e.key === 'Escape'){ e.preventDefault(); e.stopPropagation(); close(null); }
      else if (e.key === 'Enter' && onEnter && !(e.target && e.target.tagName === 'BUTTON')){ e.preventDefault(); e.stopPropagation(); onEnter(); }
    }
    veil.addEventListener('mousedown', function(e){ if (e.target === veil) close(null); });
    document.addEventListener('keydown', key, true);
    return {veil: veil, box: box, close: close, show: function(){ document.body.appendChild(veil); }};
  }
  function buttons(box, okText){
    const acts = el('div', 'ddq-acts');
    const cancel = el('button', 'ddq-btn', T('Cancel'));
    const ok = el('button', 'ddq-btn ok', T(okText || 'OK'));
    ok.style.color = DD.onAccent();
    acts.appendChild(cancel); acts.appendChild(ok);
    box.appendChild(acts);
    return {acts: acts, cancel: cancel, ok: ok};
  }
  DD.pickList = function(o){
    o = o || {};
    styleL();
    return new Promise(function(resolve){
      let sh = null;
      const done = function(){ if (!b.ok.disabled) sh.close(result()); };
      sh = shell('ddq-list', resolve, done);
      const box = sh.box;
      if (o.title) box.appendChild(el('h2', 'ddq-title', o.title));
      if (o.intro) box.appendChild(el('div', 'ddq-label', o.intro));
      const search = el('input', 'ddq-input');
      search.type = 'search';
      search.placeholder = o.filter || T('Filter decks...');
      box.appendChild(search);
      const list = el('div', 'ddq-tree');
      box.appendChild(list);
      const rows = [], special = o.special || [], items = o.items || [];
      const on = new Set(o.all ? special.map(function(x){ return String(x.key); }).concat(items.map(function(x){ return String(x.key); }))
                               : (o.on || []).map(String));
      function row(it, cls){
        const r = el('label', 'ddq-li' + (cls ? ' ' + cls : ''));
        r.style.paddingLeft = (10 + (it.depth || 0) * 18) + 'px';
        const ck = el('input', 'ddq-ck');
        ck.type = 'checkbox';
        const key = String(it.key);
        ck.onchange = function(){ if (ck.checked) on.add(key); else on.delete(key); show(); };
        r.appendChild(ck);
        r.appendChild(el('span', 'ddq-name', it.label));
        if (it.count != null) r.appendChild(el('span', 'ddq-count', Number(it.count).toLocaleString()));
        if (it.path) r.title = it.path;
        list.appendChild(r);
        rows.push({key: key, el: r, ck: ck, find: String(it.path || it.label).toLowerCase(), special: cls === 'special'});
      }
      special.forEach(function(it){ row(it, 'special'); });
      const sep = special.length && items.length ? list.appendChild(el('div', 'ddq-sep')) : null;
      items.forEach(function(it){ row(it, it.filtered ? 'dyn' : ''); });
      const b = buttons(box, o.ok || 'Save');
      const bulk = el('button', 'ddq-btn', '');
      b.acts.insertBefore(el('span', 'ddq-spacer'), b.cancel);
      b.acts.insertBefore(bulk, b.acts.firstChild);
      bulk.onclick = function(){
        const every = rows.every(function(r){ return on.has(r.key); });
        rows.forEach(function(r){ if (every) on.delete(r.key); else on.add(r.key); });
        show();
      };
      function show(){
        rows.forEach(function(r){ r.ck.checked = on.has(r.key); });
        bulk.textContent = rows.every(function(r){ return on.has(r.key); }) ? T('Deselect all') : T('Select all');
        b.ok.disabled = !rows.some(function(r){ return on.has(r.key); });
      }
      function result(){ return rows.filter(function(r){ return on.has(r.key); }).map(function(r){ return r.key; }); }
      search.oninput = function(){
        const words = search.value.toLowerCase().split(/\s+/).filter(Boolean);
        rows.forEach(function(r){ r.el.style.display = words.every(function(w){ return r.find.indexOf(w) >= 0; }) ? '' : 'none'; });
        if (sep) sep.style.display = words.length ? 'none' : '';
      };
      b.cancel.onclick = function(){ sh.close(null); };
      b.ok.onclick = done;
      show();
      sh.show();
      box.style.height = box.offsetHeight + 'px';  // a filter leaves fewer rows: the box keeps its size (no jump)
      // (on a touch screen the filter is not focused: its keyboard would cover the list at once)
      if (!(DD.isTouch && DD.isTouch())) search.focus();
    });
  };
  // Two dates (a range): DD.askDates({title, label, start, end, startLabel, endLabel}) -> Promise: {start, end}
  // (YYYY-MM-DD, start <= end), or null when cancelled
  DD.askDates = function(o){
    o = o || {};
    styleL();
    return new Promise(function(resolve){
      let sh = null;
      const done = function(){ const v = valid(); if (v) sh.close(v); };
      sh = shell('', resolve, done);
      const box = sh.box;
      if (o.title) box.appendChild(el('h2', 'ddq-title', o.title));
      if (o.label) box.appendChild(el('div', 'ddq-label', o.label));
      const grid = el('div', 'ddq-dates');
      const a = el('input', 'ddq-input'), z = el('input', 'ddq-input');
      a.type = z.type = 'date'; a.value = o.start || ''; z.value = o.end || '';
      // the calendar button and popup in the page's light or dark
      const dark = DD.theme && DD.theme.is_dark != null ? !!DD.theme.is_dark : null;
      if (dark != null) a.style.colorScheme = z.style.colorScheme = dark ? 'dark' : 'light';
      grid.appendChild(el('span', 'ddq-label', o.startLabel || T('Start Date:'))); grid.appendChild(a);
      grid.appendChild(el('span', 'ddq-label', o.endLabel || T('End Date:'))); grid.appendChild(z);
      box.appendChild(grid);
      const b = buttons(box, o.ok);
      function valid(){
        const ok = /^\d{4}-\d{2}-\d{2}$/.test(a.value) && /^\d{4}-\d{2}-\d{2}$/.test(z.value) && a.value <= z.value;
        b.ok.disabled = !ok;
        z.classList.toggle('bad', !!(a.value && z.value && a.value > z.value));
        return ok ? {start: a.value, end: z.value} : null;
      }
      a.oninput = z.oninput = valid;
      b.cancel.onclick = function(){ sh.close(null); };
      b.ok.onclick = done;
      valid();
      sh.show();
      a.focus();
    });
  };
  DD.openDialog = function(kind, o){
    const f = {list: DD.pickList, int: DD.askInt, text: DD.ask, dates: DD.askDates, confirm: DD.confirm}[kind];
    return f ? f(o || {}) : Promise.resolve(null);
  };
  if (DD.on && DD.call) DD.on('ask', function(p){
    p = p || {};
    const send = function(v){ DD.call('dialog_answer', {token: p.token, value: v == null ? null : v}).catch(function(){}); };
    DD.openDialog(p.kind, p.payload).then(send, function(){ send(null); });
  });
  // A yes / no question: DD.confirm({title, text, ok}) -> Promise: true, or false when cancelled
  DD.confirm = function(o){
    o = o || {};
    styleL();
    return new Promise(function(resolve){
      let sh = null;
      sh = shell('', function(v){ resolve(v === true); }, function(){ sh.close(true); });
      const box = sh.box;
      if (o.title) box.appendChild(el('h2', 'ddq-title', o.title));
      if (o.text) box.appendChild(el('div', 'ddq-label', o.text));
      const b = buttons(box, o.ok);
      b.cancel.onclick = function(){ sh.close(false); };
      b.ok.onclick = function(){ sh.close(true); };
      sh.show();
      b.ok.focus();
    });
  };
})();

/* spec-flow brief — default behaviour.
   Override per repo: copy this file to .spec-flow/brief/brief.js and edit.
   Contract with render_brief.py: #brief-meta JSON, .decision[data-id], .option input[type=radio],
   .assumption[data-id], .mermaid-src inside .diagram, #generalNote. Contract with brief_server.py:
   GET /_status?token=, POST /answers?token= with {markdown, answers}. */
(function () {
  'use strict';

  var META = JSON.parse(document.getElementById('brief-meta').textContent);
  var root = document.documentElement;
  var STORE_KEY = 'spec-flow-brief:' + META.id + ':' + (META.rendered || '');
  var params = new URLSearchParams(location.search);
  var TOKEN = params.get('token') || '';
  var serverMode = false;
  var sent = false;

  var $ = function (sel, el) { return (el || document).querySelector(sel); };
  var $$ = function (sel, el) { return Array.prototype.slice.call((el || document).querySelectorAll(sel)); };

  /* ---------- toast ---------- */
  var toastTimer = null;
  function toast(text, isError, sticky) {
    var el = $('#toast');
    el.textContent = text;
    el.classList.toggle('is-error', Boolean(isError));
    el.classList.add('is-visible');
    clearTimeout(toastTimer);
    if (!sticky) toastTimer = setTimeout(function () { el.classList.remove('is-visible'); }, 4200);
  }

  /* ---------- theme ---------- */
  function currentTheme() { return root.getAttribute('data-theme') === 'dark' ? 'dark' : 'light'; }
  var themeBtn = $('#themeToggle');
  function syncThemeLabel() { if (themeBtn) themeBtn.textContent = currentTheme() === 'dark' ? 'Jasny motyw' : 'Ciemny motyw'; }
  if (themeBtn) {
    themeBtn.addEventListener('click', function () {
      var next = currentTheme() === 'dark' ? 'light' : 'dark';
      root.setAttribute('data-theme', next);
      try { localStorage.setItem('spec-flow-theme', next); } catch (e) {}
      syncThemeLabel();
      renderDiagrams();
    });
  }
  syncThemeLabel();

  /* ---------- table of contents highlight ---------- */
  var tocLinks = $$('.toc a');
  if ('IntersectionObserver' in window && tocLinks.length) {
    var byId = {};
    tocLinks.forEach(function (a) { byId[a.getAttribute('href').slice(1)] = a; });
    var obs = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        tocLinks.forEach(function (a) { a.classList.remove('is-active'); });
        var link = byId[entry.target.id];
        if (link) link.classList.add('is-active');
      });
    }, { rootMargin: '-20% 0px -70% 0px' });
    $$('.section[id], .masthead[id]').forEach(function (s) { obs.observe(s); });
  }

  /* ---------- mermaid ---------- */
  var mermaidPromise = null;
  function loadScript(src) {
    return new Promise(function (resolve, reject) {
      var s = document.createElement('script');
      s.src = src;
      s.async = true;
      s.onload = function () { window.mermaid ? resolve(window.mermaid) : reject(new Error('no mermaid global')); };
      s.onerror = function () { s.remove(); reject(new Error('failed: ' + src)); };
      document.head.appendChild(s);
    });
  }
  function loadMermaid() {
    if (window.mermaid) return Promise.resolve(window.mermaid);
    if (mermaidPromise) return mermaidPromise;
    var m = META.mermaid || {};
    var sources = [];
    if (location.protocol.indexOf('http') === 0) sources.push('/_assets/mermaid.min.js');
    if (location.protocol === 'file:' && m.local) sources.push(m.local);
    if (m.cdn) sources.push(m.cdn);
    mermaidPromise = sources.reduce(function (p, src) {
      return p.catch(function () { return loadScript(src); });
    }, Promise.reject(new Error('start')));
    return mermaidPromise;
  }

  function cssVar(name) { return getComputedStyle(root).getPropertyValue(name).trim(); }

  function mermaidConfig() {
    var dark = currentTheme() === 'dark';
    return {
      startOnLoad: false,
      securityLevel: 'strict',
      theme: 'base',
      fontFamily: cssVar('--font'),
      flowchart: { curve: 'basis', htmlLabels: true, padding: 12 },
      sequence: { mirrorActors: false, showSequenceNumbers: false },
      themeVariables: {
        darkMode: dark,
        background: cssVar('--paper'),
        fontSize: '14px',
        primaryColor: cssVar('--diagram-node'),
        primaryTextColor: cssVar('--ink'),
        primaryBorderColor: cssVar('--accent'),
        secondaryColor: cssVar('--sunken'),
        tertiaryColor: cssVar('--paper'),
        lineColor: cssVar('--muted'),
        textColor: cssVar('--ink'),
        mainBkg: cssVar('--diagram-node'),
        nodeBorder: cssVar('--accent'),
        clusterBkg: cssVar('--sunken'),
        clusterBorder: cssVar('--line-strong'),
        edgeLabelBackground: cssVar('--paper'),
        actorBkg: cssVar('--diagram-node'),
        actorBorder: cssVar('--accent'),
        actorTextColor: cssVar('--ink'),
        signalColor: cssVar('--ink-2'),
        signalTextColor: cssVar('--ink'),
        noteBkgColor: cssVar('--diagram-note'),
        noteBorderColor: cssVar('--warn'),
        noteTextColor: cssVar('--ink')
      }
    };
  }

  var renderSeq = 0;
  function renderDiagrams() {
    var figures = $$('.diagram');
    if (!figures.length) return;
    var seq = ++renderSeq;
    figures.forEach(function (fig) { $('.diagram-canvas', fig).classList.add('is-loading'); });
    loadMermaid().then(function (mermaid) {
      mermaid.initialize(mermaidConfig());
      return figures.reduce(function (p, fig, idx) {
        return p.then(function () {
          if (seq !== renderSeq) return;
          var src = $('.mermaid-src', fig).textContent.trim();
          var canvas = $('.diagram-canvas', fig);
          return mermaid.render('sf-diagram-' + seq + '-' + idx, src).then(function (out) {
            canvas.classList.remove('is-loading');
            canvas.innerHTML = out.svg;
            if (out.bindFunctions) out.bindFunctions(canvas);
          }).catch(function (err) {
            showDiagramError(canvas, 'Błąd składni Mermaid: ' + (err && err.message ? err.message.split('\n')[0] : err), src);
            var orphan = document.getElementById('dsf-diagram-' + seq + '-' + idx);
            if (orphan) orphan.remove();
          });
        });
      }, Promise.resolve());
    }).catch(function () {
      figures.forEach(function (fig) {
        showDiagramError($('.diagram-canvas', fig),
          'Nie udało się załadować Mermaid (brak lokalnej kopii i internetu). Źródło diagramu:',
          $('.mermaid-src', fig).textContent.trim());
      });
    });
  }

  function showDiagramError(canvas, message, src) {
    canvas.classList.remove('is-loading');
    canvas.innerHTML = '';
    var box = document.createElement('div');
    box.className = 'diagram-error';
    box.textContent = message;
    var pre = document.createElement('pre');
    pre.textContent = src;
    box.appendChild(pre);
    canvas.appendChild(box);
  }

  /* ---------- decisions & assumptions ---------- */
  function refreshOptions() {
    $$('.option').forEach(function (opt) {
      opt.classList.toggle('is-selected', $('input', opt).checked);
    });
    var cards = $$('.decision');
    var answered = cards.filter(function (c) { return $('input:checked', c); }).length;
    cards.forEach(function (c) { c.classList.toggle('is-answered', Boolean($('input:checked', c))); });
    var count = $('#progressCount');
    var hint = $('#progressHint');
    if (cards.length) {
      count.textContent = 'Decyzje: ' + answered + ' / ' + cards.length;
      hint.textContent = answered < cards.length ? 'Zaznaczone są rekomendacje — zmień, jeśli chcesz.' : 'Wszystko wybrane.';
    } else {
      count.textContent = 'Brak decyzji do podjęcia';
      hint.textContent = 'Zatwierdź plan albo dopisz uwagę.';
    }
  }

  $$('.note-toggle').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var area = document.getElementById(btn.getAttribute('aria-controls'));
      var open = area.hidden;
      area.hidden = !open;
      btn.setAttribute('aria-expanded', String(open));
      if (open) area.focus();
    });
  });

  $$('.assumption').forEach(function (row) {
    var chk = $('.assumption-toggle', row);
    var note = $('.assumption-note', row);
    chk.addEventListener('change', function () {
      row.classList.toggle('is-changed', chk.checked);
      note.hidden = !chk.checked;
      if (chk.checked) note.focus();
    });
  });

  /* ---------- persistence (survives reloads) ---------- */
  function snapshot() {
    var s = { picks: {}, notes: {}, changes: {}, buildMode: buildMode(), general: ($('#generalNote') || {}).value || '' };
    $$('.decision').forEach(function (c) {
      var id = c.getAttribute('data-id');
      var checked = $('input:checked', c);
      if (checked) s.picks[id] = checked.value;
      var note = $('.decision-note', c);
      if (note && note.value) s.notes[id] = note.value;
    });
    $$('.assumption').forEach(function (row) {
      if ($('.assumption-toggle', row).checked) s.changes[row.getAttribute('data-id')] = $('.assumption-note', row).value;
    });
    return s;
  }
  function save() { try { localStorage.setItem(STORE_KEY, JSON.stringify(snapshot())); } catch (e) {} }
  function restore() {
    var s = null;
    try { s = JSON.parse(localStorage.getItem(STORE_KEY) || 'null'); } catch (e) {}
    if (!s) return;
    Object.keys(s.picks || {}).forEach(function (id) {
      var input = $('.decision[data-id="' + CSS.escape(id) + '"] input[value="' + CSS.escape(s.picks[id]) + '"]');
      if (input) input.checked = true;
    });
    Object.keys(s.notes || {}).forEach(function (id) {
      var c = $('.decision[data-id="' + CSS.escape(id) + '"]');
      if (!c) return;
      var note = $('.decision-note', c);
      note.value = s.notes[id];
      note.hidden = false;
    });
    Object.keys(s.changes || {}).forEach(function (id) {
      var row = $('.assumption[data-id="' + CSS.escape(id) + '"]');
      if (!row) return;
      $('.assumption-toggle', row).checked = true;
      row.classList.add('is-changed');
      var note = $('.assumption-note', row);
      note.hidden = false;
      note.value = s.changes[id] || '';
    });
    if (s.buildMode) setBuildMode(s.buildMode);
    if (s.general && $('#generalNote')) $('#generalNote').value = s.general;
  }

  function buildMode() {
    var checked = $('input[name="buildMode"]:checked');
    return checked ? checked.value : (META.buildMode || 'step-by-step');
  }
  function setBuildMode(mode) {
    var input = $('input[name="buildMode"][value="' + mode + '"]');
    if (input) input.checked = true;
  }

  /* ---------- answer ---------- */
  function collect() {
    var decisions = $$('.decision').map(function (c) {
      var checked = $('input:checked', c);
      var note = $('.decision-note', c);
      return {
        id: c.getAttribute('data-id'),
        title: c.getAttribute('data-title'),
        pick: checked ? checked.value : null,
        label: checked ? checked.getAttribute('data-label') : null,
        recommended: checked ? checked.hasAttribute('data-recommended') : false,
        note: note ? note.value.trim() : ''
      };
    });
    var assumptions = $$('.assumption').filter(function (row) {
      return $('.assumption-toggle', row).checked;
    }).map(function (row) {
      return { id: row.getAttribute('data-id'), text: row.getAttribute('data-text'), change: $('.assumption-note', row).value.trim() };
    });
    var general = $('#generalNote') ? $('#generalNote').value.trim() : '';
    return { id: META.id, title: META.title, buildMode: buildMode(), decisions: decisions, assumptionChanges: assumptions, note: general };
  }

  function toMarkdown(a) {
    var lines = ['### Odpowiedzi z briefu ' + a.id + ' — ' + a.title, '', '- **Tryb budowania:** ' + a.buildMode];
    a.decisions.forEach(function (d) {
      var pick = d.pick ? d.pick + ' — ' + d.label + (d.recommended ? ' (rekomendowane)' : '') : 'nie wybrano';
      lines.push('- **' + d.id + ' ' + d.title + ':** ' + pick);
      if (d.note) lines.push('  - Uwaga: ' + d.note);
    });
    if (a.assumptionChanges.length) {
      lines.push('- **Zmiany założeń:**');
      a.assumptionChanges.forEach(function (c) {
        lines.push('  - ' + c.id + ' (' + c.text + ') → ' + (c.change || 'do doprecyzowania'));
      });
    }
    if (a.note) lines.push('- **Uwagi ogólne:** ' + a.note);
    lines.push('', 'Zatwierdzam plan i Code Shape — przejdź dalej.');
    return lines.join('\n');
  }

  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text).then(function () { return true; }, function () { return legacyCopy(text); });
    }
    return Promise.resolve(legacyCopy(text));
  }
  function legacyCopy(text) {
    var ta = document.createElement('textarea');
    ta.value = text;
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    var ok = false;
    try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
    ta.remove();
    return ok;
  }

  function onCopy() {
    var md = toMarkdown(collect());
    copyText(md).then(function (ok) {
      if (ok) toast('Skopiowano — wklej w czacie z agentem.');
      else { console.log(md); toast('Nie udało się skopiować (tekst jest w konsoli).', true); }
    });
  }

  function onSend() {
    if (!serverMode || sent) return onCopy();
    var answers = collect();
    var btn = $('#sendBtn');
    btn.disabled = true;
    btn.textContent = 'Wysyłam…';
    fetch('/answers?token=' + encodeURIComponent(TOKEN), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ answers: answers, markdown: toMarkdown(answers) })
    }).then(function (res) {
      return res.json().catch(function () { return {}; }).then(function (body) {
        if (!res.ok) throw new Error(body.error || ('HTTP ' + res.status));
        return body;
      });
    }).then(function (body) {
      sent = true;
      document.body.classList.add('is-sent');
      btn.textContent = 'Wysłano ✓';
      toast(body.message || 'Agent dostał odpowiedzi i kontynuuje. Możesz zamknąć kartę.', false, true);
      try { localStorage.removeItem(STORE_KEY); } catch (e) {}
    }).catch(function (err) {
      btn.disabled = false;
      btn.textContent = 'Wyślij do agenta';
      toast('Nie udało się wysłać (' + err.message + '). Użyj „Kopiuj” i wklej w czacie.', true, true);
    });
  }

  function useCopyOnly(reason) {
    serverMode = false;
    $('#sendBtn').textContent = 'Kopiuj odpowiedzi dla agenta';
    $('#copyBtn').classList.add('is-hidden');
    if (reason) $('#progressHint').textContent = reason;
  }

  function detectServer() {
    if (location.protocol.indexOf('http') !== 0 || !TOKEN) {
      useCopyOnly();
      return;
    }
    fetch('/_status?token=' + encodeURIComponent(TOKEN), { cache: 'no-store' })
      .then(function (res) { return res.ok ? res.json() : Promise.reject(); })
      .then(function (s) {
        serverMode = true;
        if (s.agent) $('#sendBtn').title = 'Odpowiedzi trafią prosto do sesji: ' + s.agent;
      })
      .catch(function () { useCopyOnly('Agent już nie czeka — skopiuj odpowiedzi i wklej w czacie.'); });
  }

  /* ---------- wire up ---------- */
  setBuildMode(META.buildMode || 'step-by-step');
  restore();
  refreshOptions();
  document.addEventListener('change', function () { refreshOptions(); save(); });
  document.addEventListener('input', save);
  $('#copyBtn').addEventListener('click', onCopy);
  $('#sendBtn').addEventListener('click', onSend);
  detectServer();
  renderDiagrams();
})();

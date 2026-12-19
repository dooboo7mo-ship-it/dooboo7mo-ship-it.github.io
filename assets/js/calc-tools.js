/* 생활과 패밀리카 노트 — 계산기 저장·공유 도구 (계산기 위젯 공통 스크립트)
   · 페이지에 계산기(.calc-box)가 있을 때만 동작합니다. 계산기가 없는 글에는 아무 UI도 붙지 않습니다.
   · '현재 조건 저장하기' 기록은 브라우저 localStorage에만 보관하며 서버로 전송하지 않습니다. */
(function () {
  'use strict';

  var STORAGE_PREFIX = 'mil:calc-history:v1:';
  var MAX_ITEMS = 5;

  function ready(fn) {
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', fn);
    } else {
      fn();
    }
  }

  function clean(text) {
    return String(text == null ? '' : text).replace(/\s+/g, ' ').trim();
  }

  function pad2(n) { return (n < 10 ? '0' : '') + n; }

  function formatTime(ts) {
    var d = new Date(ts);
    if (isNaN(d.getTime())) { return ''; }
    return d.getFullYear() + '.' + pad2(d.getMonth() + 1) + '.' + pad2(d.getDate()) +
      ' ' + pad2(d.getHours()) + ':' + pad2(d.getMinutes());
  }

  function getStore(key) {
    try {
      var raw = window.localStorage.getItem(key);
      var arr = raw ? JSON.parse(raw) : [];
      if (!Array.isArray(arr)) { return []; }
      return arr.filter(function (it) {
        return it && Array.isArray(it.inputs) && Array.isArray(it.results) && typeof it.t === 'number';
      });
    } catch (e) {
      return [];
    }
  }

  function setStore(key, arr) {
    try {
      window.localStorage.setItem(key, JSON.stringify(arr));
      return true;
    } catch (e) {
      return false;
    }
  }

  function closestByClass(node, cls, stopAt) {
    var el = node;
    while (el && el !== stopAt) {
      if (el.classList && el.classList.contains(cls)) { return el; }
      el = el.parentNode;
    }
    return null;
  }

  function labelFor(el, box) {
    if (el.id) {
      var labs = box.querySelectorAll('label[for]');
      for (var i = 0; i < labs.length; i++) {
        if (labs[i].getAttribute('for') === el.id) { return labs[i]; }
      }
    }
    var p = el.parentNode;
    while (p && p !== box) {
      if (p.tagName === 'LABEL') { return p; }
      p = p.parentNode;
    }
    return null;
  }

  function fieldName(el, box) {
    var lab = labelFor(el, box);
    var name = '';
    if (lab) {
      var clone = lab.cloneNode(true);
      var strip = clone.querySelectorAll('input,select,textarea,span');
      for (var i = 0; i < strip.length; i++) {
        if (strip[i].parentNode) { strip[i].parentNode.removeChild(strip[i]); }
      }
      name = clean(clone.textContent);
    }
    if (!name && el.getAttribute) { name = clean(el.getAttribute('aria-label')); }
    var typeBox = closestByClass(el, 'calc-type', box);
    if (typeBox) {
      var tn = typeBox.querySelector('.calc-type-name');
      if (tn) {
        var tc = tn.cloneNode(true);
        var tag = tc.querySelector('.calc-type-tag');
        if (tag && tag.parentNode) { tag.parentNode.removeChild(tag); }
        var pre = clean(tc.textContent);
        if (pre && name.indexOf(pre) !== 0) { name = pre + ' ' + name; }
      }
    }
    return name;
  }

  function fieldValue(el, name) {
    var tag = el.tagName ? el.tagName.toLowerCase() : '';
    if (tag === 'select') {
      var opt = el.options && el.selectedIndex >= 0 ? el.options[el.selectedIndex] : null;
      return opt ? clean(opt.textContent) : clean(el.value);
    }
    var type = (el.type || '').toLowerCase();
    if (type === 'checkbox') { return el.checked ? '예' : '아니오'; }
    if (type === 'radio') {
      if (!el.checked) { return null; }
      return clean(el.value);
    }
    if (type === 'range') {
      if (el.id) {
        var span = document.getElementById(el.id + '-val');
        if (span) {
          var sv = clean(span.textContent);
          if (sv) { return sv; }
        }
      }
      return clean(el.value);
    }
    if (type === 'number') {
      var num = Number(el.value);
      var out = el.value === '' ? '' : (isFinite(num) ? num.toLocaleString('ko-KR') : String(el.value));
      var m = /\(([^()]{1,8})\)\s*$/.exec(name || '');
      return out + (m ? m[1] : '');
    }
    return clean(el.value);
  }

  function collectInputs(box) {
    var out = [];
    var els = box.querySelectorAll('input, select');
    for (var i = 0; i < els.length; i++) {
      var el = els[i];
      var type = (el.type || '').toLowerCase();
      if (type === 'hidden' || type === 'button' || type === 'submit') { continue; }
      var name = fieldName(el, box);
      var value = fieldValue(el, name);
      if (value === null || value === '') { continue; }
      if (type === 'checkbox' && !el.checked) { continue; }
      out.push({ name: name, value: value });
    }
    return out;
  }

  function collectResults(box) {
    var out = [];
    var stats = box.querySelectorAll('.calc-result .calc-stat');
    for (var i = 0; i < stats.length; i++) {
      var strong = stats[i].querySelector('strong');
      if (!strong) { continue; }
      var small = stats[i].querySelector('small');
      var label = small ? clean(small.textContent) : '';
      var value = clean(strong.textContent);
      if (!value || value === '-') { continue; }
      out.push({ label: label, value: value });
    }
    return out;
  }

  function showToast(node, message) {
    if (!node) { return; }
    node.textContent = message;
    if (node.classList) { node.classList.add('is-show'); }
    if (node._calcToastTimer) { window.clearTimeout(node._calcToastTimer); }
    node._calcToastTimer = window.setTimeout(function () {
      if (node.classList) { node.classList.remove('is-show'); }
    }, 2400);
  }

  function fallbackCopy(text) {
    var ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.position = 'fixed';
    ta.style.top = '0';
    ta.style.left = '-9999px';
    document.body.appendChild(ta);
    var ok = false;
    try {
      ta.select();
      ta.setSelectionRange(0, text.length);
      ok = document.execCommand('copy');
    } catch (e) {
      ok = false;
    }
    document.body.removeChild(ta);
    return ok;
  }

  function copyToClipboard(text, done) {
    if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
      navigator.clipboard.writeText(text).then(function () {
        done(true);
      }, function () {
        done(fallbackCopy(text));
      });
      return;
    }
    done(fallbackCopy(text));
  }

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) { node.className = cls; }
    if (text != null) { node.textContent = text; }
    return node;
  }

  function setupBox(box, index) {
    if (box.getAttribute('data-calc-tools-ready') === '1') { return; }
    box.setAttribute('data-calc-tools-ready', '1');

    var calcId = box.id || ('calc-' + (index + 1));
    var storeKey = STORAGE_PREFIX + window.location.pathname + ':' + calcId;

    var wrap = el('div', 'calc-tools');
    wrap.setAttribute('data-calc-tools', '');

    var actions = el('div', 'calc-actions');
    var saveBtn = el('button', 'calc-btn calc-btn--primary', '현재 조건 저장하기');
    saveBtn.type = 'button';
    var printBtn = el('button', 'calc-btn', '결과 인쇄 / PDF 저장');
    printBtn.type = 'button';
    var copyBtn = el('button', 'calc-btn', '링크 복사');
    copyBtn.type = 'button';
    actions.appendChild(saveBtn);
    actions.appendChild(printBtn);
    actions.appendChild(copyBtn);

    var privacy = el('p', 'calc-privacy', '계산 기록은 내 기기 브라우저에만 저장되며 서버로 전송되지 않습니다.');

    var toast = el('p', 'calc-toast', '');
    toast.setAttribute('role', 'status');
    toast.setAttribute('aria-live', 'polite');

    var hist = el('div', 'calc-history');
    var head = el('div', 'calc-history-head');
    var title = el('p', 'calc-history-title', '최근 계산 비교표 ');
    var count = el('span', 'calc-history-count', '0/5');
    title.appendChild(count);
    var clearBtn = el('button', 'calc-history-clear', '전체 비우기');
    clearBtn.type = 'button';
    head.appendChild(title);
    head.appendChild(clearBtn);
    hist.appendChild(head);

    var headrow = el('div', 'calc-history-headrow');
    headrow.setAttribute('aria-hidden', 'true');
    headrow.appendChild(el('span', '', '저장 조건'));
    headrow.appendChild(el('span', '', '계산 결과'));
    headrow.appendChild(el('span', '', '저장 시각'));
    hist.appendChild(headrow);

    var list = el('ul', 'calc-history-list');
    hist.appendChild(list);
    var empty = el('p', 'calc-history-empty', '아직 저장된 계산이 없습니다. 계산기를 조정한 뒤 ‘현재 조건 저장하기’를 누르면 최대 5건까지 여기에 비교해 드립니다.');
    hist.appendChild(empty);

    wrap.appendChild(actions);
    wrap.appendChild(privacy);
    wrap.appendChild(toast);
    wrap.appendChild(hist);
    box.appendChild(wrap);

    var items = getStore(storeKey);

    function signatureOf(inputs, results) {
      return JSON.stringify(inputs) + '|' + JSON.stringify(results);
    }

    function render() {
      while (list.firstChild) { list.removeChild(list.firstChild); }
      if (items.length === 0) {
        empty.hidden = false;
        list.hidden = true;
        headrow.hidden = true;
        clearBtn.hidden = true;
        count.textContent = '0/5';
        return;
      }
      empty.hidden = true;
      list.hidden = false;
      headrow.hidden = false;
      clearBtn.hidden = false;
      clearBtn.textContent = '전체 비우기';
      clearArmed = false;
      count.textContent = items.length + '/' + MAX_ITEMS;

      for (var i = 0; i < items.length; i++) {
        var it = items[i];
        var li = el('li', 'calc-history-row');

        var inputCell = el('div', 'calc-h-cell');
        inputCell.appendChild(el('span', 'calc-h-k', '입력 조건'));
        var iv = el('span', 'calc-h-v');
        var inParts = [];
        for (var a = 0; a < it.inputs.length; a++) {
          var inp = it.inputs[a] || {};
          var nm = clean(inp.name);
          var vl = clean(inp.value);
          inParts.push(nm ? nm + ' ' + vl : vl);
        }
        iv.textContent = inParts.join(' · ') || '저장된 조건 없음';
        inputCell.appendChild(iv);

        var resCell = el('div', 'calc-h-cell');
        resCell.appendChild(el('span', 'calc-h-k', '계산 결과'));
        var rv = el('span', 'calc-h-v calc-h-v--res');
        if (it.results.length === 0) {
          rv.textContent = '결과 없음';
        } else {
          for (var b = 0; b < it.results.length; b++) {
            var r = it.results[b] || {};
            if (b > 0) { rv.appendChild(document.createTextNode(' · ')); }
            var item = el('span', 'calc-h-resitem');
            if (r.label) { item.appendChild(el('em', '', r.label)); }
            item.appendChild(el('strong', '', clean(r.value)));
            rv.appendChild(item);
          }
        }
        resCell.appendChild(rv);

        var side = el('div', 'calc-h-side');
        var time = el('time', 'calc-h-time', formatTime(it.t));
        try {
          time.setAttribute('datetime', new Date(it.t).toISOString());
        } catch (e) {
          time.setAttribute('datetime', '');
        }
        var del = el('button', 'calc-del', '✕');
        del.type = 'button';
        del.setAttribute('aria-label', '이 계산 기록 삭제');
        del.title = '이 기록 삭제';
        del.addEventListener('click', (function (idx) {
          return function () {
            items.splice(idx, 1);
            setStore(storeKey, items);
            render();
            showToast(toast, '기록을 삭제했어요.');
          };
        })(i));
        side.appendChild(time);
        side.appendChild(del);

        li.appendChild(inputCell);
        li.appendChild(resCell);
        li.appendChild(side);
        list.appendChild(li);
      }
    }

    var clearArmed = false;
    var clearTimer = null;

    saveBtn.addEventListener('click', function () {
      var inputs = collectInputs(box);
      var results = collectResults(box);
      if (inputs.length === 0) {
        showToast(toast, '저장할 입력 조건을 찾지 못했어요.');
        return;
      }
      var sig = signatureOf(inputs, results);
      var existing = -1;
      for (var i = 0; i < items.length; i++) {
        if (signatureOf(items[i].inputs, items[i].results) === sig) {
          existing = i;
          break;
        }
      }
      var record = {
        id: Date.now() + '-' + Math.random().toString(36).slice(2, 7),
        t: Date.now(),
        inputs: inputs,
        results: results
      };
      var isDup = existing !== -1;
      if (existing !== -1) { items.splice(existing, 1); }
      items.unshift(record);
      var trimmed = false;
      if (items.length > MAX_ITEMS) {
        items = items.slice(0, MAX_ITEMS);
        trimmed = true;
      }
      if (!setStore(storeKey, items)) {
        showToast(toast, '이 브라우저에서는 기록 저장이 제한되어 있어요.');
        return;
      }
      render();
      if (isDup) {
        showToast(toast, '같은 조건은 최신 기록 하나로 합쳤어요.');
      } else if (trimmed) {
        showToast(toast, '저장했어요. 최근 5건까지만 보관합니다.');
      } else {
        showToast(toast, '저장했어요. (' + items.length + '/5)');
      }
    });

    clearBtn.addEventListener('click', function () {
      if (items.length === 0) { return; }
      if (!clearArmed) {
        clearArmed = true;
        clearBtn.textContent = '한 번 더 누르면 전체 삭제';
        if (clearTimer) { window.clearTimeout(clearTimer); }
        clearTimer = window.setTimeout(function () {
          clearArmed = false;
          clearBtn.textContent = '전체 비우기';
        }, 3000);
        return;
      }
      clearArmed = false;
      if (clearTimer) { window.clearTimeout(clearTimer); }
      items = [];
      setStore(storeKey, items);
      render();
      showToast(toast, '계산 기록을 모두 비웠어요.');
    });

    printBtn.addEventListener('click', function () {
      window.print();
    });

    copyBtn.addEventListener('click', function () {
      copyToClipboard(window.location.href, function (ok) {
        showToast(toast, ok ? '복사됐어요!' : '주소창의 링크를 길게 눌러 복사해 주세요.');
      });
    });

    render();
  }

  function init() {
    var boxes = document.querySelectorAll('.calc-box');
    if (!boxes || boxes.length === 0) { return; }
    for (var i = 0; i < boxes.length; i++) {
      setupBox(boxes[i], i);
    }
  }

  ready(init);
})();

/* 지금 행사 — 스킨 미리보기 (?skin=orig|pink|editorial|dark)
 *
 * · 주소에 ?skin= 이 없으면 이 스크립트는 아무 것도 하지 않는다(기본 화면 100% 그대로, 전환 바도 안 보임).
 * · ?skin= 이 있으면 <html data-skin="..."> 속성만 바꿔 CSS 오버레이(색·라운드·그림자)를 적용하고,
 *   하단 플로팅 전환 바(#skinPreviewBar)를 보여 준다. 레이아웃·마크업·기능은 건드리지 않는다.
 * · 전환 바 버튼을 누르면 dataset.skin 과 주소의 ?skin= 값만 history.replaceState 로 바꾼다(새로고침 없음).
 *   (다른 쿼리 ?event= · ?platform= 은 그대로 보존한다.)
 */
(function () {
  'use strict';
  var KEYS = ['orig', 'pink', 'editorial', 'dark'];
  // 주소창 테마색(theme-color) — 스킨·OS 모드에 맞춰 바꾼다. dark 스킨은 라이트 OS에서도 어두운 배경.
  var THEME_COLOR = {
    orig: { light: '#F6F7F9', dark: '#101114' },
    pink: { light: '#FAF7F8', dark: '#0D0E12' },
    editorial: { light: '#FFFFFF', dark: '#101114' },
    dark: { light: '#0D0E12', dark: '#0D0E12' }
  };
  var root = document.documentElement;

  // ?skin= 값 → 'orig'|'pink'|'editorial'|'dark'. skin 파라미터 자체가 없으면 null(미리보기 아님).
  function readParam() {
    var search = '';
    try { search = String((window.location && window.location.search) || ''); } catch (e) { search = ''; }
    if (search.charAt(0) === '?') search = search.slice(1);
    else if (search.indexOf('skin=') < 0) return null;
    var parts = search.split('&');
    for (var i = 0; i < parts.length; i++) {
      var kv = parts[i].split('=');
      var key = '';
      try { key = decodeURIComponent((kv[0] || '').replace(/\+/g, ' ')); } catch (e) { key = kv[0] || ''; }
      if (key === 'skin') {
        var raw = kv.slice(1).join('=');
        var val = '';
        try { val = decodeURIComponent(raw.replace(/\+/g, ' ')); } catch (e) { val = raw; }
        val = String(val || '').toLowerCase();
        return KEYS.indexOf(val) >= 0 ? val : 'orig';
      }
    }
    return null;
  }

  function applyThemeColor(skin) {
    var c = THEME_COLOR[skin];
    if (!c) return;
    try {
      var metas = document.querySelectorAll ? document.querySelectorAll('meta[name="theme-color"]') : [];
      for (var i = 0; i < metas.length; i++) {
        var media = String(metas[i].getAttribute('media') || '');
        metas[i].setAttribute('content', media.indexOf('dark') >= 0 ? c.dark : c.light);
      }
    } catch (e) {}
  }

  function syncBar(skin) {
    var bar = document.getElementById('skinPreviewBar');
    if (!bar) return;
    var btns = bar.querySelectorAll('button[data-skin-pick]');
    for (var i = 0; i < btns.length; i++) {
      btns[i].setAttribute('aria-pressed', btns[i].getAttribute('data-skin-pick') === skin ? 'true' : 'false');
    }
  }

  function writeUrl(skin) {
    try {
      var loc = window.location || {};
      var search = String(loc.search || '').replace(/^\?/, '');
      var out = [];
      var found = false;
      if (search) {
        var parts = search.split('&');
        for (var i = 0; i < parts.length; i++) {
          if (!parts[i]) continue;
          var k = parts[i].split('=')[0];
          var kd = '';
          try { kd = decodeURIComponent(k.replace(/\+/g, ' ')); } catch (e) { kd = k; }
          if (kd === 'skin') { out.push('skin=' + encodeURIComponent(skin)); found = true; }
          else out.push(parts[i]);
        }
      }
      if (!found) out.push('skin=' + encodeURIComponent(skin));
      var url = (loc.pathname || '') + '?' + out.join('&') + (loc.hash || '');
      if (window.history && typeof window.history.replaceState === 'function') window.history.replaceState(null, '', url);
    } catch (e) {}
  }

  function setSkin(skin, opts) {
    if (KEYS.indexOf(skin) < 0) skin = 'orig';
    root.setAttribute('data-skin', skin);
    applyThemeColor(skin);
    syncBar(skin);
    if (!opts || opts.url !== false) writeUrl(skin);
    return skin;
  }

  function bindBar() {
    var bar = document.getElementById('skinPreviewBar');
    if (!bar || bar.__skinBound) return;
    bar.__skinBound = true;
    bar.addEventListener('click', function (ev) {
      var t = ev.target;
      while (t && t !== bar) {
        if (t.getAttribute && t.getAttribute('data-skin-pick')) { setSkin(t.getAttribute('data-skin-pick')); return; }
        t = t.parentNode;
      }
    });
    syncBar(root.getAttribute('data-skin') || 'orig');
  }

  var initial = readParam();
  if (initial === null) return;   // ?skin= 없음 → 기본 화면 그대로
  root.setAttribute('data-skin', initial);   // <head>에서 즉시 적용 — 깜빡임 없이 첫 페인트부터 스킨 색
  applyThemeColor(initial);
  try { window.__eventsSkinPreview = { read: readParam, set: setSkin, keys: KEYS.slice() }; } catch (e) {}
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', bindBar);
  else bindBar();
})();

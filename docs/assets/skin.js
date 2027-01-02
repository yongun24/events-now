/* 지금 행사 — 스킨(테마) 4종: dark(기본) · pink · paper · orig
 * · <head>에서 첫 페인트 전에 실행되어 <html data-skin="..."> 를 정한다.
 * · 우선순위: 주소 ?skin= (그 방문에서만 덮어씀) → localStorage 'ev.skin' → 기본 'dark'
 * · ?skin=editorial 은 paper, ?skin=default(또는 빈 값)는 orig 로 이어 준다.
 * · 스킨 시트에서 고르면 localStorage 'ev.skin' 에 저장하고, 주소의 ?skin= 은 지운다.
 */
(function () {
  'use strict';
  var KEYS = ['dark', 'pink', 'paper', 'orig'];
  var ALIAS = { editorial: 'paper', 'default': 'orig' };
  var STORAGE_KEY = 'ev.skin';
  var THEME_COLOR = { dark: '#0D0E12', pink: '#FBD8E5', paper: '#EFE2C8', orig: '#F6F7F9' };
  var root = document.documentElement;
  var current = null;

  function norm(v) {
    v = String(v == null ? '' : v).trim().toLowerCase();
    if (ALIAS[v]) v = ALIAS[v];
    return KEYS.indexOf(v) >= 0 ? v : null;
  }
  // 주소의 ?skin= — 파라미터가 없으면 undefined, 알 수 없는 값이면 null, 빈 값은 'orig'
  function readParam() {
    var search = '';
    try { search = String((window.location && window.location.search) || ''); } catch (e) { search = ''; }
    if (search.charAt(0) === '?') search = search.slice(1);
    if (!search) return undefined;
    var parts = search.split('&');
    for (var i = 0; i < parts.length; i++) {
      var kv = parts[i].split('=');
      var key = '';
      try { key = decodeURIComponent((kv[0] || '').replace(/\+/g, ' ')); } catch (e) { key = kv[0] || ''; }
      if (key !== 'skin') continue;
      var raw = kv.slice(1).join('=');
      var val = '';
      try { val = decodeURIComponent(raw.replace(/\+/g, ' ')); } catch (e) { val = raw; }
      val = String(val || '').trim();
      if (!val) return 'orig';
      return norm(val);
    }
    return undefined;
  }
  function readSaved() {
    try {
      if (typeof localStorage === 'undefined') return null;
      return norm(localStorage.getItem(STORAGE_KEY));
    } catch (e) { return null; }
  }
  function save(skin) {
    try { if (typeof localStorage !== 'undefined') localStorage.setItem(STORAGE_KEY, skin); } catch (e) {}
  }
  function applyThemeColor(skin) {
    var c = THEME_COLOR[skin];
    if (!c) return;
    try {
      var metas = document.querySelectorAll ? document.querySelectorAll('meta[name="theme-color"]') : [];
      for (var i = 0; i < metas.length; i++) metas[i].setAttribute('content', c);
    } catch (e) {}
  }
  function syncCards() {
    try {
      var cards = document.querySelectorAll ? document.querySelectorAll('[data-skin-pick]') : [];
      for (var i = 0; i < cards.length; i++) {
        cards[i].setAttribute('aria-pressed', cards[i].getAttribute('data-skin-pick') === current ? 'true' : 'false');
      }
    } catch (e) {}
  }
  function stripUrlParam() {
    try {
      var loc = window.location || {};
      var search = String(loc.search || '').replace(/^\?/, '');
      if (!search) return;
      var out = [];
      var parts = search.split('&');
      for (var i = 0; i < parts.length; i++) {
        if (!parts[i]) continue;
        var k = parts[i].split('=')[0];
        var kd = '';
        try { kd = decodeURIComponent(k.replace(/\+/g, ' ')); } catch (e) { kd = k; }
        if (kd !== 'skin') out.push(parts[i]);
      }
      var url = (loc.pathname || '') + (out.length ? '?' + out.join('&') : '') + (loc.hash || '');
      if (window.history && typeof window.history.replaceState === 'function') window.history.replaceState(null, '', url);
    } catch (e) {}
  }
  function set(skin, opts) {
    var s = norm(skin) || 'dark';
    current = s;
    try { root.setAttribute('data-skin', s); } catch (e) {}
    applyThemeColor(s);
    if (!opts || opts.save !== false) save(s);
    if (opts && opts.cleanUrl) stripUrlParam();
    syncCards();
    try {
      if (typeof window !== 'undefined' && typeof window.__onSkinChange === 'function') window.__onSkinChange(s);
    } catch (e) {}
    return s;
  }
  function resolveInitial() {
    var p = readParam();
    if (p) return p;
    var saved = readSaved();
    if (saved) return saved;
    return 'dark';
  }

  var initial = resolveInitial();
  current = initial;
  try { root.setAttribute('data-skin', initial); } catch (e) {}
  applyThemeColor(initial);
  try {
    window.EvSkin = {
      keys: KEYS.slice(),
      storageKey: STORAGE_KEY,
      get: function () { return current; },
      set: function (skin, opts) { return set(skin, opts); },
      sync: syncCards
    };
  } catch (e) {}
  if (document.readyState === 'loading') {
    if (document.addEventListener) document.addEventListener('DOMContentLoaded', syncCards);
  } else {
    syncCards();
  }
})();

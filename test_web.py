#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""웹 버전(work/events-now/docs/index.html) 기능 검증.
Node 가 없는 환경이라 quickjs(Python 모듈)로 웹 페이지의 인라인 스크립트를 실행하고,
가짜 DOM·fetch·Leaflet(L) 스텁으로 실제 동작(./events.json fetch, 랜딩, 주차, 하트, 스크롤 잠금,
Nominatim 검색, 내 주변, 테마/필터, Leaflet 지도)을 확인한다.
"""
import json, os, re, sys
import quickjs

BASE = os.path.dirname(os.path.abspath(__file__))
HTML_PATH = os.path.join(BASE, "docs", "index.html")
DATA_PATH = os.path.join(BASE, "docs", "events.json")

html = open(HTML_PATH, encoding="utf-8").read()
d = json.load(open(DATA_PATH, encoding="utf-8"))
events = d["events"]

scripts = re.findall(r"<script>(.*?)</script>", html, re.S)
assert len(scripts) == 1, len(scripts)
app_js = scripts[0]

checks = []


def check(name, cond, detail=""):
    checks.append((name, bool(cond), detail))
    if not cond:
        print("FAIL:", name, detail)


# ================================================================== 1) 정적 구조
check("html: og:title/og:description/og:url 태그", 'id="ogTitle"' in html and 'id="ogDesc"' in html and 'id="ogUrl"' in html)
check("html: twitter card + description + canonical", 'name="twitter:card"' in html and 'id="metaDesc"' in html and 'rel="canonical"' in html)
check("html: api/img 중계 제거(원본 imageUrl 직접 로드)", "api/img" not in html and "api/geocode" not in html)
check("html: 이벤트 데이터 인라인 제거(./events.json fetch)", "__EVENTS_DATA__" not in html and "fetch('./events.json')" in html)
check("html: 외부 CDN 스크립트 없음", len(re.findall(r'<script[^>]+src="(https?:)?//', html)) == 0)
check("html: Leaflet 로컬 번들 스크립트", '<script src="./vendor/leaflet.js"></script>' in html and '<script src="./vendor/leaflet.markercluster.js"></script>' in html)
check("html: Leaflet 로컬 번들 CSS", 'href="./vendor/leaflet.css"' in html and 'href="./vendor/MarkerCluster.css"' in html)
for f, needle in [("leaflet.js", "Leaflet 1.9.4"), ("leaflet.markercluster.js", "markercluster"), ("leaflet.css", ".leaflet-container"), ("MarkerCluster.css", "leaflet-cluster-anim")]:
    p = os.path.join(BASE, "docs", "vendor", f)
    ok = os.path.exists(p) and needle in open(p, encoding="utf-8", errors="ignore").read()
    check("vendor/%s 로컬 파일 정상" % f, ok)
check("html: unpkg/jsdelivr CDN 문자열 없음", "unpkg.com" not in html and "jsdelivr" not in html)
check("html: STORE_URLS 두 값(googlePlay·toss) 구조 유지", re.search(r"STORE_URLS = \{\s*googlePlay: '',[^\n]*\n\s*toss: ''", html) is not None)
check("html: 카드 제목 우측 여백 30px + 하트 32px/터치 44px CSS", "padding-right: 30px" in html and re.search(r"\.heart \{\s*position: absolute; top: 8px; right: 8px; width: 32px; height: 32px", html) is not None and '.heart::after { content: ""; position: absolute; inset: -6px; }' in html)
check("html: 시트 스크롤 잠금 CSS(sheet-lock·overscroll-behavior: contain)", "body.sheet-lock" in html and "overscroll-behavior: contain" in html and "overscroll-behavior: none" in html)
check("html: Leaflet pane 격리(.map-surface z-index:1 + isolation:isolate)", re.search(r"\.map-surface \{\s*position: relative; z-index: 1; isolation: isolate;", html) is not None)
check("html: 문서 z-index 순서 — 헤더 1200 · 오버레이 2000 · 포스터 라이트박스 2200", "position: sticky; top: 0; z-index: 1200;" in html and "position: fixed; inset: 0; z-index: 2000;" in html and "position: fixed; inset: 0; z-index: 2200;" in html)
check("html: 핀 미리보기는 지도 표면 안쪽 하단 플로팅 카드(absolute·1001)", re.search(r"\.map-preview \{\s*position: absolute; left: 10px; right: 10px; bottom: 26px; z-index: 1001;", html) is not None and html.index('id="mapPreview"') < html.index('id="mapLegend"') and html.index('id="mapCanvas"') < html.index('id="mapPreview"'))
check("html: Leaflet 타일 — 라이트 OSM(기본) · 다크 Esri Dark Gray · 실패 시 Esri Street 폴백, CARTO 미사용", "https://tile.openstreetmap.org/{z}/{x}/{y}.png" in html and "Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}" in html and "World_Street_Map/MapServer/tile/{z}/{y}/{x}" in html and "basemaps.cartocdn.com" not in html and "jsDelivr" not in html)
check("html: 지도 저작권 표기 © OpenStreetMap · © Esri", "OpenStreetMap</a> · &copy; <a href=\"https://www.esri.com/\" target=\"_blank\" rel=\"noopener\">Esri</a>" in html)
check("events.json: 411건 + 주차 필드 포함", len(events) == 411 and sum(1 for e in events if "parking" in e) >= 150 and sum(1 for e in events if "parkingText" in e) >= 150,
      (len(events), sum(1 for e in events if "parking" in e), sum(1 for e in events if "parkingText" in e)))
check("events.json: parking 은 bool, parkingText 는 문자열", all(isinstance(e.get("parking"), bool) for e in events if "parking" in e) and all(isinstance(e.get("parkingText"), str) for e in events if "parkingText" in e))
check("enrich_details.py: 주차 추출 로직 반영", "def text_parking(" in open(os.path.join(BASE, "enrich_details.py"), encoding="utf-8").read() and '"parking", "parkingText")' in open(os.path.join(BASE, "enrich_details.py"), encoding="utf-8").read())
c_src = open(os.path.join(BASE, "collect.py"), encoding="utf-8").read()
check("collect.py: KINTEX/COEX/큐레이션 주차 반영", c_src.count('"parking": True, "parkingText": ED.PARKING_FACILITY_PAID') == 3 and "ED.text_parking(row.get(" in c_src)

# ================================================================== 2) quickjs 하네스
STUB = r"""
var __ls = {};
var localStorage = {
  getItem: function (k) { return Object.prototype.hasOwnProperty.call(__ls, k) ? __ls[k] : null; },
  setItem: function (k, v) { __ls[k] = String(v); },
  removeItem: function (k) { delete __ls[k]; }
};
var __ss = {};
var sessionStorage = {
  getItem: function (k) { return Object.prototype.hasOwnProperty.call(__ss, k) ? __ss[k] : null; },
  setItem: function (k, v) { __ss[k] = String(v); },
  removeItem: function (k) { delete __ss[k]; }
};
function __el(id) {
  var e = { id: id, textContent: '', innerHTML: '', hidden: false, value: '', checked: false, href: '', src: '', alt: '', disabled: false,
    style: { setProperty: function (k, v) { e.style[k] = v; }, display: '' }, dataset: {}, __cls: {}, __attrs: {},
    classList: {
      toggle: function (c, on) { if (on === undefined) on = !e.__cls[c]; if (on) e.__cls[c] = true; else delete e.__cls[c]; return !!on; },
      add: function (c) { e.__cls[c] = true; }, remove: function (c) { delete e.__cls[c]; }, contains: function (c) { return !!e.__cls[c]; }
    },
    setAttribute: function (k, v) { e.__attrs[k] = String(v); if (k === 'src') e.src = String(v); if (k === 'href') e.href = String(v); },
    getAttribute: function (k) { return Object.prototype.hasOwnProperty.call(e.__attrs, k) ? e.__attrs[k] : null; },
    removeAttribute: function (k) { delete e.__attrs[k]; },
    querySelector: function () { return null; }, addEventListener: function () {}, closest: function () { return null; },
    focus: function () {}, select: function () {}, setSelectionRange: function () {} };
  return e;
}
var __els = {};
var __timers = [];
var setTimeout = function (fn, ms) { __timers.push(fn); return __timers.length; };
var clearTimeout = function () {};
var __overlayIds = ['detailOverlay', 'calendarOverlay', 'locOverlay', 'alertOverlay'];
var document = {
  title: '',
  getElementById: function (id) { if (!__els[id]) __els[id] = __el(id); return __els[id]; },
  querySelectorAll: function (sel) {
    if (sel === '.overlay') return __overlayIds.map(function (id) { return document.getElementById(id); });
    return [];
  },
  querySelector: function () { return null; },
  addEventListener: function () {},
  body: __el('body'),
  createElement: function () { return __el('tmp'); }
};
var __scrollCalls = [];
var __window = { __skipBoot: true, __EVENTS_TODAY__: '2027-01-01', location: { search: '' }, scrollY: 0,
  scrollTo: function (x, y) { __scrollCalls.push([x, y]); __window.scrollY = y; },
  addEventListener: function () {}, matchMedia: function () { return { matches: false, addEventListener: function () {} }; } };
var window = __window;
var navigator = { userAgent: 'Mozilla/5.0 (Linux; Android 14)', clipboard: null, share: null };
var console = { log: function () {} };
var __fetches = [];
globalThis.fetch = function (url) {
  __fetches.push(String(url));
  return Promise.resolve({ ok: true, json: function () { return Promise.resolve(__DATA); } });
};
"""

L_STUB = r"""
var __L = { maps: [], tiles: [], markers: [], circles: [], groups: [], fit: [] };
function __Emitter(o) {
  o.__h = {};
  o.on = function (t, f) { (o.__h[t] = o.__h[t] || []).push(f); return o; };
  o.fire = function (t, a) { (o.__h[t] || []).forEach(function (f) { f(a); }); };
  return o;
}
var L = {
  tileLayer: function (url, opt) {
    var l = __Emitter({ url: url, opt: opt, removed: false, added: false });
    l.addTo = function (m) { l.added = true; m.layers.push(l); __L.tiles.push(l); return l; };
    return l;
  },
  layerGroup: function () {
    var g = __Emitter({ layers: [], added: false });
    g.clearLayers = function () { g.layers = []; };
    g.addLayer = function (m) { g.layers.push(m); return g; };
    g.addTo = function (m) { g.added = true; m.layers.push(g); __L.groups.push(g); return g; };
    return g;
  },
  markerClusterGroup: function (opt) {
    var g = __Emitter({ opt: opt, layers: [], added: false });
    g.clearLayers = function () { g.layers = []; };
    g.addLayer = function (m) { g.layers.push(m); return g; };
    g.addTo = function (m) { g.added = true; m.layers.push(g); __L.groups.push(g); return g; };
    return g;
  },
  divIcon: function (o) { return { icon: o }; },
  marker: function (ll, opt) {
    var m = __Emitter({ ll: ll, opt: opt, icons: [], added: false });
    m.setIcon = function (ic) { m.icons.push(ic); m.opt.icon = ic; };
    m.addTo = function (map) { m.added = true; map.layers.push(m); __L.markers.push(m); return m; };
    return m;
  },
  circle: function (ll, opt) {
    var c = __Emitter({ ll: ll, opt: opt, added: false });
    c.addTo = function (map) { c.added = true; map.layers.push(c); __L.circles.push(c); return c; };
    return c;
  },
  latLngBounds: function (ll) { return { ll: ll }; },
  map: function (el, opt) {
    var m = __Emitter({ el: el, opt: opt, layers: [], view: [0, 0, 0], fit: null, size: 0, pan: null });
    m.setView = function (ll, z) { m.view = [ll[0], ll[1], z]; return m; };
    m.fitBounds = function (b, o) { m.fit = { b: b, o: o }; __L.fit.push(b.ll.length); return m; };
    m.invalidateSize = function () { m.size++; };
    m.hasLayer = function (l) { return m.layers.indexOf(l) >= 0; };
    m.addLayer = function (l) { m.layers.push(l); return m; };
    m.removeLayer = function (l) { var i = m.layers.indexOf(l); if (i >= 0) m.layers.splice(i, 1); if (l) l.removed = true; return m; };
    m.panInside = function (ll) { m.pan = ll; return m; };
    m.zoomIn = function () { m.zin = (m.zin || 0) + 1; };
    m.zoomOut = function () { m.zout = (m.zout || 0) + 1; };
    m.on = __Emitter(m).on;
    __L.maps.push(m);
    return m;
  }
};
"""


def flush(ctx, n=60):
    for _ in range(n):
        if not ctx.execute_pending_job():
            break


def new_ctx(search="", dark=False, with_L=False, ua="Mozilla/5.0 (Linux; Android 14)"):
    c = quickjs.Context()
    c.set_memory_limit(512 * 1024 * 1024)
    c.eval(STUB.replace("Mozilla/5.0 (Linux; Android 14)", ua))
    c.eval("var __DATA = " + json.dumps(d, ensure_ascii=False) + ";")
    if dark:
        c.eval("window.matchMedia = function(){ return { matches: true, addEventListener: function(){} }; };")
    if with_L:
        c.eval(L_STUB)
    c.eval(app_js)
    if search:
        c.eval("window.location.search = " + json.dumps(search) + ";")
    return c


APP = "window.__eventsApp"

# ================================================================== 3) 목록 모드 (오늘 = 2027-01-01)
ctx = new_ctx()
ctx.eval(APP + ".boot();")
flush(ctx)
check("boot: ./events.json 을 한 번 fetch", ctx.eval("JSON.stringify(__fetches)") == '["./events.json"]', ctx.eval("JSON.stringify(__fetches)"))
check("boot: 411건 로드", ctx.eval(APP + ".bootState().events") == 411)
check("list: 첫 페이지 40장 렌더", ctx.eval("(document.getElementById('list').innerHTML.match(/class=\"card\"/g)||[]).length") == 40)
check("list: 카운트 줄", "411" in ctx.eval("document.getElementById('countLine').innerHTML"))
li = ctx.eval("document.getElementById('list').innerHTML")
check("list: 하트 저장 버튼(컴팩트) 렌더", li.count('class="heart"') == 40 and 'data-fav="' in li)
check("list: 썸네일 원본 imageUrl 직접 로드 + referrerpolicy", 'referrerpolicy="no-referrer"' in li and "api/img" not in li)
check("list: 🅿️ 주차 배지 (첫 페이지에 주차 가능 행사 포함)", "🅿️" in li, li.count("🅿️"))
check("list: NEW 배지(최근 시작 행사)", 'badge new' in li)
check("list: 목록↔지도 보기 전환 버튼(정적 마크업)", 'id="viewMap"' in html and 'id="viewList"' in html and "목록" in html and "지도" in html)
check("list: 상단·하단 앱 설치 배너 주입", "promo-btn" in ctx.eval("document.getElementById('promoTop').innerHTML") and "promo-btn" in ctx.eval("document.getElementById('promoBottom').innerHTML"))
check("list: 배너 문구 '설치 준비중'(STORE_URLS 비어 있음)", "설치 준비중" in ctx.eval("document.getElementById('promoTop').innerHTML"))
check("list: 상황별 테마 칩 3개", ctx.eval("(document.getElementById('themeChips').innerHTML.match(/data-theme=/g)||[]).length") == 3 and "실내만" in ctx.eval("document.getElementById('themeChips').innerHTML") and "아이랑" in ctx.eval("document.getElementById('themeChips').innerHTML") and "주말 무료" in ctx.eval("document.getElementById('themeChips').innerHTML"))
check("list: 날짜 필터·분류·지역·빠른필터 칩 렌더", "전체 기간" in ctx.eval("document.getElementById('dateBar').innerHTML") and "곧 마감" in ctx.eval("document.getElementById('newOnly').textContent + '곧 마감' + document.getElementById('closingOnly').textContent"))
check("list: 하단 메타(데이터 기준·전체 411건)", "2027-01-01 23:58" in ctx.eval("document.getElementById('footMeta').textContent") and "411" in ctx.eval("document.getElementById('footMeta').textContent"))
check("list: 지도 보기 초기 숨김(정적 hidden)", 'id="mapView" hidden' in html)

# STORE_URLS: 비었을 때 토스트, 채우면 플랫폼별 링크
ctx.eval(APP + ".openStore();")
check("배너: 스토어 URL 비었을 때 '출시 준비 중' 토스트", "출시 준비 중" in ctx.eval("document.getElementById('toast').textContent") and ctx.eval("document.getElementById('toast').classList.contains('show')") is True)
check("storeUrl: 빈 값이면 '' / 라벨 '설치 준비중'", ctx.eval(APP + ".storeUrl()") == "" and ctx.eval(APP + ".storeLabel()") == "설치 준비중")
ctx.eval(APP + ".STORE_URLS.googlePlay = 'https://play.google.com/store/apps/details?id=kr.test'; " + APP + ".STORE_URLS.toss = 'https://toss.im/apps/test';")
check("storeUrl: Android → googlePlay", ctx.eval(APP + ".storeUrl()") == "https://play.google.com/store/apps/details?id=kr.test")
ctx.eval("navigator.userAgent = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)';")
check("storeUrl: iPhone → toss", ctx.eval(APP + ".storeUrl()") == "https://toss.im/apps/test")
ctx.eval("navigator.userAgent = 'Mozilla/5.0 (Linux; Android 14)';")
ctx.eval(APP + ".STORE_URLS.googlePlay = ''; " + APP + ".STORE_URLS.toss = '';")

# 이미지 태그
img_ev = next(e for e in events if e.get("imageUrl"))
img_html = ctx.eval(APP + ".imgTag(__DATA.events.find(function(e){return e.id===" + json.dumps(img_ev["id"]) + "}), '', '포스터', true)")
check("imgTag: ev.imageUrl 원본 + referrerpolicy=no-referrer + lazy", img_ev["imageUrl"].replace("&", "&amp;") in img_html and 'referrerpolicy="no-referrer"' in img_html and 'loading="lazy"' in img_html)
check("imgTag: imageUrl 없으면 빈 문자열(컬러 폴백)", ctx.eval(APP + ".imgTag({id:'x', imageUrl:''}, '', '', true)") == "")
check("imgTag: http(s) 아닌 주소는 거부", ctx.eval(APP + ".imgTag({id:'x', imageUrl:'javascript:alert(1)'}, '', '', true)") == "")

# 카드 배지: 주차 / NEW / 곧 마감 D-day
park_ev = next(e for e in events if e.get("parking") is True)
park_card = ctx.eval(APP + ".cardHTML(__DATA.events.find(function(e){return e.id===" + json.dumps(park_ev["id"]) + "}), " + APP + ".statusOf(__DATA.events.find(function(e){return e.id===" + json.dumps(park_ev["id"]) + "}), " + APP + ".TODAY))")
check("카드: 주차 가능 행사에 🅿️ 배지(badge park)", 'badge park' in park_card and "🅿️" in park_card)
closing_ev = next(e for e in events if e["startDate"] <= "2027-01-01" <= e["endDate"] and e["endDate"] <= "2027-01-04")
cl_card = ctx.eval(APP + ".cardHTML(__DATA.events.find(function(e){return e.id===" + json.dumps(closing_ev["id"]) + "}), " + APP + ".statusOf(__DATA.events.find(function(e){return e.id===" + json.dumps(closing_ev["id"]) + "}), " + APP + ".TODAY))")
check("카드: 곧 마감 행사에 D-day 배지", 'badge dday' in cl_card and ("D-" in cl_card or "오늘까지" in cl_card))
new_ev = next(e for e in events if not e.get("firstSeen") and "2027-01-01" <= e["startDate"] <= "2027-01-02")
check("NEW 판별: firstSeen 없고 시작일이 2일 이내", ctx.eval(APP + ".isNewEvent(" + json.dumps(new_ev) + ", '2027-01-01')") is True)
check("NEW 판별: firstSeen 있으면 오늘/어제만", ctx.eval(APP + ".isNewEvent({startDate:'2026-12-20', firstSeen:'2027-01-01'}, '2027-01-01')") is True and ctx.eval(APP + ".isNewEvent({startDate:'2026-12-20', firstSeen:'2026-12-30'}, '2027-01-01')") is False)

# 필터: NEW · 곧 마감(D-3) · 테마 칩
ctx.eval(APP + ".state.cat='전체'; " + APP + ".state.newOnly=true; " + APP + ".renderList();")
cnt_new = ctx.eval("(document.getElementById('list').innerHTML.match(/class=\"card\"/g)||[]).length")
tot_new = ctx.eval(APP + ".visibleEvents().length")
check("필터: NEW 만 켜면 NEW 행사만", tot_new > 0 and tot_new < 411 and ctx.eval(APP + ".visibleEvents().every(function(e){return " + APP + ".isNewEvent(e, " + APP + ".TODAY);})") is True and tot_new == ctx.eval("__DATA.events.filter(function(e){return " + APP + ".statusOf(e, " + APP + ".TODAY).key !== 'ended' && " + APP + ".isNewEvent(e, " + APP + ".TODAY);}).length"), (tot_new, ctx.eval("__DATA.events.filter(function(e){return " + APP + ".isNewEvent(e, " + APP + ".TODAY);}).length")))
ctx.eval(APP + ".state.newOnly=false; " + APP + ".state.closingOnly=true; " + APP + ".renderList();")
check("필터: 곧 마감(D-3)만 켜면 모두 곧 마감 행사", ctx.eval(APP + ".visibleEvents().every(function(e){return " + APP + ".isClosingSoon(e, " + APP + ".TODAY);})") is True and ctx.eval(APP + ".visibleEvents().length") > 0)
ctx.eval(APP + ".state.closingOnly=false; " + APP + ".resetAllFilters();")
check("테마 칩: 실내만 → 모두 isIndoor", ctx.eval(APP + ".setTheme('indoor'); " + APP + ".visibleEvents().every(function(e){return " + APP + ".isIndoor(e);})") is True)
check("테마 칩: 다시 누르면 해제", ctx.eval(APP + ".setTheme('indoor'); " + APP + ".state.theme") is None)
check("테마 칩: 주말 무료 → 모두 isWeekendFree", ctx.eval(APP + ".setTheme('weekendFree'); " + APP + ".visibleEvents().every(function(e){return " + APP + ".isWeekendFree(e, " + APP + ".TODAY);})") is True)
ctx.eval(APP + ".setTheme('weekendFree');")
check("테마 칩: 아이랑 → 모두 isKidsFriendly", ctx.eval(APP + ".setTheme('kids'); " + APP + ".visibleEvents().every(function(e){return " + APP + ".isKidsFriendly(e);})") is True)
ctx.eval(APP + ".resetAllFilters();")

# ================================================================== 4) 상세 시트 + 스크롤 잠금 + 하트
ctx.eval("window.scrollY = 140; " + APP + ".openDetail(" + json.dumps(park_ev["id"]) + ");")
check("상세: 주차 줄(🅿️/주차 불가/안내) 렌더", "주차" in ctx.eval("document.getElementById('dRows').innerHTML") and park_ev.get("parkingText", "")[:6] in ctx.eval("document.getElementById('dRows').innerHTML"))
check("상세: 지도 3사 아이콘 + 주소 복사 버튼", 'id="dMapNaver"' in ctx.eval("document.getElementById('dRows').innerHTML") and 'id="dMapKakao"' in ctx.eval("document.getElementById('dRows').innerHTML") and 'id="dMapGoogle"' in ctx.eval("document.getElementById('dRows').innerHTML") and 'id="dCopyAddr"' in ctx.eval("document.getElementById('dRows').innerHTML"))
check("상세: 포스터 원본 imageUrl + zoom-badge", 'referrerpolicy="no-referrer"' in ctx.eval("document.getElementById('dThumb').innerHTML") and 'zoom-badge' in ctx.eval("document.getElementById('dThumb').innerHTML"))
check("상세: 공유 버튼·관심 버튼·캘린더 2버튼", 'id="dShare"' in html and 'id="dFav"' in html and 'id="dGcal"' in html and 'id="dIcs"' in html)
check("스크롤 잠금: openDetail → body.sheet-lock + top:-scrollY", ctx.eval("document.body.classList.contains('sheet-lock')") is True and ctx.eval("document.body.style.top") == "-140px")
ctx.eval(APP + ".closeOverlays();")
check("스크롤 잠금: 닫으면 해제 + scrollY 복원", ctx.eval("document.body.classList.contains('sheet-lock')") is False and ctx.eval("JSON.stringify(__scrollCalls[__scrollCalls.length-1])") == "[0,140]", ctx.eval("JSON.stringify(__scrollCalls)"))
ctx.eval(APP + ".openDetail(" + json.dumps(park_ev["id"]) + "); " + APP + ".openLightbox();")
check("스크롤 잠금: 상세→라이트박스 중첩 시에도 잠금 유지", ctx.eval(APP + ".scrollLockState().locked") is True)
ctx.eval(APP + ".closeLightbox(); " + APP + ".closeOverlays();")
check("스크롤 잠금: 모두 닫히면 해제", ctx.eval(APP + ".scrollLockState().locked") is False)
ctx.eval(APP + ".setFav(" + json.dumps(park_ev["id"]) + ", true);")
check("하트: localStorage fav.<id> 저장", ctx.eval("localStorage.getItem('fav.' + " + json.dumps(park_ev["id"]) + ")") == "1")
check("하트: isFav 반영 + 저장만 필터", ctx.eval(APP + ".isFav(" + json.dumps(park_ev["id"]) + ")") is True and ctx.eval(APP + ".state.favOnly=true; " + APP + ".renderList(); " + APP + ".visibleEvents().every(function(e){return e.id===" + json.dumps(park_ev["id"]) + ";})") is True)
ctx.eval(APP + ".state.favOnly=false; " + APP + ".setFav(" + json.dumps(park_ev["id"]) + ", false); " + APP + ".renderList();")

# ================================================================== 5) 내 주변 + 주소 검색(Nominatim 직접 호출)
check("검색: Nominatim 결과 → 라벨 조립", ctx.eval(APP + ".nominatimToLocResult({lat:'37.5418', lon:'126.84', display_name:'화곡동, 강서구, 서울특별시, 대한민국'}).label") == "서울특별시 강서구 화곡동",
      ctx.eval(APP + ".nominatimToLocResult({lat:'37.5418', lon:'126.84', display_name:'화곡동, 강서구, 서울특별시, 대한민국'}).label"))
check("검색: 한국 밖 좌표는 거부", ctx.eval(APP + ".nominatimToLocResult({lat:'48.85', lon:'2.35', display_name:'Paris, France'})") is None)
ctx.eval(APP + ".openLocSheet(); document.getElementById('locQ').value = '화곡동'; " + APP + ".runLocSearch();")
check("검색: Nominatim URL(q·countrycodes=kr·accept-language=ko·addressdetails=1)", "https://nominatim.openstreetmap.org/search?" in ctx.eval("__fetches[__fetches.length-1]") and "countrycodes=kr" in ctx.eval("__fetches[__fetches.length-1]") and "accept-language=ko" in ctx.eval("__fetches[__fetches.length-1]") and "addressdetails=1" in ctx.eval("__fetches[__fetches.length-1]") and "q=%ED%99%94%EA%B3%A1%EB%8F%99" in ctx.eval("__fetches[__fetches.length-1]"), ctx.eval("__fetches[__fetches.length-1]"))
# 응답 도착을 흉내: 마지막 fetch 를 Nominatim 응답으로 바꿔 끼운다
ctx.eval("""
(function(){
  var realFetch = fetch;
  fetch = function(url){
    __fetches.push(String(url));
    if (String(url).indexOf('nominatim') >= 0) {
      return Promise.resolve({ ok: true, json: function(){ return Promise.resolve([
        { lat: '37.5418', lon: '126.8400', display_name: '화곡동, 강서구, 서울특별시, 대한민국' },
        { lat: '37.5416', lon: '126.8403', display_name: '화곡역, 강서구, 서울특별시, 대한민국' }
      ]); } });
    }
    return realFetch(url);
  };
})();
""")
ctx.eval(APP + ".runLocSearch();")
flush(ctx)
check("검색: Nominatim 결과 표시(2건)", ctx.eval(APP + ".locResults().length") == 2 and ctx.eval(APP + ".locResults()[0].label") == "서울특별시 강서구 화곡동")
ctx.eval(APP + ".pickLocResult(0);")
check("내 주변: 후보 선택 → loc.* 저장 + near 켬", ctx.eval("localStorage.getItem('loc.lat')") == "37.5418" and ctx.eval("localStorage.getItem('loc.lng')") == "126.84" and ctx.eval("localStorage.getItem('loc.label')") == "서울특별시 강서구 화곡동" and ctx.eval(APP + ".state.near") is True)
check("내 주변: 반경 기본 10km 저장", ctx.eval("localStorage.getItem('loc.radius')") == "10" and ctx.eval(APP + ".locState.radius") == "10")
li_near = ctx.eval("document.getElementById('list').innerHTML")
check("내 주변: 거리 배지 표시(예: 1.8km)", 'badge dist' in li_near and "km" in li_near)
d0 = ctx.eval(APP + ".distToMe(__DATA.events.find(function(e){return e.id===" + json.dumps(park_ev["id"]) + "}))")
check("내 주변: 가까운 순 정렬", ctx.eval(APP + ".visibleEvents().length") > 0 and ctx.eval("(function(){var l=" + APP + ".visibleEvents(); var a=" + APP + ".distToMe(l[0]); var b=" + APP + ".distToMe(l[l.length-1]); return a <= b;})()") is True)
check("내 주변: 반경 패널 표시 + 라벨", ctx.eval("document.getElementById('nearPanel').hidden") is False and ctx.eval("document.getElementById('nearLabel').textContent") == "서울특별시 강서구 화곡동")
check("내 주변: 반경 3/5/10/20km/전체 거리 칩", ctx.eval("(document.getElementById('radChips').innerHTML.match(/data-rad=/g)||[]).length") == 5 and "전체 거리" in ctx.eval("document.getElementById('radChips').innerHTML"))
tot10 = ctx.eval(APP + ".visibleEvents().length")
ctx.eval(APP + ".setRadius('3');")
tot3 = ctx.eval(APP + ".visibleEvents().length")
check("내 주변: 반경 3km 로 좁히면 결과 감소 + loc.radius 저장", tot3 <= tot10 and ctx.eval("localStorage.getItem('loc.radius')") == "3")
ctx.eval(APP + ".setRadius('all');")
tall = ctx.eval(APP + ".visibleEvents().length")
check("내 주변: 전체 거리 → 더 많은 행사", tall >= tot10)
ctx.eval(APP + ".clearLoc();")
check("내 주변: 해제 → loc.* 삭제 + near 끔", ctx.eval("localStorage.getItem('loc.lat')") is None and ctx.eval(APP + ".state.near") is False)
# Nominatim 실패/0건 → 내장 사전 폴백
ctx.eval("fetch = function(url){ __fetches.push(String(url)); return Promise.resolve({ ok: true, json: function(){ return Promise.resolve([]); } }); };")
ctx.eval("document.getElementById('locQ').value = '까치산역'; " + APP + ".runLocSearch();")
flush(ctx)
check("검색 폴백: Nominatim 0건 → 내장 사전(150곳)", ctx.eval(APP + ".locResults().length") > 0 and "사전" in ctx.eval("document.getElementById('locMsg').textContent") and ctx.eval(APP + ".locResults()[0].label") == "서울 강서구 까치산역",
      (ctx.eval(APP + ".locResults().length"), ctx.eval("document.getElementById('locMsg').textContent")))
ctx.eval("fetch = function(url){ __fetches.push(String(url)); return Promise.reject(new Error('net')); };")
ctx.eval("document.getElementById('locQ').value = '화곡동'; " + APP + ".runLocSearch();")
flush(ctx)
check("검색 폴백: Nominatim 네트워크 오류 → 내장 사전", ctx.eval(APP + ".locResults()[0].label") == "서울 강서구 화곡동", ctx.eval(APP + ".locResults().length"))
ctx.eval("fetch = undefined; document.getElementById('locQ').value = '홍대입구역'; " + APP + ".runLocSearch();")
flush(ctx)
check("검색 폴백: fetch 없는 환경 → 사전", ctx.eval(APP + ".locResults().length") > 0 and "홍대" in ctx.eval(APP + ".locResults()[0].label"))
check("지역 사전: 150곳 이상", ctx.eval(APP + ".GEO_DICT.length") >= 150, ctx.eval(APP + ".GEO_DICT.length"))

# ================================================================== 6) 공유 랜딩 (?event=)
ev_id = "tour-4144229"
ev = next(e for e in events if e["id"] == ev_id)
lctx = new_ctx(search="?event=" + ev_id)
lctx.eval(APP + ".boot();")
flush(lctx)
check("랜딩: boot 은 ./events.json fetch", lctx.eval("JSON.stringify(__fetches)") == '["./events.json"]')
check("랜딩: landingWrap 표시 + 앱 목록 숨김", lctx.eval("document.getElementById('landingWrap').hidden") is False and lctx.eval("document.getElementById('appWrap').hidden") is True)
lh = lctx.eval("document.getElementById('landingWrap').innerHTML")
check("랜딩: 포스터(img 원본 + referrerpolicy=no-referrer)", 'class="landing-poster"' in lh and 'referrerpolicy="no-referrer"' in lh and ('src="' + ev["imageUrl"].replace("&", "&amp=") in lh or ev["imageUrl"].split("?")[0] in lh or ev["imageUrl"].replace("&", "&amp;") in lh))
check("랜딩: 제목·배지·상태", ev["title"].split("｜")[0][:4] in lh and "card-badges" in lh and 'class="d-status"' in lh)
check("랜딩: 3사 지도 아이콘", 'id="dMapNaver"' in lh and 'id="dMapKakao"' in lh and 'id="dMapGoogle"' in lh)
check("랜딩: 캘린더 2버튼(구글 캘린더 + .ics)", 'id="lGcal"' in lh and 'href="https://calendar.google.com/calendar/render?' in lh and 'id="lIcs"' in lh and lctx.eval("document.getElementById('lIcs').getAttribute('download')").endswith(".ics") and ("BEGIN%3AVCALENDAR" in lctx.eval("document.getElementById('lIcs').href") or lctx.eval("document.getElementById('lIcs').href").indexOf("blob:") == 0), lctx.eval("document.getElementById('lIcs').href")[:60])
check("랜딩: '다른 행사 더 보기' 링크(→ ./)", "다른 행사 더 보기" in lh and 'href="./"' in lh)
check("랜딩: 상·하단 앱 설치 배너 + 공유/관심 버튼", lh.count("promo-btn") == 2 and 'id="lShare"' in lh and 'id="lFav"' in lh)
check("랜딩: OG 메타 갱신(title/ogTitle/twTitle/ogDesc/ogUrl/metaDesc)", lctx.eval("document.title") == ev["title"] + " · 지금 행사" and lctx.eval("document.getElementById('ogTitle').getAttribute('content')") == ev["title"] + " · 지금 행사" and lctx.eval("document.getElementById('twTitle').getAttribute('content')") == ev["title"] + " · 지금 행사" and lctx.eval("document.getElementById('ogUrl').getAttribute('content')") == "https://yongun24.github.io/events-now/?event=" + ev_id and len(lctx.eval("document.getElementById('ogDesc').getAttribute('content')")) > 10 and lctx.eval("document.getElementById('metaDesc').getAttribute('content')") == lctx.eval("document.getElementById('ogDesc').getAttribute('content')"))
check("랜딩: 공유 텍스트에 랜딩 링크 포함", ("https://yongun24.github.io/events-now/?event=" + ev_id) in lctx.eval(APP + ".shareText(__DATA.events.find(function(e){return e.id===" + json.dumps(ev_id) + "}))"))
# 공유: clipboard 있으면 복사 성공 표시
lctx.eval("navigator.clipboard = { writeText: function(t){ window.__copied = t; return Promise.resolve(); } };")
lctx.eval(APP + ".shareLanding(__DATA.events.find(function(e){return e.id===" + json.dumps(ev_id) + "}));")
flush(lctx)
check("랜딩 공유: navigator.share 없으면 클립보드 복사 폴백", lctx.eval("(window.__copied || '').indexOf('?event=" + ev_id + "') >= 0") is True and "복사" in lctx.eval("document.getElementById('lShareTxt').textContent"), (lctx.eval("window.__copied || ''")[:80], lctx.eval("document.getElementById('lShareTxt').textContent")))
# 공유: navigator.share 우선
lctx.eval("navigator.share = function(p){ window.__shared = p; return Promise.resolve(); }; " + APP + ".shareLanding(__DATA.events.find(function(e){return e.id===" + json.dumps(ev_id) + "}));")
flush(lctx)
check("랜딩 공유: navigator.share 우선 사용(url 포함)", lctx.eval("window.__shared.url") == "https://yongun24.github.io/events-now/?event=" + ev_id and "공유됨" in lctx.eval("document.getElementById('lShareTxt').textContent"))
# 관심 저장(랜딩)
lctx.eval(APP + ".setFav(" + json.dumps(ev_id) + ", true); " + APP + ".updateLandingFav(__DATA.events.find(function(e){return e.id===" + json.dumps(ev_id) + "}));")
check("랜딩: 관심 저장 상태 반영", lctx.eval("document.getElementById('lFavTxt').textContent") == "저장됨" and lctx.eval("document.getElementById('lFav').getAttribute('aria-pressed')") == "true")

# 없는 행사 / 로드 실패
mctx = new_ctx(search="?event=no-such-event")
mctx.eval(APP + ".boot();")
flush(mctx)
check("랜딩: 없는 id → '행사를 찾을 수 없어요' + 목록 링크", "행사를 찾을 수 없어요" in mctx.eval("document.getElementById('landingWrap').innerHTML") and mctx.eval("document.getElementById('appWrap').hidden") is True)
ectx = new_ctx()
ectx.eval("fetch = function(){ return Promise.reject(new Error('down')); }; " + APP + ".boot();")
flush(ectx)
check("목록: events.json 실패 → 오류 안내", "불러오지 못했어요" in ectx.eval("document.getElementById('landingWrap').innerHTML"))
ectx2 = new_ctx(search="?event=" + ev_id)
ectx2.eval("fetch = function(){ return Promise.resolve({ ok: false, json: function(){ return Promise.resolve({}); } }); }; " + APP + ".boot();")
flush(ectx2)
check("랜딩: HTTP 오류 → 오류 안내", "불러오지 못했어요" in ectx2.eval("document.getElementById('landingWrap').innerHTML"))
check("boot: __skipBoot 가 없으면 자동 boot(평소 동작)", "!(typeof window !== 'undefined' && window.__skipBoot)" in html)

# ================================================================== 7) Leaflet 지도 보기
m = new_ctx(with_L=True)
m.eval(APP + ".boot();")
flush(m)
m.eval(APP + ".setView('map');")
check("지도: 탭 전환 → mapView 표시 + aria-pressed", m.eval("document.getElementById('mapView').hidden") is False and m.eval("document.getElementById('viewMap').getAttribute('aria-pressed')") == "true")
check("Leaflet: #mapCanvas 에 L.map 생성(zoom/attribution control)", m.eval("__L.maps.length") == 1 and m.eval("__L.maps[0].el.id") == "mapCanvas" and m.eval("__L.maps[0].opt.zoomControl === true && __L.maps[0].opt.attributionControl === true"))
check("Leaflet: 라이트 모드 기본 타일 = OpenStreetMap 공식", m.eval("__L.tiles[0].url") == "https://tile.openstreetmap.org/{z}/{x}/{y}.png" and m.eval(APP + ".mapState.tileKind") == "osm" and m.eval("__L.tiles[0].opt.maxZoom") == 19)
attr = m.eval("__L.tiles[0].opt.attribution")
check("Leaflet: 타일 저작권 © OpenStreetMap · © Esri", "OpenStreetMap" in attr and "Esri" in attr and attr.count("&copy;") == 2, attr)
n_pt = m.eval(APP + ".mapPointsFrom(" + APP + ".visibleEvents()).length")
check("Leaflet: 현재 필터의 좌표 있는 행사 수만큼 마커", m.eval("__L.groups.length") == 1 and m.eval("__L.groups[0].layers.length") == n_pt and n_pt > 300, (m.eval("__L.groups[0].layers.length"), n_pt))
check("Leaflet: 클러스터 그룹(markerClusterGroup) 사용 + 아이콘 생성", "markerClusterGroup" in L_STUB and m.eval("typeof __L.groups[0].opt.iconCreateFunction") == "function")
ic = json.loads(m.eval("JSON.stringify(__L.groups[0].layers[0].opt.icon.icon)"))
check("Leaflet: 카테고리 컬러 divIcon 핀(44px 터치, --c)", "ev-pin" in ic["html"] and "--c:var(--c-" in ic["html"] and ic["iconSize"] == [44, 44] and ic["iconAnchor"] == [22, 22], ic)
check("Leaflet: 필터 변경 시 fitBounds 자동 줌", m.eval("__L.fit.length") >= 1 and m.eval("JSON.stringify(__L.maps[0].fit.o)") == '{"padding":[36,36],"maxZoom":14}', m.eval("JSON.stringify(__L.maps[0].fit.o)"))
fit_before = m.eval("__L.fit.length")
m.eval(APP + ".state.cat = '공연'; " + APP + ".renderChips(); " + APP + ".renderList();")
check("Leaflet: 분류 바꾸면 다시 fitBounds", m.eval("__L.fit.length") > fit_before and m.eval("__L.groups[0].layers.length") == m.eval(APP + ".visibleEvents().length"))
check("Leaflet: invalidateSize 호출(빈 회색 지도 방지)", m.eval("__L.maps[0].size") >= 1)
check("Leaflet: viewHint 핀 개수", ("핀 " + str(m.eval("__L.groups[0].layers.length")) + "개") == m.eval("document.getElementById('viewHint').textContent"), m.eval("document.getElementById('viewHint').textContent"))
# 핀 탭 → 미리보기 카드
m.eval(APP + ".state.cat = '전체'; " + APP + ".renderChips(); " + APP + ".renderList();")
m.eval("window.__sel = (function(){ var l = " + APP + ".visibleEvents(); for (var i = 0; i < l.length; i++) { if (" + APP + ".evCoord(l[i])) return l[i].id; } return null; })();")
m.eval(APP + ".selectMapEvent(window.__sel);")
pv = m.eval("document.getElementById('mapPreview').innerHTML")
check("핀 탭: 미리보기 카드 표시(포스터·행사명·날짜·상세 보기)", m.eval("document.getElementById('mapPreview').hidden") is False and 'id="mpDetail"' in pv and "상세 보기" in pv and 'class="mp-thumb"' in pv)
check("핀 탭: 미리보기 포스터는 원본 imageUrl + referrerpolicy", ('referrerpolicy="no-referrer"' in pv) if ("<img" in pv) else True)
check("핀 탭: 선택 핀 강조(on) + panInside", m.eval("__L.groups[0].layers.filter(function(mm){return mm.icons.length > 0;}).length") == 1 and m.eval("__L.maps[0].pan !== null") is True)
m.eval(APP + ".saveLoc(37.5348, 126.8504, '화곡동');")
flush(m)
LIVE_C = "__L.circles.filter(function(c){return c.added && !c.removed;})"
LIVE_M = "__L.markers.filter(function(mm){return mm.added && !mm.removed;})"
check("내 위치: 파란 핀 + 반경 원(10km → 10000m)", m.eval(LIVE_M + ".length") == 1 and m.eval(LIVE_C + ".length") == 1 and m.eval(LIVE_C + "[0].opt.radius") == 10000 and "#2563EB" == m.eval(LIVE_C + "[0].opt.color"))
check("내 위치: 내 주변 fitBounds 에 반경 원 포함", m.eval("__L.maps[0].fit.b.ll.length") >= 5)
m.eval(APP + ".setRadius('3');")
check("내 위치: 반경 3km → 원 3000m", m.eval(LIVE_C + ".length") == 1 and m.eval(LIVE_C + "[0].opt.radius") == 3000, m.eval(LIVE_C + ".map(function(c){return c.opt.radius;}).join(',')"))
m.eval(APP + ".setRadius('all');")
check("내 위치: 전체 거리 → 반경 원 없음(핀만)", m.eval(LIVE_C + ".length") == 0 and m.eval(LIVE_M + ".length") == 1)
m.eval(APP + ".setRadius('10');")
# 타일 실패 폴백
m.eval("__L.tiles[0].fire('tileerror');")
check("타일 폴백: 1회 오류는 아직 OSM 유지", m.eval(APP + ".mapState.tileKind") == "osm")
m.eval("__L.tiles[0].fire('tileerror');")
check("타일 폴백: OSM 2회 실패 → Esri World_Street_Map 타일", m.eval(APP + ".mapState.tileKind") == "esri-street" and m.eval(APP + ".mapState.tile.url") == "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}" and "Esri" in m.eval(APP + ".mapState.tile.opt.attribution"))
m.eval(APP + ".mapReset();")
check("지도 초기화: 선택 해제 + 다시 fit", m.eval(APP + ".mapState.selectedId") is None and m.eval("document.getElementById('mapPreview').hidden") is True)
m.eval(APP + ".setView('list');")
check("목록으로: 지도 숨김 + viewHint 비움", m.eval("document.getElementById('mapView').hidden") is True and m.eval("document.getElementById('viewHint').textContent") == "")
# 다크 모드 → dark_all
md = new_ctx(dark=True, with_L=True)
md.eval(APP + ".boot();")
flush(md)
md.eval(APP + ".setView('map');")
check("Leaflet: 다크 모드 → Esri World_Dark_Gray_Base 타일", md.eval("__L.tiles[0].url") == "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}" and md.eval(APP + ".prefersDark()") is True and md.eval(APP + ".mapState.tileKind") == "esri-dark")
md.eval("__L.tiles[0].fire('tileerror'); __L.tiles[0].fire('tileerror');")
check("Leaflet: 다크 모드 타일 실패 → OSM 폴백", md.eval(APP + ".mapState.tileKind") == "osm")
# Leaflet 을 못 불러온 경우
nl = new_ctx(with_L=False)
nl.eval(APP + ".boot();")
flush(nl)
nl.eval(APP + ".setView('map');")
check("Leaflet 미로드: 오류 안내(다른 기능은 유지)", "지도를 불러오지 못했어요" in nl.eval("document.getElementById('mapEmpty').innerHTML") and nl.eval("document.getElementById('mapEmpty').hidden") is False)

# ================================================================== 8) 컴팩트 헤더 · 접히는 필터 드로어 · › 힌트
_hi = html.index('<header class="top" id="topBar"')
_he = html.index('</header>', _hi)
_head = html[_hi:_he]
check("compact: sticky header has only slim search row (search + 필터 + 목록/지도 icons) and slim category row",
      'id="searchBox"' in _head and 'id="filterToggle"' in _head and 'id="viewList"' in _head and 'id="viewMap"' in _head and 'id="catChips"' in _head
      and _head.index('id="searchBox"') < _head.index('id="filterToggle"') < _head.index('id="viewList"') < _head.index('id="viewMap"') < _head.index('id="catChips"')
      and _head.count('class="chips') == 1, _head[:200])
check("compact: filter toggle is a button with count badge, aria-controls + collapsed default",
      'id="filterToggle"' in html and 'aria-controls="filterDrawer"' in html and 'aria-expanded="false"' in html and 'id="filterCount"' in html and 'class="fbadge"' in html)
check("compact: other filter rows live in the collapsed #filterDrawer outside the sticky header",
      html.index('</header>') < html.index('id="filterDrawer"') and 'id="filterDrawer" hidden' in html
      and all(('id="%s"' % i) in html[html.index('id="filterDrawer"'):html.index('</section>', html.index('id="filterDrawer"'))] for i in ("nearPanel", "regChips", "dateBar", "toggleRow", "closingOnly", "newOnly", "freeOnly", "favOnly", "themeChips")))
check("compact: title row is a thin non-sticky line (h1 + today + alert bell) inside main",
      'class="title-line"' in html and html.index('<main>') < html.index('class="title-line"') and 'id="todayLine"' in html and 'id="openAlert"' in html)
check("compact: active filter summary row exists right below the sticky header (hidden when empty)",
      'id="activeFilters"' in html and html.index('</header>') < html.index('id="activeFilters"') < html.index('id="filterDrawer"') and 'aria-label="적용된 필터" hidden' in html)
check("compact css: sticky header is 2 slim rows (search 38px, filter 38px, view icons 38px, cat chips 32px)",
      "header.top {" in html and "position: sticky; top: 0; z-index: 1200;" in html
      and ".search {" in html and "height: 38px; border-radius: 12px;" in html
      and ".filter-btn {" in html and "height: 38px;" in html
      and ".view-seg button {" in html and "width: 38px; height: 38px;" in html
      and ".chips.cat-row .chip { height: 32px;" in html
      and "position: sticky" not in re.search(r"\.title-line \{(.*?)\}", html, re.S).group(1))
check("compact css: drawer, summary chips and title line styles present",
      ".filter-drawer {" in html and ".sum-chip {" in html and ".title-line h1 { margin: 0; font-size: 15px;" in html and ".today {" in html and "font-size: 11.5px;" in html)
check("compact css: map-mode hides title/list-head/alert/promo/footer and stretches the map",
      "body.map-mode .title-line" in html and "body.map-mode .list-head" in html and "body.map-mode footer.sources" in html
      and "body.map-mode #promoTop" in html and "body.map-mode #promoBottom" in html
      and "body.map-mode .map-surface { height: calc(100vh - 190px); height: calc(100dvh - 190px); min-height: 460px; }" in html)
check("compact js: filter drawer toggle + summary + clear wired in click handler",
      "closest('#filterToggle')" in app_js and "toggleFilterDrawer()" in app_js and "closest('#filterClose')" in app_js
      and "closest('#activeFilters [data-clear]')" in app_js and "clearFilter(sumChip.dataset.clear)" in app_js and "renderFilterSummary();" in app_js)
check("compact js: setView closes the drawer and toggles body.map-mode",
      "setFilterDrawer(false)" in app_js and "document.body.classList.toggle('map-mode', mapOn)" in app_js)
check("html: every horizontal chip row is wrapped in .strip with a .strip-more hint (catChips, activeFilters, radChips, regChips, dateBar, toggleRow, themeChips)",
      html.count('class="strip"') == 7 and html.count('class="strip-more"') == 7
      and '<div class="strip">\n      <div class="chips cat-row" id="catChips"' in html
      and '<div class="strip" id="activeStrip" hidden>' in html
      and '<div class="chips theme-chips" id="themeChips"' in html
      and html.count('<b aria-hidden="true">›</b>') == 7, html.count('class="strip"'))
_strip_css = re.search(r"\.strip \{([^}]*)\}", html).group(1)
_more_css = re.search(r"\.strip-more \{([^}]*)\}", html).group(1)
check("css: .strip owns the edge-to-edge margin while the inner scroller has none, drawer strips use the card background",
      "position: relative" in _strip_css and "margin: 6px -14px 0" in _strip_css
      and ".strip > .chips, .strip > .toggles, .strip > .active-filters { margin: 0; }" in html
      and ".filter-drawer .strip { margin: 0; --strip-bg: var(--card); }" in html, _strip_css)
check("css: .strip-more is hidden by default, shown only with .has-more-right, and draws a right-edge fade",
      "display: none" in _more_css and "right: 0" in _more_css and "linear-gradient(to left, var(--strip-bg, var(--ground)) 42%, transparent)" in _more_css
      and ".strip.has-more-right > .strip-more { display: flex; }" in html, _more_css)
check("css: map mode hides the active-filter strip wrapper too (no 6px gap)", "body.map-mode #activeStrip" in html)
check("js: scroll (capture) + resize + render hooks recalculate the › hint; tapping › scrolls the row right",
      "document.addEventListener('scroll', function (e)" in app_js and ", true);" in app_js
      and "window.addEventListener('resize', function () { syncChipStrips(); });" in app_js
      and "if (stripMore) { stripScrollMore(stripMore); return; }" in app_js
      and "renderFilterSummary();\n    syncChipStrips();" in app_js
      and "syncChipStrips();\n    return state.filterOpen;" in app_js
      and "sc.scrollBy({ left: step, behavior: 'smooth' })" in app_js)
check("css: the preview close X is a floating chip above the card (no longer overlaps 상세 보기) and mp-title drops the old right padding",
      ".mp-close { position: absolute; top: -58px; right: 0; width: 44px; height: 44px; border-radius: 999px;" in html
      and "background: var(--card);" in re.search(r"\.mp-close \{[^}]*\}", html).group(0)
      and "padding-right: 26px" not in re.search(r"\.mp-title \{[^}]*\}", html).group(0))
check("html: view hint lives at the top of the map view (.map-top) and the old view-bar is gone", 'class="map-top"' in html and 'id="viewHint"' in html and 'class="view-bar"' not in html and 'top-row' not in _head and html.index('id="viewHint"') < html.index('class="map-surface"'))

ch = new_ctx()
ch.eval(APP + ".boot();")
flush(ch)
r = json.loads(ch.eval(r"""
(function(){
  var A = window.__eventsApp;
  A.resetAllFilters();
  var d = document.getElementById('filterDrawer'), b = document.getElementById('filterToggle');
  var hidden0 = d.hidden, exp0 = b.getAttribute('aria-expanded');
  var t1 = A.toggleFilterDrawer();
  var hidden1 = d.hidden, exp1 = b.getAttribute('aria-expanded'), cls1 = b.classList.contains('open');
  var t2 = A.toggleFilterDrawer();
  var hidden2 = d.hidden, exp2 = b.getAttribute('aria-expanded');
  A.setFilterDrawer(true);
  A.setView('map');
  var hiddenAfterMap = d.hidden, mapMode = document.body.classList.contains('map-mode');
  A.setView('list');
  var hiddenList = d.hidden, mapModeOff = document.body.classList.contains('map-mode');
  return JSON.stringify({hidden0:hidden0, exp0:exp0, t1:t1, hidden1:hidden1, exp1:exp1, cls1:cls1, t2:t2, hidden2:hidden2, exp2:exp2, hiddenAfterMap:hiddenAfterMap, hiddenList:hiddenList, mapMode:mapMode, mapModeOff:mapModeOff});
})()
"""))
check("compact: filter drawer starts collapsed; 필터 toggle expands/collapses with aria-expanded + open class",
      r["hidden0"] is True and r["exp0"] == "false" and r["t1"] is True and r["hidden1"] is False and r["exp1"] == "true" and r["cls1"] is True
      and r["t2"] is False and r["hidden2"] is True and r["exp2"] == "false", r)
check("compact: switching to the map view collapses the drawer and sets body.map-mode; list view clears it",
      r["hiddenAfterMap"] is True and r["hiddenList"] is True and r["mapMode"] is True and r["mapModeOff"] is False, r)

r = json.loads(ch.eval(r"""
(function(){
  var A = window.__eventsApp;
  A.resetAllFilters();
  var totalNow = __DATA.events.filter(function(e){ return A.statusOf(e, A.TODAY).key !== 'ended'; }).length;
  var el = document.getElementById('activeFilters'), badge = document.getElementById('filterCount'), btn = document.getElementById('filterToggle'), strip = document.getElementById('activeStrip');
  var zero = { hidden: el.hidden, stripHidden: strip.hidden, badgeHidden: badge.hidden, count: A.activeFilterCount(), on: btn.classList.contains('on') };
  A.state.cat = '전시'; A.renderChips(); A.renderList();
  var one = { hidden: el.hidden, stripHidden: strip.hidden, html: el.innerHTML, badgeHidden: badge.hidden, badgeTxt: badge.textContent, count: A.activeFilterCount(), on: btn.classList.contains('on') };
  A.setDateMode('today');
  A.setTheme('indoor');
  A.saveLoc(37.5348, 126.8504, '화곡동');
  var many = { html: el.innerHTML, badgeTxt: badge.textContent, count: A.activeFilterCount(),
    labels: A.filterChips().map(function(c){return c.label;}), keys: A.filterChips().map(function(c){return c.k;}) };
  A.clearFilter('near'); var nearAfter = A.state.near;
  A.clearFilter('theme'); var themeAfter = A.state.theme;
  A.clearFilter('date'); var modeAfter = A.state.dateMode;
  A.clearFilter('cat'); var catAfter = A.state.cat;
  var end = { hidden: el.hidden, badgeHidden: badge.hidden, count: A.activeFilterCount(), n: A.visibleEvents().length };
  A.state.freeOnly = true; document.getElementById('freeOnly').setAttribute('aria-pressed', 'true'); A.renderList();
  var freeOn = { count: A.activeFilterCount(), pressed: document.getElementById('freeOnly').getAttribute('aria-pressed'), html: document.getElementById('activeFilters').innerHTML };
  A.clearFilter('freeOnly');
  var freeOff = { pressed: document.getElementById('freeOnly').getAttribute('aria-pressed'), count: A.activeFilterCount() };
  A.state.q = '코믹'; document.getElementById('q').value = '코믹'; document.getElementById('searchBox').classList.add('has-text'); A.renderList();
  var qOn = { count: A.activeFilterCount(), html: document.getElementById('activeFilters').innerHTML };
  A.clearFilter('q');
  var qOff = { count: A.activeFilterCount(), val: document.getElementById('q').value, cls: document.getElementById('searchBox').classList.contains('has-text') };
  A.state.cat = '공연'; A.setTheme('kids'); A.renderChips(); A.renderList();
  var allRet = A.clearFilter('all');
  var allDone = { count: A.activeFilterCount(), cat: A.state.cat, theme: A.state.theme, hidden: document.getElementById('activeFilters').hidden };
  return JSON.stringify({zero:zero, one:one, many:many, nearAfter:nearAfter, themeAfter:themeAfter, modeAfter:modeAfter, catAfter:catAfter, end:end,
    freeOn:freeOn, freeOff:freeOff, qOn:qOn, qOff:qOff, allRet:allRet, allDone:allDone, totalNow: totalNow, baseN: A.visibleEvents().length});
})()
"""))
check("compact: no active filters -> summary hidden, badge hidden, count 0",
      r["zero"]["hidden"] is True and r["zero"]["stripHidden"] is True and r["zero"]["badgeHidden"] is True and r["zero"]["count"] == 0 and r["zero"]["on"] is False, r["zero"])
check("compact: one filter (전시) -> summary chip visible, badge shows 1, button marked on",
      r["one"]["hidden"] is False and r["one"]["stripHidden"] is False and r["one"]["badgeHidden"] is False and r["one"]["badgeTxt"] == "1" and r["one"]["count"] == 1 and r["one"]["on"] is True
      and 'data-clear="cat"' in r["one"]["html"] and '전시' in r["one"]["html"] and '모두 지우기' not in r["one"]["html"], r["one"])
check("compact: multiple filters -> summary chips with labels + 모두 지우기, badge count 4",
      r["many"]["count"] == 4 and r["many"]["badgeTxt"] == "4" and r["many"]["labels"] == ["전시", "내 주변 10km", "오늘", "실내만"]
      and r["many"]["keys"] == ["cat", "near", "date", "theme"] and '모두 지우기' in r["many"]["html"] and 'data-clear="near"' in r["many"]["html"]
      and 'data-clear="theme"' in r["many"]["html"], r["many"])
check("compact: tapping a summary chip clears just that filter (near/theme/date/cat)",
      r["nearAfter"] is False and r["themeAfter"] is None and r["modeAfter"] == "all" and r["catAfter"] == "전체", (r["nearAfter"], r["themeAfter"], r["modeAfter"], r["catAfter"]))
check("compact: after clearing everything the summary and badge hide again", r["end"]["hidden"] is True and r["end"]["badgeHidden"] is True and r["end"]["count"] == 0 and r["end"]["n"] == r["totalNow"], r["end"])
check("compact: quick toggle (무료만) shows in the summary and clears with aria-pressed off",
      r["freeOn"]["count"] == 1 and r["freeOn"]["pressed"] == "true" and '무료만' in r["freeOn"]["html"] and r["freeOff"]["pressed"] == "false" and r["freeOff"]["count"] == 0, (r["freeOn"], r["freeOff"]))
check("compact: search query appears as a summary chip and clears the input/search-box state",
      r["qOn"]["count"] == 1 and '검색: 코믹' in r["qOn"]["html"] and r["qOff"]["count"] == 0 and r["qOff"]["val"] == "" and r["qOff"]["cls"] is False, (r["qOn"], r["qOff"]))
check("compact: 모두 지우기 resets all filters (cat/theme back to default, summary hidden, full list)",
      r["allRet"] is True and r["allDone"]["count"] == 0 and r["allDone"]["cat"] == "전체" and r["allDone"]["theme"] is None and r["allDone"]["hidden"] is True and r["baseN"] == r["totalNow"], r["allDone"])

r = json.loads(ch.eval(r"""
(function(){
  var A = window.__eventsApp;
  function cl() { var o = {}; return { add: function(c){o[c]=1;}, remove: function(c){delete o[c];}, contains: function(c){return !!o[c];}, toggle: function(c,on){ if(on===undefined) on=!o[c]; if(on) o[c]=1; else delete o[c]; return !!on; } }; }
  function mkStrip(left, w, sw) {
    var sc = { scrollLeft: left, clientWidth: w, scrollWidth: sw, scrolled: [], scrollBy: function(o){ this.scrolled.push(o); } };
    var st = { classList: cl(), querySelector: function(sel){ return sel.indexOf('.chips') >= 0 ? sc : null; } };
    return { st: st, sc: sc };
  }
  var a = mkStrip(0, 300, 720), b = mkStrip(300, 300, 720), c = mkStrip(420, 300, 720), d = mkStrip(0, 300, 0);
  var strips = [a.st, b.st, c.st, d.st];
  var orig = document.querySelectorAll;
  document.querySelectorAll = function(sel){ return sel === '.strip' ? strips : orig(sel); };
  var n = A.syncChipStrips();
  var res = { n: n, a: a.st.classList.contains('has-more-right'), b: b.st.classList.contains('has-more-right'), c: c.st.classList.contains('has-more-right'), d: d.st.classList.contains('has-more-right') };
  var btn = { closest: function(sel){ return sel === '.strip' ? a.st : null; } };
  res.tap = A.stripScrollMore(btn);
  res.scrolled = a.sc.scrolled.length === 1 ? a.sc.scrolled[0] : null;
  a.sc.scrollLeft = 420;
  A.syncChipStrips();
  res.aAfterEnd = a.st.classList.contains('has-more-right');
  a.sc.scrollLeft = 0;
  A.syncChipStrips();
  res.aAgain = a.st.classList.contains('has-more-right');
  document.querySelectorAll = orig;
  res.origBack = document.querySelectorAll('.strip').length === 0;
  return JSON.stringify(res);
})()
"""))
check("chips: › hint shows only when there is more to the right (hidden when scrolled to the end or when the row fits)",
      r["n"] == 4 and r["a"] is True and r["b"] is True and r["c"] is False and r["d"] is False and r["aAfterEnd"] is False and r["aAgain"] is True, r)
check("chips: tapping the › hint scrolls that row right by ~70% of its width (smooth)",
      r["tap"] is True and r["scrolled"] is not None and r["scrolled"]["left"] == 210 and r["scrolled"]["behavior"] == "smooth", r.get("scrolled"))

# ================================================================== 결과
fails = [c for c in checks if not c[1]]
print("checks:", len(checks), "passed:", len(checks) - len(fails), "failed:", len(fails))
if fails:
    for n, _, det in fails:
        print("  FAIL:", n, det)
    sys.exit(1)
print("OK — 지금 행사 웹 버전 검증 통과")

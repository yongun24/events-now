#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""웹 버전(work/events-now/docs/index.html) 기능 검증.
Node 가 없는 환경이라 quickjs(Python 모듈)로 웹 페이지의 인라인 스크립트를 실행하고,
가짜 DOM·fetch·Leaflet(L) 스텁으로 실제 동작(./events.json fetch, 랜딩, 주차, 하트, 스크롤 잠금,
Nominatim 검색, 내 주변, 테마/필터, Leaflet 지도)을 확인한다.
"""
import json, math, os, re, sys
from datetime import datetime
import quickjs

BASE = os.path.dirname(os.path.abspath(__file__))
HTML_PATH = os.path.join(BASE, "docs", "index.html")
DATA_PATH = os.path.join(BASE, "docs", "events.json")

html = open(HTML_PATH, encoding="utf-8").read()
d = json.load(open(DATA_PATH, encoding="utf-8"))
events = d["events"]
# 데이터 건수·기준시각은 events.json 이 바뀔 때마다(매일 07시 무인 갱신) 함께 움직이도록 변수로 둔다.
N_EVENTS = len(events)
UPDATED_TEXT = str(d.get("updatedAt") or "").replace("T", " ")[:16]
STAR_EVENTS = [e for e in events if e.get("category") == "스타"]
N_STAR = len(STAR_EVENTS)
# 스타 일정이 0건이던 시절의 빈 상태(안내 문구·지도 빈 안내)를 검증하기 위한 별도 데이터 셋
D_NO_STAR = dict(d)
D_NO_STAR["events"] = [e for e in events if e.get("category") != "스타"]
N_NO_STAR = len(D_NO_STAR["events"])

scripts = re.findall(r"<script>(.*?)</script>", html, re.S)
assert len(scripts) == 1, len(scripts)
app_js = scripts[0]

checks = []


def check(name, cond, detail=""):
    checks.append((name, bool(cond), detail))
    if not cond:
        print("FAIL:", name, detail)


def contrast_ratio(h1, h2):
    """WCAG 상대 휘도 대비 (#RRGGBB 두 색)."""
    def lin(v):
        v = v / 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    def lum(h):
        h = h.lstrip("#")
        r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
        return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)
    a, b = sorted([lum(h1), lum(h2)], reverse=True)
    return (a + 0.05) / (b + 0.05)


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
check("html: 지도 저작권 표기 © OpenStreetMap contributors · © Esri", "OpenStreetMap contributors</a> · &copy; <a href=\"https://www.esri.com/\" target=\"_blank\" rel=\"noopener\">Esri</a>" in html and "CARTO" not in re.search(r"const ATTR_MAP = '[^']*'", html).group(0))
check("events.json: %d건(>=400) + 주차 필드 포함" % N_EVENTS, len(events) >= 400 and sum(1 for e in events if "parking" in e) >= 150 and sum(1 for e in events if "parkingText" in e) >= 150,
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
    querySelector: function () { return null; },
    querySelectorAll: function (sel) {
      // 시트 스크롤 초기화 테스트용: 오버레이 안의 스크롤 영역(.sheet · .sheet-body)을 가짜로 돌려준다
      if (String(sel).indexOf('.sheet') >= 0) {
        if (!e.__kids) { e.__kids = { sheet: __el(id + ' .sheet'), sheetBody: __el(id + ' .sheet-body') }; }
        return [e.__kids.sheet, e.__kids.sheetBody];
      }
      return [];
    },
    addEventListener: function () {}, closest: function () { return null; },
    focus: function () {}, select: function () {}, setSelectionRange: function () {} };
  return e;
}
var __els = {};
var __timers = [];
var setTimeout = function (fn, ms) { __timers.push(fn); return __timers.length; };
var clearTimeout = function () {};
var __rafs = [];
var requestAnimationFrame = function (fn) { __rafs.push(fn); return __rafs.length; };
var __overlayIds = ['detailOverlay', 'calendarOverlay', 'locOverlay', 'alertOverlay', 'stampOverlay'];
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


def new_ctx(search="", dark=False, with_L=False, ua="Mozilla/5.0 (Linux; Android 14)", data=None, platform=None):
    c = quickjs.Context()
    c.set_memory_limit(512 * 1024 * 1024)
    c.eval(STUB.replace("Mozilla/5.0 (Linux; Android 14)", ua))
    c.eval("var __DATA = " + json.dumps(data if data is not None else d, ensure_ascii=False) + ";")
    if dark:
        c.eval("window.matchMedia = function(){ return { matches: true, addEventListener: function(){} }; };")
    if with_L:
        c.eval(L_STUB)
    if platform is not None:
        c.eval("window.__EVENTS_PLATFORM__ = " + json.dumps(platform) + ";")
    if search:
        c.eval("window.location.search = " + json.dumps(search) + ";")   # PLATFORM 이 평가 시점에 읽는다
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
check("boot: %d건 로드" % N_EVENTS, ctx.eval(APP + ".bootState().events") == N_EVENTS)
check("list: 첫 페이지 40장 렌더", ctx.eval("(document.getElementById('list').innerHTML.match(/class=\"card\"/g)||[]).length") == 40)
check("list: 카운트 줄", str(N_EVENTS) in ctx.eval("document.getElementById('countLine').innerHTML"))
li = ctx.eval("document.getElementById('list').innerHTML")
check("list: 하트 저장 버튼(컴팩트) 렌더", li.count('class="heart"') == 40 and 'data-fav="' in li)
check("list: 썸네일 원본 imageUrl 직접 로드 + referrerpolicy", 'referrerpolicy="no-referrer"' in li and "api/img" not in li)
check("list: 주차 배지 — 컬러 이모지 대신 단색 SVG P(ico-park)로 통일", 'class="badge park"' in li and 'ico-park' in li and "🅿️" not in html, li.count("badge park"))
check("list: NEW 배지(최근 시작 행사)", 'badge new' in li)
check("list: 목록↔지도 보기 전환 버튼(정적 마크업)", 'id="viewMap"' in html and 'id="viewList"' in html and "목록" in html and "지도" in html)
check("list: 상단·하단 앱 설치 배너 주입", "promo-btn" in ctx.eval("document.getElementById('promoTop').innerHTML") and "promo-btn" in ctx.eval("document.getElementById('promoBottom').innerHTML"))
check("list: 배너 문구 '설치 준비중'(STORE_URLS 비어 있음)", "설치 준비중" in ctx.eval("document.getElementById('promoTop').innerHTML"))
check("list: 상황별 테마 칩 3개", ctx.eval("(document.getElementById('themeChips').innerHTML.match(/data-theme=/g)||[]).length") == 3 and "실내만" in ctx.eval("document.getElementById('themeChips').innerHTML") and "아이랑" in ctx.eval("document.getElementById('themeChips').innerHTML") and "주말 무료" in ctx.eval("document.getElementById('themeChips').innerHTML"))
check("list: 날짜 필터·분류·지역·빠른필터 칩 렌더", "전체 기간" in ctx.eval("document.getElementById('dateBar').innerHTML") and "곧 마감" in ctx.eval("document.getElementById('newOnly').textContent + '곧 마감' + document.getElementById('closingOnly').textContent"))
check("list: 하단 메타(데이터 기준·전체 %d건)" % N_EVENTS, UPDATED_TEXT in ctx.eval("document.getElementById('footMeta').textContent") and str(N_EVENTS) in ctx.eval("document.getElementById('footMeta').textContent"), (UPDATED_TEXT, ctx.eval("document.getElementById('footMeta').textContent")))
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
check("카드: 주차 가능 행사에 SVG P 배지(badge park + ico-park), 이모지 없음", 'badge park' in park_card and '<svg class="ico-park"' in park_card and "🅿️" not in park_card)
closing_ev = next(e for e in events if e["startDate"] <= "2027-01-01" <= e["endDate"] and e["endDate"] <= "2027-01-04")
cl_card = ctx.eval(APP + ".cardHTML(__DATA.events.find(function(e){return e.id===" + json.dumps(closing_ev["id"]) + "}), " + APP + ".statusOf(__DATA.events.find(function(e){return e.id===" + json.dumps(closing_ev["id"]) + "}), " + APP + ".TODAY))")
check("카드: 곧 마감 행사는 '곧 마감 D-N' 한 배지(별도 dday 배지 없음)", 'badge closing' in cl_card and ('곧 마감 D-' in cl_card or '곧 마감 오늘까지' in cl_card) and 'badge dday' not in cl_card, cl_card[-360:])
_emp_ev = "{id:'noimg', title:'이미지 없는 행사', startDate:'2027-01-01', endDate:'2027-02-01', region:'서울', venue:'홀', category:'전시', isFree:false, source:'TourAPI'}"
empty_card = ctx.eval(APP + ".cardHTML(" + _emp_ev + ", " + APP + ".statusOf(" + _emp_ev + ", " + APP + ".TODAY))")
check("카드: 빈 썸네일 안에는 모노그램 1자(thumb-mono)만 · thumb-cat 알약에만 카테고리명", 'class="thumb-mono"' in empty_card and '>전</span>' in empty_card and '<span class="thumb-cat">전시</span>' in empty_card and '<div class="thumb"><span>' not in empty_card, empty_card[:420])
check("모노그램: 카테고리별 1자(전시 전 · 공연 공 · 스타 ★ · 미지 분류 첫 글자)", ctx.eval(APP + ".catMono('전시')") == "전" and ctx.eval(APP + ".catMono('공연')") == "공" and ctx.eval(APP + ".catMono('스타')") == "★" and ctx.eval(APP + ".catMono('없는분류')") == "없")
new_ev = next(e for e in events if not e.get("firstSeen") and "2027-01-01" <= e["startDate"] <= "2027-01-02")
check("NEW 판별: firstSeen 없고 시작일이 2일 이내", ctx.eval(APP + ".isNewEvent(" + json.dumps(new_ev) + ", '2027-01-01')") is True)
check("NEW 판별: firstSeen 있으면 오늘/어제만", ctx.eval(APP + ".isNewEvent({startDate:'2026-12-20', firstSeen:'2027-01-01'}, '2027-01-01')") is True and ctx.eval(APP + ".isNewEvent({startDate:'2026-12-20', firstSeen:'2026-12-30'}, '2027-01-01')") is False)

# 필터: NEW · 곧 마감(D-3) · 테마 칩
ctx.eval(APP + ".state.cat='전체'; " + APP + ".state.newOnly=true; " + APP + ".renderList();")
cnt_new = ctx.eval("(document.getElementById('list').innerHTML.match(/class=\"card\"/g)||[]).length")
tot_new = ctx.eval(APP + ".visibleEvents().length")
check("필터: NEW 만 켜면 NEW 행사만", tot_new > 0 and tot_new < N_EVENTS and ctx.eval(APP + ".visibleEvents().every(function(e){return " + APP + ".isNewEvent(e, " + APP + ".TODAY);})") is True and tot_new == ctx.eval("__DATA.events.filter(function(e){return " + APP + ".statusOf(e, " + APP + ".TODAY).key !== 'ended' && " + APP + ".isNewEvent(e, " + APP + ".TODAY);}).length"), (tot_new, ctx.eval("__DATA.events.filter(function(e){return " + APP + ".isNewEvent(e, " + APP + ".TODAY);}).length")))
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
_drows = ctx.eval("document.getElementById('dRows').innerHTML")
check("상세: 주차 가능 줄에 단색 SVG P 아이콘(ico-park), 🅿️ 이모지 없음", 'ico-park' in _drows and '<dt>주차</dt><dd><svg class="ico-park"' in _drows and '🅿️' not in _drows, _drows[_drows.index('<dt>주차</dt>'):_drows.index('<dt>주차</dt>') + 500])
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
check("compact: brand title row sits ABOVE the search header (wrap > .title-line > header.top#topBar > main) and stays non-sticky",
      'class="title-line"' in html and html.index('<div class="wrap" id="appWrap">') < html.index('class="title-line"') < html.index('<header class="top" id="topBar"') < html.index('<main>')
      and 'id="todayLine"' in html and 'id="openAlert"' in html and 'id="openStamps"' in html)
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

# ================================================================== 관심 주제·키워드 알림 설정 + '내 관심사' 토글 (미니앱과 동일)
PY_TOPICS = [
    ("pet", "반려동물", ["반려동물", "애완", "강아지", "고양이", "펫", "반려견", "반려묘", "케이펫", "펫페어", "캣페어"]),
    ("aqua", "관상어·수족관", ["관상어", "수족관", "아쿠아", "수초", "비바리움", "열대어", "물고기", "아쿠아리움", "금붕어"]),
    ("auto", "자동차·모빌리티", ["자동차", "모터쇼", "모빌리티", "튜닝", "슈퍼카", "전기차", "오토살롱", "드론", "바이크"]),
    ("camp", "캠핑·아웃도어", ["캠핑", "아웃도어", "등산", "트레킹", "낚시", "백패킹", "차박", "골프"]),
    ("kids", "육아·키즈", ["육아", "키즈", "어린이", "유아", "베이비", "아동", "동화", "장난감", "체험전"]),
    ("food", "푸드·베이커리", ["푸드", "베이커리", "빵", "디저트", "커피", "맥주", "와인", "미식", "먹거리", "요리"]),
    ("beauty", "뷰티·패션", ["뷰티", "화장품", "코스메틱", "패션", "향수", "올리브영", "스타일", "주얼리"]),
    ("living", "리빙·인테리어", ["인테리어", "가구", "홈데코", "건축", "소품", "도자기", "공예", "가드닝", "식물", "원예"]),
    ("game", "게임·애니", ["게임", "애니", "캐릭터", "닌텐도", "포켓몬", "치이카와", "피규어", "코믹", "웹툰", "보드게임", "캡콤"]),
    ("art", "사진·미술", ["사진", "미술", "회화", "조각", "드로잉", "아트페어", "갤러리", "현대미술"]),
    ("biz", "재테크·창업", ["재테크", "창업", "프랜차이즈", "부동산", "투자", "스타트업", "비즈니스"]),
    ("kpop", "K-POP·콘서트", ["K-POP", "케이팝", "아이돌", "대중음악", "팬미팅", "팬콘", "쇼케이스", "BT21", "BTS", "방탄", "스트레이 키즈", "스트레이키즈", "블랙핑크", "트와이스", "엔시티", "세븐틴"]),
    ("fanmeet", "팬미팅·사인회", ["팬미팅", "팬콘", "팬사인회", "하이터치"]),
    ("greeting", "무대인사·시사회", ["무대인사", "시사회", "GV", "관객과의 대화", "제작발표회"]),
    ("theater", "연극·뮤지컬", ["뮤지컬", "연극", "아동극", "마당극", "넌버벌"]),
    ("classic", "클래식·재즈", ["클래식", "교향악", "오케스트라", "필하모닉", "재즈", "실내악", "소나타", "협주곡", "심포니", "리사이틀", "피아노", "바이올린", "첼로", "성악", "현악", "관현악"]),
    ("trad", "전통·국악", ["국악", "한국음악", "판소리", "사물놀이", "민요", "가야금", "해금", "농악", "전통무용", "한옥", "한복", "서예", "궁중"]),
    ("sci", "과학·IT·AI", ["인공지능", "AI", "로봇", "과학", "미디어아트", "디지털", "우주", "메타버스", "가상현실", "VR", "AR"]),
]
PY_TOPIC_KWS = {i: kws for i, _, kws in PY_TOPICS}
# 주제별 제외어(not): 제목·장르에 이 낱말이 들어 있으면 그 주제로 보지 않는다
PY_TOPIC_NOT = {
    "kids": ["팬미팅", "팬사인회", "팬콘", "하이터치"],
    "art": ["조각보", "조각조각", "조각들"],
    "classic": ["국악관현악"],
}
_W_FIELDS = ("title", "description", "program", "venue", "genre", "category")
_W_TOPIC_FIELDS = ("title", "genre")   # 관심 주제는 제목·장르에서만 찾는다
_W_NEG_CUES = ("금지", "제한", "불가", "불허", "금함", "불가능", "안 됨", "안됨", "안돼")
_W_NEG_WINDOW = 12
_W_NEG_STOP = re.compile(r"[.!?\n\r。,;:\(\)\[\]\{\}<>《》〈〉「」『』]")
_W_TODAY = "2027-01-01"
_W_ASCII = re.compile(r"[a-z0-9][a-z0-9 .\-]*")


def _w_hay(e):
    return " ".join(str(e.get(f) or "") for f in _W_FIELDS).lower()


def _w_topic_hay(e):
    return " ".join(str(e.get(f) or "") for f in _W_TOPIC_FIELDS).lower()


def _w_term_at(h, k, start=0):
    if _W_ASCII.fullmatch(k):
        pos = start
        while True:
            i = h.find(k, pos)
            if i < 0:
                return -1
            a = h[i - 1] if i > 0 else " "
            b = h[i + len(k)] if i + len(k) < len(h) else " "
            if not (a.isascii() and a.isalnum()) and not (b.isascii() and b.isalnum()):
                return i
            pos = i + 1
    return h.find(k, start)


def _w_has(h, k):
    k = str(k).lower()
    if not k:
        return False
    return _w_term_at(h, k, 0) >= 0


def _w_negated_after(h, end):
    tail = h[end:end + _W_NEG_WINDOW + 4]
    m = _W_NEG_STOP.search(tail)
    if m:
        tail = tail[:m.start()]
    tail = tail.lstrip()
    return any(0 <= tail.find(c) <= _W_NEG_WINDOW for c in _W_NEG_CUES)


def _w_kw_hit(h, k):
    """직접 키워드: 글 전체에서 찾되 금지·제한·불가가 바로 뒤에 붙은 부정 언급은 건너뛴다."""
    k = str(k).lower()
    if not k:
        return False
    frm = 0
    while True:
        i = _w_term_at(h, k, frm)
        if i < 0:
            return False
        if not _w_negated_after(h, i + len(k)):
            return True
        frm = i + 1


def _w_topic_hit(e, tid, hay=None):
    h = hay if hay is not None else _w_topic_hay(e)
    if any(_w_has(h, x) for x in PY_TOPIC_NOT.get(tid, [])):
        return False
    return any(_w_has(h, k) for k in PY_TOPIC_KWS[tid])


def _w_hav(lat1, lng1, lat2, lng2):
    R = 6371.0
    p1 = math.radians(lat1); p2 = math.radians(lat2)
    dp = p2 - p1; dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(min(1.0, math.sqrt(a)))


_W_LAT, _W_LNG = 37.5418, 126.84


def _w_dist(e):
    lat, lng = e.get("lat"), e.get("lng")
    if lat is None or lng is None:
        return None
    lat, lng = float(lat), float(lng)
    if not (33 <= lat <= 39 and 124 <= lng <= 132):
        return None
    return _w_hav(_W_LAT, _W_LNG, lat, lng)


def _w_rows(topics=(), kws=(), regs=(), near=False, radius=10.0):
    rows = []
    for e in events:
        if e["endDate"] < _W_TODAY:
            continue
        h = _w_hay(e)
        if topics or kws:
            if not (any(_w_topic_hit(e, t) for t in topics) or any(_w_kw_hit(h, k) for k in kws)):
                continue
        if regs or near:
            ok = e["region"] in regs
            if near:
                dd = _w_dist(e)
                if dd is not None and dd <= radius:
                    ok = True
            if not ok:
                continue
        rows.append(e)
    return rows


def _web_ctx(seed=None):
    c = quickjs.Context()
    c.set_memory_limit(512 * 1024 * 1024)
    c.eval(STUB)
    c.eval("var __DATA = " + json.dumps(d, ensure_ascii=False) + ";")
    for k, v in (seed or {}).items():
        c.eval("localStorage.setItem(%s, %s);" % (json.dumps(k), json.dumps(v)))
    c.eval(app_js)
    c.eval(APP + ".boot();")
    flush(c)
    return c


# ---- 정적 구조 (웹) ----
_w_a = html.index("<!-- alert settings sheet -->")
_w_b = html.index("<script", _w_a)
_w_sheet = html[_w_a:_w_b]
check("web alert v2: sheet has topic chips/keyword input+list/region chips/match preview + 맞는 행사 보기 (old alertCats gone)",
      all(('id="%s"' % i) in _w_sheet for i in ("alertTopics", "alertKwInput", "alertKwAdd", "alertKwMsg", "alertKws", "alertRegs", "alertMatch", "alertMatchNote", "alertShowMatches"))
      and 'id="alertCats"' not in html and "data-acat" not in app_js and "alertKey.cat" not in app_js)
check("web alert v2: notice wording matches the miniapp",
      "관심 주제·키워드와 지역을 골라 두면 안드로이드 정식 앱 출시 때 해당 새 행사만 골라 알림을 보내드려요." in html)
check("web interest toggle: #interestOnly button is inside the drawer quick-toggle row (#toggleRow) in #filterDrawer",
      '<button class="toggle" id="interestOnly" aria-pressed="false">내 관심사</button>' in html
      and html.index('id="filterDrawer"') < html.index('id="interestOnly"') < html.index('id="closingOnly"') and html.index('id="interestOnly"') > html.index('</header>'))
check("web alert v2 js: same matcher + setters + toggle wired (hayHasTerm, toggleInterestOnly, interestOnly in matchesFilters/filterChips/clearFilter)",
      "function hayHasTerm(hay, term)" in app_js and "toggleInterestOnly()" in app_js and "closest('#interestOnly')" in app_js
      and "if (state.interestOnly && !alertInterestMatch(ev)) return false;" in app_js and "{ k: 'interestOnly', label: '내 관심사' }" in app_js
      and "kind === 'interestOnly'" in app_js and "state.interestOnly = alertHasInterest();" in app_js and "state.alertOnly = alertHasRegion();" in app_js)

# ---- 주제 18종 + 매칭 건수 (웹 데이터 %d건, 오늘 2027-01-01) ----
wc = _web_ctx()
r = json.loads(wc.eval(r"""
(function(){
  var A = window.__eventsApp;
  return JSON.stringify({
    topics: A.ALERT_TOPICS.map(function(x){ return {id: x.id, label: x.label, kws: x.kws.slice(), n: A.alertTopicCount(x.id)}; }),
    fields: A.ALERT_FIELDS, topicFields: A.ALERT_TOPIC_FIELDS, total: A.alertMatchesCount() });
})()
"""))
check("web alert v2: 18 topics whose ids/labels/keywords match the design", len(r["topics"]) == 18 and [(t["id"], t["label"], t["kws"]) for t in r["topics"]] == PY_TOPICS, [t["id"] for t in r["topics"]])
check("web alert v2: 팬미팅·사인회(fanmeet)·무대인사·시사회(greeting) sit right after kpop (index 12·13), the 4 genre topics follow (14~17)",
      [(t["id"], t["label"]) for t in r["topics"][12:14]] == [("fanmeet", "팬미팅·사인회"), ("greeting", "무대인사·시사회")]
      and [t["id"] for t in r["topics"][14:]] == ["theater", "classic", "trad", "sci"], [t["id"] for t in r["topics"]])
check("web alert v2: keyword fields = title/description/program/venue/genre/category; topic fields = title+genre only", r["fields"] == ["title", "description", "program", "venue", "genre", "category"] and r["topicFields"] == ["title", "genre"], (r["fields"], r["topicFields"]))
for t in r["topics"]:
    exp = len(_w_rows(topics=[t["id"]]))
    check("web alert v2: topic '%s' match count == %d" % (t["label"], exp), t["n"] == exp, (t["n"], exp))
check("web alert v2: 4 genre topics (index 14~17) catch >= 10 live events with title+genre; aqua/auto/biz stay 0 for future fairs",
      all(t["n"] >= 10 for t in r["topics"][14:]) and all(next(t["n"] for t in r["topics"] if t["id"] == x) == 0 for x in ("aqua", "auto", "biz")),
      [(t["label"], t["n"]) for t in r["topics"][14:]])
# ---- 새 주제 2종(팬미팅·사인회 / 무대인사·시사회) 실데이터 매칭 ----
_w_fm_live = _w_rows(topics=["fanmeet"])
_w_gr_live = _w_rows(topics=["greeting"])
_w_fm_titles = [e["title"] for e in _w_fm_live]
_w_gr_titles = [e["title"] for e in _w_gr_live]
_w_present = {e["title"] for e in events}
_w_fm_known = [t for t in ("유아 첫 아시아 팬미팅: 서울", "안효섭 팬미팅 In Orbit", "케이 단독 팬미팅 리틀 플래닛") if t in _w_present]
_w_gr_known = [t for t in ("극장판 짱구는 못말려 무대인사", "앵그리버드3 2주차 무대인사", "뽀로로 극장판 하늘도시 대모험 무대인사", "영화 고딩형사 무대인사", "영화 정가네 무대인사", "영화 그래도 사랑해 개봉 GV", "현혹 시사회 및 무대인사", "god 다큐 영화 무대인사") if t in _w_present]
check("web fanmeet live: exactly 3 팬미팅 events (유아·안효섭·케이) and zero false positives — 쇼케이스 keyword removed so 온 에어/온 플로어 쇼케이스 is excluded",
      len(_w_fm_live) == 3 and len(_w_fm_known) == 3 and all(t in _w_fm_titles for t in _w_fm_known)
      and not any("쇼케이스" in t for t in _w_fm_titles),
      (len(_w_fm_live), _w_fm_titles))
check("web greeting live: catches 무대인사·시사회·GV events (>= 6 hits, incl. god 다큐 영화 무대인사 whose venue is CGV)",
      len(_w_gr_live) >= 6 and len(_w_gr_known) >= 1 and all(t in _w_gr_titles for t in _w_gr_known),
      (len(_w_gr_live), _w_gr_titles))
check("web greeting live: no hit comes from 'CGV' — no matched title/genre contains cgv, yet the CGV-venue event is matched via 무대인사",
      all("cgv" not in (e.get("title") or "").lower() and "cgv" not in (e.get("genre") or "").lower() for e in _w_gr_live)
      and all("무대인사" in e.get("title", "") for e in _w_gr_live if (e.get("title") or "").startswith("god 다큐")),
      (_w_gr_titles, [e["title"] for e in _w_gr_live if "cgv" in json.dumps(e, ensure_ascii=False).lower()]))
check("web fanmeet is a subset of kpop on live data — every fanmeet hit (팬미팅·팬콘·팬사인회·하이터치) also matches K-POP·콘서트",
      len(_w_fm_live) > 0 and all(_w_topic_hit(e, "kpop") for e in _w_fm_live),
      [(e["title"], _w_topic_hit(e, "kpop")) for e in _w_fm_live])
check("web alert v2: no selection -> all %d active events match" % N_EVENTS, r["total"] == N_EVENTS, r["total"])
r2 = json.loads(wc.eval(r"""
(function(){
  var A = window.__eventsApp;
  A.renderAlertSheet();
  var out = {topicsHtml: document.getElementById('alertTopics').innerHTML, regsHtml: document.getElementById('alertRegs').innerHTML,
    match: String(document.getElementById('alertMatch').textContent), note: document.getElementById('alertMatchNote').textContent,
    disabled: document.getElementById('alertShowMatches').disabled, summary: document.getElementById('alertSummary').textContent};
  return JSON.stringify(out);
})()
"""))
check("web alert v2: sheet renders 18 topic chips each with a count badge (3 zeros: aqua/auto/biz included) and no 내 주변 without location",
      r2["topicsHtml"].count("data-atopic=") == 18 and r2["topicsHtml"].count('class="cnt"') == 18 and r2["topicsHtml"].count('<span class="cnt">0</span>') == 3
      and "data-anear" not in r2["regsHtml"] and r2["match"] == str(N_EVENTS) and r2["disabled"] is True
      and r2["note"] == "관심 주제나 키워드를 고르면 맞는 행사를 골라 드려요", (r2["match"], r2["disabled"], r2["note"]))

# ---- 필수 검증: 반려동물 주제(제목+장르) 실데이터 — 서울 1건, 전국 2건만 ----
_w_pet_seoul = _w_rows(topics=["pet"], regs=["서울"])
_w_pet_all = _w_rows(topics=["pet"])
check("web pet topic + 서울 -> exactly 1: 2027 가낳지모 캣페어 (서울달·북서울미술관·중랑아트센터·이성건 개인전 all gone)",
      [e["title"] for e in _w_pet_seoul] == ["2027 가낳지모 캣페어"], [e["title"] for e in _w_pet_seoul])
check("web pet topic 전국 -> exactly 2: 2027 가낳지모 캣페어 + 마이펫페어2027 일산 part1",
      sorted(e["title"] for e in _w_pet_all) == sorted(["2027 가낳지모 캣페어", "마이펫페어2027 일산 part1"]), [e["title"] for e in _w_pet_all])

wp = _web_ctx()
r = json.loads(wp.eval(r"""
(function(){
  var A = window.__eventsApp; var out = {};
  A.setAlertTopic('pet', true); A.setAlertRegion('서울', true);
  out.seoulCount = A.alertMatchesCount();
  A.showAlertMatches();
  out.seoulTitles = A.visibleEvents().map(function(e){ return e.title; });
  A.setAlertRegion('서울', false);
  out.allCount = A.alertMatchesCount();
  A.showAlertMatches();
  out.allTitles = A.visibleEvents().map(function(e){ return e.title; });
  return JSON.stringify(out);
})()
"""))
check("web pet+서울 in app: alertMatchesCount == 1 and the list shows only 2027 가낳지모 캣페어",
      r["seoulCount"] == 1 and r["seoulTitles"] == ["2027 가낳지모 캣페어"], r)
check("web pet 전국 in app: alertMatchesCount == 2 and the list shows exactly the two pet fairs",
      r["allCount"] == 2 and sorted(r["allTitles"]) == sorted(["2027 가낳지모 캣페어", "마이펫페어2027 일산 part1"]), r)

# ---- 단위: 관심 주제는 제목+장르만 / 직접 키워드 부정 언급 제외 (웹) ----
wu = _web_ctx()
r = json.loads(wu.eval(r"""
(function(){
  var A = window.__eventsApp;
  function ev(o){ var e = {id:'t', title:'', startDate:'2027-01-01', endDate:'2027-01-02', region:'서울', category:'전시'}; for (var k in o) e[k] = o[k]; return e; }
  function hits(o){ var e = ev(o); var h = A.alertTopicHay(e); return A.ALERT_TOPICS.filter(function(t){ return A.alertTopicHayMatch(h, t.id); }).map(function(t){ return t.id; }); }
  function kwHit(o, k){ return A.alertKeywordHit(A.alertHay(ev(o)), k); }
  var out = {};
  out.descOnly = hits({title:'무제', description:'포켓몬 굿즈를 판매합니다'});
  out.programOnly = hits({title:'무제', program:'드론아트쇼 400대'});
  out.venueOnly = hits({title:'무제', venue:'서울시립 사진미술관 2층'});
  out.genreOnly = hits({title:'무제', genre:'현대미술'});
  out.titlePet = hits({title:'2027 가낳지모 캣페어'});
  out.fpSeouldal = hits({title:'서울달(SEOULDAL)', description:'탑승객 외 반려동물 탑승 제한'});
  out.fpArt1 = hits({title:'[서울시립 북서울미술관] 유휴공간 전시 《보편타당한 당신 - 심이다은》', description:'상상의 존재인 고양이 A씨'});
  out.fpArt2 = hits({title:'[중랑아트센터] 미디어 체험전 [반짝 깜빡 사르르]', description:'춤추는 고양이'});
  out.fpArt3 = hits({title:'이성건 개인전 《개운》', description:'강아지 반가사유상 / 반려견', program:'반려묘 소개'});
  out.kwNeg1 = kwHit({description:'탑승객 외 반려동물 탑승 제한'}, '반려동물');
  out.kwNeg2 = kwHit({description:'반려동물 출입 금지 안내'}, '반려동물');
  out.kwNeg3 = kwHit({description:'반려동물 동반 불가'}, '반려동물');
  out.kwPos1 = kwHit({description:'반려동물과 함께 산책하세요'}, '반려동물');
  out.kwPos2 = kwHit({description:'반려동물 출입 금지 구역 옆, 반려동물 동반 가능'}, '반려동물');
  out.kwPos3 = kwHit({description:'반려동물 동반 가능 (단, 대형견 제한)'}, '반려동물');
  out.kwAsciiNeg = kwHit({description:'AI 활용 금지'}, 'AI');
  out.kwAsciiPos = kwHit({description:'AI 기술 체험'}, 'AI');
  // 새 주제 2종: 팬미팅·사인회(fanmeet) / 무대인사·시사회(greeting) + GV↔CGV 경계
  out.fmTitle = hits({title:'안효섭 팬미팅 In Orbit'});
  out.fmFancon = hits({title:'아이돌 팬콘 투어'});
  out.fmSign = hits({title:'배우 팬사인회'});
  out.fmHiTouch = hits({title:'하이터치회'});
  out.fmShowcase = hits({title:'컴백 기념 쇼케이스'});
  out.fmOnAir = hits({title:'온 에어/온 플로어 쇼케이스', genre:'복합'});
  out.fmDescOnly = hits({title:'무제', description:'팬미팅 안내'});
  out.grStage = hits({title:'영화 정가네 무대인사'});
  out.grPreview = hits({title:'현혹 시사회 및 무대인사'});
  out.grGv = hits({title:'영화 그래도 사랑해 개봉 GV'});
  out.grGenreGv = hits({title:'무제', genre:'GV'});
  out.grTalk = hits({title:'관객과의 대화 진행'});
  out.grPress = hits({title:'신작 제작발표회'});
  out.grCgv = hits({title:'CGV 용산아이파크몰'});
  out.grCgv2 = hits({title:'CGV 영등포타임스퀘어 개봉'});
  out.grCgvGenre = hits({title:'무제', genre:'CGV'});
  out.gvInCgv = A.hayHasTerm('cgv 용산아이파크몰', 'GV');
  out.gvWord = A.hayHasTerm('영화 그래도 사랑해 개봉 gv', 'GV');
  out.gvVenueOnly = hits({title:'god 다큐 영화 무대인사', venue:'CGV 용산아이파크몰'});
  out.gvVenueCgvOnly = hits({title:'용산 아이파크몰 상영회', venue:'CGV 용산아이파크몰'});
  out.grDescOnly = hits({title:'무제', description:'무대인사와 시사회가 열립니다'});
  return JSON.stringify(out);
})()
"""))
check("web alert unit: topic matching uses title+genre only — description/program/venue ignored, genre still searched",
      r["descOnly"] == [] and r["programOnly"] == [] and r["venueOnly"] == [] and r["genreOnly"] == ["art"], (r["descOnly"], r["programOnly"], r["venueOnly"], r["genreOnly"]))
check("web alert unit: the 4 reported false positives no longer hit pet, 2027 가낳지모 캣페어 does",
      "pet" not in r["fpSeouldal"] and "pet" not in r["fpArt1"] and "pet" not in r["fpArt2"] and "pet" not in r["fpArt3"] and r["titlePet"] == ["pet"], (r["fpSeouldal"], r["fpArt1"], r["fpArt2"], r["fpArt3"], r["titlePet"]))
check("web kw unit: negative mentions (탑승 제한·출입 금지·동반 불가) skipped; positive mentions (plain, second occurrence, positive clause) still match",
      r["kwNeg1"] is False and r["kwNeg2"] is False and r["kwNeg3"] is False and r["kwPos1"] is True and r["kwPos2"] is True and r["kwPos3"] is True, (r["kwNeg1"], r["kwNeg2"], r["kwNeg3"], r["kwPos1"], r["kwPos2"], r["kwPos3"]))
check("web kw unit: ASCII keyword on word boundary still respects negative rule (AI 활용 금지 no, AI 기술 체험 yes)",
      r["kwAsciiNeg"] is False and r["kwAsciiPos"] is True, (r["kwAsciiNeg"], r["kwAsciiPos"]))
check("web alert unit: fanmeet finds 팬미팅·팬콘·팬사인회·하이터치 in title+genre (not description-only), and 쇼케이스 no longer hits fanmeet (온 에어/온 플로어 쇼케이스 false positive removed) while kpop keeps it",
      all("fanmeet" in r[k] for k in ("fmTitle", "fmFancon", "fmSign", "fmHiTouch")) and "fanmeet" not in r["fmDescOnly"]
      and "fanmeet" not in r["fmShowcase"] and "kpop" in r["fmShowcase"]
      and "fanmeet" not in r["fmOnAir"] and "kpop" in r["fmOnAir"],
      (r["fmTitle"], r["fmFancon"], r["fmSign"], r["fmHiTouch"], r["fmShowcase"], r["fmOnAir"], r["fmDescOnly"]))
check("web alert unit: greeting finds 무대인사·시사회·GV·관객과의 대화·제작발표회 in title or genre (not description-only)",
      all("greeting" in r[k] for k in ("grStage", "grPreview", "grGv", "grGenreGv", "grTalk", "grPress")) and "greeting" not in r["grDescOnly"],
      (r["grStage"], r["grPreview"], r["grGv"], r["grGenreGv"], r["grTalk"], r["grPress"], r["grDescOnly"]))
check("web alert unit: GV does not hit CGV — cgv in title/genre/venue is ignored (ASCII word boundary), plain GV still hits",
      "greeting" not in r["grCgv"] and "greeting" not in r["grCgv2"] and "greeting" not in r["grCgvGenre"]
      and r["gvInCgv"] is False and r["gvWord"] is True
      and "greeting" in r["gvVenueOnly"] and r["gvVenueCgvOnly"] == [],
      (r["grCgv"], r["grCgv2"], r["grCgvGenre"], r["gvInCgv"], r["gvWord"], r["gvVenueOnly"], r["gvVenueCgvOnly"]))
check("web alert unit: 팬미팅 also belongs to K-POP·콘서트 (kpop keyword kept) — fanmeet and kpop overlap as expected",
      "fanmeet" in r["fmTitle"] and "kpop" in r["fmTitle"], r["fmTitle"])

# ---- 키워드 추가/삭제 + 미리보기 ----
wk = _web_ctx()
r = json.loads(wk.eval(r"""
(function(){
  var A = window.__eventsApp; var out = {};
  out.one = A.addAlertKeyword('빵');
  document.getElementById('alertKwInput').value = '재즈';
  out.add = A.addAlertKeyword(document.getElementById('alertKwInput').value);
  out.dup = A.addAlertKeyword('재즈');
  out.after = { kws: A.alertState.keywords.slice(), kwKey: localStorage.getItem('alert.kw.재즈'), list: localStorage.getItem('alert.keywords'),
    chips: document.getElementById('alertKws').innerHTML, input: document.getElementById('alertKwInput').value,
    match: String(document.getElementById('alertMatch').textContent), disabled: document.getElementById('alertShowMatches').disabled };
  A.setAlertRegion('서울', true);
  A.renderAlertSheet();
  out.seoul = { match: String(document.getElementById('alertMatch').textContent), note: document.getElementById('alertMatchNote').textContent };
  out.on2 = A.setAlertOn(true);
  out.summaryOn = document.getElementById('alertSummary').textContent;
  out.rm = A.removeAlertKeyword('재즈');
  out.afterRm = { kws: A.alertState.keywords.slice(), kwKey: localStorage.getItem('alert.kw.재즈'), list: localStorage.getItem('alert.keywords') === null };
  out.summaryAfterRm = document.getElementById('alertSummary').textContent;
  return JSON.stringify(out);
})()
"""))
_jazz = len(_w_rows(kws=["재즈"]))
check("web kw: one-char rejected, '재즈' added (input cleared, chip, alert.kw.재즈=1, list), duplicate rejected",
      r["one"] is False and r["add"] is True and r["dup"] is False and r["after"]["kws"] == ["재즈"] and r["after"]["kwKey"] == "1"
      and r["after"]["list"] == '["재즈"]' and 'data-akwdel="재즈"' in r["after"]["chips"] and r["after"]["input"] == "", r["after"])
check("web preview: keyword 재즈 -> match count == oracle(재즈) == %d (button enabled); + 서울 -> oracle(재즈 & 서울)" % _jazz,
      r["after"]["match"] == str(_jazz) and r["after"]["disabled"] is False and r["seoul"]["match"] == str(len(_w_rows(kws=["재즈"], regs=["서울"])))
      and "재즈" in r["seoul"]["note"] and "서울" in r["seoul"]["note"], (r["after"]["match"], r["seoul"]))
check("web kw: switch on summarises '알림 조건: 재즈 · 서울 — ...'; removing 재즈 deletes alert.kw.재즈 and alert.keywords and summary falls back to 전체 주제",
      r["on2"] is True and r["summaryOn"] == "알림 조건: 재즈 · 서울 — 안드로이드 정식 앱 출시 때 이 조건으로 새 행사 알림"
      and r["rm"] is True and r["afterRm"]["kws"] == [] and r["afterRm"]["kwKey"] is None and r["afterRm"]["list"] is True
      and r["summaryAfterRm"] == "알림 조건: 전체 주제 · 서울 — 안드로이드 정식 앱 출시 때 이 조건으로 새 행사 알림", (r["afterRm"], r["summaryOn"], r["summaryAfterRm"]))

# ---- '맞는 행사 보기' + 필터 드로어 '내 관심사' 토글 ----
wi = _web_ctx()
r = json.loads(wi.eval(r"""
(function(){
  var A = window.__eventsApp; var out = {};
  // 관심사 없음 -> 시트가 열린다
  out.tap0 = A.toggleInterestOnly();
  out.sheet0 = document.getElementById('alertOverlay').classList.contains('open');
  out.pressed0 = document.getElementById('interestOnly').getAttribute('aria-pressed');
  out.n0 = A.visibleEvents().length;
  // 시트에서 주제 선택 후 '맞는 행사 보기' -> 내 관심사 필터 켜진 목록
  A.setAlertTopic('theater', true);
  A.state.cat = '공연'; A.state.q = '아무거나'; A.setDateMode('today');
  out.showRet = A.showAlertMatches();
  var v = A.visibleEvents();
  out.after = { interestOnly: A.state.interestOnly, alertOnly: A.state.alertOnly, sheetOpen: document.getElementById('alertOverlay').classList.contains('open'),
    view: A.state.view, n: v.length, alertCount: A.alertMatchesCount(), allMatch: v.every(function(e){ return A.alertInterestMatch(e); }),
    chips: A.filterChips(), summary: document.getElementById('activeFilters').innerHTML, pressed: document.getElementById('interestOnly').getAttribute('aria-pressed'),
    countLine: document.getElementById('countLine').innerHTML, cat: A.state.cat, q: A.state.q, dateMode: A.state.dateMode };
  // AND 조합: 분류 박람회
  A.state.cat = '박람회'; A.renderList();
  out.withCat = { n: A.visibleEvents().length, chips: A.filterChips() };
  A.state.cat = '전체';
  // 토글 OFF -> 전체
  out.tapOff = A.toggleInterestOnly();
  out.off = { interestOnly: A.state.interestOnly, n: A.visibleEvents().length, pressed: document.getElementById('interestOnly').getAttribute('aria-pressed'), chips: A.filterChips() };
  // 다시 ON + 지역 필터 AND
  A.toggleInterestOnly(); A.state.reg = '서울'; A.renderList();
  out.onSeoul = { n: A.visibleEvents().length, chips: A.filterChips() };
  A.state.reg = '전국';
  // 요약 칩 해제
  out.clear = { ret: A.clearFilter('interestOnly'), interestOnly: A.state.interestOnly, n: A.visibleEvents().length, pressed: document.getElementById('interestOnly').getAttribute('aria-pressed') };
  // 내 주변(등록 위치) + 주제
  A.clearLoc(); A.saveLoc(37.5418, 126.84, '화곡동'); A.setAlertNear(true); A.setAlertRegion('서울', false);
  out.nearPet = { n: A.alertMatchesCount(), note: (A.renderAlertSheet(), document.getElementById('alertMatchNote').textContent) };
  return JSON.stringify(out);
})()
"""))
_theater = len(_w_rows(topics=["theater"]))
check("web interest toggle: no saved interests -> opens the alert settings sheet, no filter on",
      r["tap0"] == "sheet" and r["sheet0"] is True and r["pressed0"] == "false" and r["n0"] == N_EVENTS, (r["tap0"], r["sheet0"], r["pressed0"]))
check("web interest toggle: '맞는 행사 보기' after picking 연극·뮤지컬 turns on 내 관심사 filter, closes sheet, lists %d matches" % _theater,
      r["showRet"] is True and r["after"]["interestOnly"] is True and r["after"]["alertOnly"] is False and r["after"]["sheetOpen"] is False
      and r["after"]["view"] == "list" and r["after"]["n"] == r["after"]["alertCount"] == _theater and r["after"]["allMatch"] is True
      and r["after"]["chips"] == [{"k": "interestOnly", "label": "내 관심사"}] and r["after"]["pressed"] == "true"
      and "내 관심사" in r["after"]["summary"] and ("<b>%d</b>" % _theater) in r["after"]["countLine"]
      and r["after"]["cat"] == "전체" and r["after"]["q"] == "" and r["after"]["dateMode"] == "all", r["after"])
check("web interest toggle: AND-combines with category (연극·뮤지컬 & 박람회) and region (연극·뮤지컬 & 서울 = %d)" % len(_w_rows(topics=["theater"], regs=["서울"])),
      r["withCat"]["n"] == len([e for e in _w_rows(topics=["theater"]) if e["category"] == "박람회"]) and [c["k"] for c in r["withCat"]["chips"]] == ["interestOnly", "cat"]
      and r["onSeoul"]["n"] == len(_w_rows(topics=["theater"], regs=["서울"])) and [c["k"] for c in r["onSeoul"]["chips"]] == ["interestOnly", "reg"], (r["withCat"], r["onSeoul"]))
check("web interest toggle: tapping again turns it off (%d back, chip gone, aria-pressed false); summary-chip clear also turns it off" % N_EVENTS,
      r["tapOff"] is False and r["off"]["interestOnly"] is False and r["off"]["n"] == N_EVENTS and r["off"]["chips"] == [] and r["off"]["pressed"] == "false"
      and r["clear"]["ret"] is True and r["clear"]["interestOnly"] is False and r["clear"]["n"] == N_EVENTS and r["clear"]["pressed"] == "false", (r["off"], r["clear"]))
check("web alert near: saveLoc then 내 주변 -> count == oracle(연극·뮤지컬 & 10km) and note shows 내 주변 10km",
      r["nearPet"]["n"] == len([e for e in _w_rows(topics=["theater"]) if _w_dist(e) is not None and _w_dist(e) <= 10.0])
      and "내 주변 10km" in r["nearPet"]["note"], r["nearPet"])

# ---- 저장 후 다시 열기: 새 키 복원 / 구버전 alert.cat.* 무시 (웹) ----
_wseed = {"alert.on": "1", "alert.topic.theater": "1", "alert.topic.classic": "1", "alert.keywords": json.dumps(["수초"], ensure_ascii=False),
          "alert.kw.수초": "1", "alert.region.서울": "1", "alert.cat.공연": "1"}
_wr = _web_ctx(_wseed)
r = json.loads(_wr.eval(r"""
(function(){ var A = window.__eventsApp; return JSON.stringify({
  topics: Array.from(A.alertState.topics).sort(), kws: A.alertState.keywords.slice(), regs: Array.from(A.alertState.regs), on: A.alertState.on,
  n: A.alertMatchesCount(), legacy: localStorage.getItem('alert.cat.공연'), summary: document.getElementById('alertSummary').textContent }); })()
"""))
_exp_w = len(_w_rows(topics=["theater", "classic"], kws=["수초"], regs=["서울"]))
check("web alert reload: topics/keywords/region/on restored; legacy alert.cat.공연 ignored and left untouched; count == oracle == %d" % _exp_w,
      r["topics"] == ["classic", "theater"] and r["kws"] == ["수초"] and r["regs"] == ["서울"] and r["on"] is True and r["n"] == _exp_w and r["legacy"] == "1", r)
check("web alert reload: summary starts '알림 조건: ' and names the restored conditions",
      r["summary"].startswith("알림 조건: ") and "연극·뮤지컬" in r["summary"] and "클래식·재즈" in r["summary"] and "수초" in r["summary"] and "서울" in r["summary"], r["summary"])
_wr2 = _web_ctx({"alert.cat.공연": "1", "alert.cat.전시": "1"})
r = json.loads(_wr2.eval("JSON.stringify({topics: window.__eventsApp.alertState.topics.size, kws: window.__eventsApp.alertState.keywords.length, n: window.__eventsApp.alertMatchesCount(), legacy: localStorage.getItem('alert.cat.공연')})"))
check("web alert legacy: alert.cat.* only -> ignored (all %d match), key left as is, no error" % N_EVENTS, r["topics"] == 0 and r["kws"] == 0 and r["n"] == N_EVENTS and r["legacy"] == "1", r)

# ================================================================== 스타 카테고리 신설 · 인기순 재배치 (웹)
# ---- 정적: CATS 순서 · 색상 토큰(라이트/다크) · 범례 · 빈 상태 안내 ----
check("star web: CATS order is 전체·팝업·스타·공연·전시·축제·박람회·문화행사",
      "const CATS = ['전체', '팝업', '스타', '공연', '전시', '축제', '박람회', '문화행사'];" in html
      and "const CATS_ALL = ['팝업', '스타', '공연', '전시', '축제', '박람회', '문화행사'];" in html)
check("star web: light --c-스타: #e11d48; and dark --c-스타: #fb7185;",
      re.search(r"--c-팝업: #B8860B;\s*\n\s*--c-스타: #e11d48;\s*\n\s*--c-문화행사: #2E7D6B;", html) is not None
      and re.search(r"--c-팝업: #E3BC55; --c-스타: #fb7185; --c-문화행사: #63B8A5;", html) is not None)
check("star web: map legend lists 스타 with --c-스타 swatch",
      '<span><i style="--c:var(--c-팝업)"></i>팝업</span><span><i style="--c:var(--c-스타)"></i>스타</span><span><i style="--c:var(--c-문화행사)"></i>문화행사</span>' in html)
check("star web: map legend puts 공연 before 전시",
      '<span><i style="--c:var(--c-공연)"></i>공연</span><span><i style="--c:var(--c-전시)"></i>전시</span>' in html
      and html.index('var(--c-공연)"></i>공연') < html.index('var(--c-전시)"></i>전시'))
check("star web: empty state has #emptyDesc span",
      '<span id="emptyDesc">검색어나 필터를 바꿔 보세요.</span>' in html)
check("star web: card/pin/landing/preview read --c-<category> (no hard-coded star CSS needed)",
      "style=\"--c:var(--c-' + esc(label) + ')\"" in html
      and "style=\"--c:var(--c-' + esc(ev.category) + ')\"" in html
      and "thumb.style.setProperty('--c', 'var(--c-' + ev.category + ')');" in html)

# ---- 런타임: 칩 순서 · 스타 필터 · 스타 전용 빈 상태 ----
# (스타 일정이 0건일 때의 빈 안내를 보기 위해 스타 항목을 뺀 데이터로 부팅한다)
ws = new_ctx(data=D_NO_STAR)
ws.eval(APP + ".boot();")
flush(ws)
rs = json.loads(ws.eval(r"""
(function(){
  var A = window.__eventsApp, out = {};
  A.resetAllFilters();
  A.state.cat = '전체'; A.renderChips();
  var chips = document.getElementById('catChips').innerHTML;
  out.chips = chips;
  out.cats = A.CATS.slice(); out.catsAll = A.CATS_ALL.slice();
  var order = ['전체', '팝업', '스타', '공연', '전시', '축제', '박람회', '문화행사'];
  out.orderOk = order.every(function(c, i){ return chips.indexOf('data-val="' + c + '"') >= 0 && (i === 0 || chips.indexOf('data-val="' + order[i - 1] + '"') < chips.indexOf('data-val="' + c + '"')); });
  out.chipCount = (chips.match(/data-val="/g) || []).length;
  out.starSwatch = chips.indexOf('<span class="swatch" style="--c:var(--c-스타)"></span>스타') >= 0;
  A.state.cat = '스타'; A.renderChips(); A.renderList();
  out.starN = A.visibleEvents().length;
  out.starEmptyFlag = A.isStarEmpty();
  out.emptyHidden = document.getElementById('empty').hidden;
  out.emptyTitle = document.getElementById('emptyTitle').textContent;
  out.emptyDesc = document.getElementById('emptyDesc').textContent;
  out.countLine = document.getElementById('countLine').innerHTML;
  out.starPressed = document.getElementById('catChips').innerHTML.indexOf('data-val="스타" aria-pressed="true"') >= 0;
  A.state.cat = '전체'; A.renderChips(); A.renderList();
  out.backEmptyDesc = document.getElementById('emptyDesc').textContent;
  out.backN = A.visibleEvents().length;
  var starEv = {id:'star-test', title:'아이돌 팬미팅', category:'스타', region:'서울', venue:'고척스카이돔',
    startDate:'2027-01-10', endDate:'2027-01-10', priceText:'요금 정보 없음', isFree:null,
    officialUrl:'https://example.com/', source:'테스트', lat:37.5, lng:126.9, address:'서울 구로구 경인로 430'};
  var card = A.cardHTML(starEv, A.statusOf(starEv, A.TODAY));
  out.cardStar = card.indexOf('--c:var(--c-스타)') >= 0 && card.indexOf('>스타<') >= 0;
  return JSON.stringify(out);
})()
"""))
check("star web: runtime CATS order 전체·팝업·스타·공연·전시·축제·박람회·문화행사",
      rs["cats"] == ["전체", "팝업", "스타", "공연", "전시", "축제", "박람회", "문화행사"]
      and rs["catsAll"] == ["팝업", "스타", "공연", "전시", "축제", "박람회", "문화행사"], (rs["cats"], rs["catsAll"]))
check("star web: chips render in popular order with 스타 between 팝업 and 공연 (8 chips)",
      rs["orderOk"] is True and rs["chipCount"] == 8, (rs["orderOk"], rs["chipCount"]))
check("star web: 스타 chip has its own swatch --c-스타",
      rs["starSwatch"] is True, rs["chips"][:400])
check("star web: choosing 스타 filters on category 스타 (0 events now)",
      rs["starN"] == 0 and rs["starPressed"] is True and rs["starEmptyFlag"] is True, (rs["starN"], rs["starPressed"], rs["starEmptyFlag"]))
check("star web: empty state shows '아직 등록된 공식 스타 일정이 없어요' + '매일 오전 7시 후보함에서 … 업데이트'",
      rs["emptyHidden"] is False and rs["emptyTitle"] == "아직 등록된 공식 스타 일정이 없어요"
      and "매일 오전 7시 후보함에서" in rs["emptyDesc"] and "업데이트" in rs["emptyDesc"], (rs["emptyTitle"], rs["emptyDesc"]))
check("star web: star empty notice keeps the count line honest (0건)",
      "<b>0</b>" in rs["countLine"], rs["countLine"])
check("star web: back to 전체 restores default empty hint and full list",
      rs["backEmptyDesc"] == "검색어나 필터를 바꿔 보세요." and rs["backN"] == N_NO_STAR, (rs["backEmptyDesc"], rs["backN"]))
check("star web: card for a 스타 event uses --c-스타 and the 스타 label", rs["cardStar"] is True)

# ---- 스타 일정이 0건일 때 지도 보기의 빈 안내 ----
wsm = new_ctx(with_L=True, data=D_NO_STAR)
wsm.eval(APP + ".boot();")
flush(wsm)
wsm.eval(APP + ".state.cat = '스타'; " + APP + ".renderChips(); " + APP + ".renderList();")
wsm.eval(APP + ".setView('map');")
check("star web: map view with 스타 selected (0 events) shows the star empty notice, no pins",
      wsm.eval("document.getElementById('mapEmpty').hidden") is False
      and "아직 등록된 공식 스타 일정이 없어요" in wsm.eval("document.getElementById('mapEmpty').innerHTML")
      and "매일 오전 7시 후보함에서" in wsm.eval("document.getElementById('mapEmpty').innerHTML")
      and wsm.eval("__L.groups.length > 0 ? __L.groups[0].layers.length : 0") == 0,
      (wsm.eval("document.getElementById('mapEmpty').hidden"), wsm.eval("document.getElementById('mapEmpty').innerHTML")))

# ---- 스타 일정이 1건 있으면: 필터에 잡히고 핀도 --c-스타, 빈 안내는 숨는다 ----
wst = new_ctx(with_L=True, data=D_NO_STAR)
wst.eval("__DATA.events.push({id:'star-test', title:'아이돌 팬미팅', category:'스타', region:'서울', venue:'고척스카이돔', startDate:'2027-01-10', endDate:'2027-01-10', priceText:'요금 정보 없음', isFree:null, officialUrl:'https://example.com/', source:'테스트', lat:37.5, lng:126.9, address:'서울 구로구 경인로 430'});")
wst.eval(APP + ".boot();")
flush(wst)
wst.eval(APP + ".state.cat = '스타'; " + APP + ".renderChips(); " + APP + ".renderList();")
check("star web: a registered 스타 event is listed under the 스타 chip (not star-empty)",
      wst.eval(APP + ".visibleEvents().length") == 1 and wst.eval(APP + ".visibleEvents()[0].id") == "star-test"
      and wst.eval(APP + ".isStarEmpty()") is False and wst.eval("document.getElementById('empty').hidden") is True,
      (wst.eval(APP + ".visibleEvents().length"), wst.eval(APP + ".isStarEmpty()"), wst.eval("document.getElementById('empty').hidden")))
wst.eval(APP + ".setView('map');")
ic_star = json.loads(wst.eval("JSON.stringify(__L.groups[0].layers[0].opt.icon.icon)"))
check("star web: map pin for a 스타 event uses --c-스타 and aria/label title",
      "--c:var(--c-스타)" in ic_star["html"] and wst.eval("document.getElementById('mapEmpty').hidden") is True, ic_star)

# ---- collect.py 스타 분류 규칙 (웹 사본) ----
import importlib.util as _ilu2
_cspec = _ilu2.spec_from_file_location("events_collect_web", os.path.join(BASE, "collect.py"))
_cmod = _ilu2.module_from_spec(_cspec)
_cspec.loader.exec_module(_cmod)
check("star collect web: keywords 팬미팅/무대인사/팬사인회/쇼케이스/포토월/제작발표회 → 스타",
      all(_cmod.is_star_event(t) for t in ["아이돌 팬미팅 개최", "팬 미팅", "영화 무대인사 확정", "팬사인회 개최", "앨범 발매 기념 쇼케이스", "포토월 행사", "드라마 제작발표회"]))
check("star collect web: 뮤지컬 쇼케이스·온 에어/온 플로어 쇼케이스 같은 공연 쇼케이스는 제외",
      _cmod.is_star_event("뮤지컬 쇼케이스", "뮤지컬") is False and _cmod.is_star_event("온 에어/온 플로어 쇼케이스", "복합") is False)
check("star collect web: 해외 일정(일본·도쿄·대만·베이징·북미·아시아 투어) 제외, 국내는 포함",
      all(_cmod.is_star_event(t) is False for t in ["일본 팬미팅", "도쿄 팬사인회", "대만 팬미팅", "베이징 팬미팅", "북미 투어 무대인사", "아시아 단독 팬미팅 투어"])
      and _cmod.is_star_event("부산·대구→서울 무대인사 확정") is True)
check("star collect web: apply_star_category reclassifies star rows only; main calls it; current %d has none left" % N_EVENTS,
      _cmod.apply_star_category([{"title": "아이돌 팬미팅", "category": "공연"}, {"title": "봄 전시회", "category": "전시"}]) == 1
      and "star_n = apply_star_category(dedup)" in c_src
      and all(not _cmod.is_star_event(e.get("title", ""), e.get("genre", "")) or e.get("category") == "스타" for e in events),
      [e["id"] for e in events if _cmod.is_star_event(e.get("title", ""), e.get("genre", "")) and e.get("category") != "스타"][:5])

# ---- collect_popup_rss.py: fanmeeting · star_event 해외 일정 제외 ----
_rspec = _ilu2.spec_from_file_location("events_rss_web", os.path.join(BASE, "collect_popup_rss.py"))
_rmod = _ilu2.module_from_spec(_rspec)
_rspec.loader.exec_module(_rmod)
check("star rss: overseas_reason catches 일본/도쿄/대만/마카오/베이징/중국/북미/중남미/유럽/아시아 투어",
      all(_rmod.overseas_reason(t) for t in ["일본 팬미팅", "도쿄 팬미팅", "대만 팬미팅", "마카오 팬사인회", "베이징 팬미팅", "중국 쇼케이스",
                                              "북미 투어 무대인사", "중남미까지 글로벌 팬미팅 투어", "유럽 팬미팅", "첫 아시아 단독 팬미팅 투어", "첫 日 단독 팬미팅"]),
      [(t, _rmod.overseas_reason(t)) for t in ["일본 팬미팅", "도쿄 팬미팅", "대만 팬미팅", "마카오 팬사인회", "베이징 팬미팅", "중국 쇼케이스",
                                              "북미 투어 무대인사", "중남미까지 글로벌 팬미팅 투어", "유럽 팬미팅", "첫 아시아 단독 팬미팅 투어", "첫 日 단독 팬미팅"]])
check("star rss: domestic titles are kept (부산·대구→서울 무대인사, 서울 팬미팅, 국내 팬사인회)",
      all(_rmod.overseas_reason(t) is None for t in ["류승룡·박해준·옹성우 총출동…'정가네' 부산·대구→서울 무대인사 확정", "서울 팬미팅 개최", "신곡 발매 기념 팬사인회 개최", "영화 무대인사 일정"]))
check("star rss: package constants keep OVERSEAS_KINDS = fanmeeting, star_event and only those kinds get filtered",
      _rmod.OVERSEAS_KINDS == ("fanmeeting", "star_event") and "if kind in OVERSEAS_KINDS and overseas_reason(text):" in open(os.path.join(BASE, "collect_popup_rss.py"), encoding="utf-8").read())
cand = json.load(open(os.path.join(BASE, "docs", "popup_candidates.json"), encoding="utf-8"))
ov_left = [it["title"] for it in cand["items"] if it["kind"] in ("fanmeeting", "star_event") and _rmod.overseas_reason(it.get("title", ""))]
check("star rss: docs/popup_candidates.json has no overseas fanmeeting/star_event candidates left",
      len(ov_left) == 0, ov_left[:5])
check("star rss: candidate counts match items and both domestic kinds remain",
      cand["count"] == len(cand["items"])
      and cand["counts"].get("fanmeeting", 0) > 0 and cand["counts"].get("star_event", 0) > 0
      and all(cand["counts"][k] == sum(1 for it in cand["items"] if it["kind"] == k) for k in cand["counts"]),
      (cand["count"], len(cand["items"]), cand["counts"]))
# ---- 2027-01-02 스타 쿼리 확장·용어 확장 ----
_q = _rmod.QUERIES
check("star rss expand: 기존 popup/fanmeeting/star_event/expo 쿼리 유지 + 스타 확장 쿼리(팬콘·티켓 오픈·예매·무대인사 확정·GV·쇼케이스 개최·북토크·토크쇼·하이터치)",
      sum(1 for k, q in _q if k == "popup") == 5 and sum(1 for k, q in _q if k == "expo") == 2
      and all(any(k == kk and t in q for k, q in _q) for kk, t in [
          ("fanmeeting", "팬미팅 개최"), ("fanmeeting", "K팝 팬미팅 서울"), ("fanmeeting", "아이돌 팬미팅 예매"),
          ("fanmeeting", "팬콘"), ("fanmeeting", "팬미팅 티켓 오픈"), ("fanmeeting", "팬미팅 예매"), ("fanmeeting", "하이터치"),
          ("star_event", "영화 무대인사 일정"), ("star_event", "팬사인회 개최 서울"), ("star_event", "쇼케이스 포토월 행사"),
          ("star_event", "무대인사 확정"), ("star_event", "관객과의 대화 GV"), ("star_event", "쇼케이스 개최"),
          ("star_event", "팬사인회 개최"), ("star_event", "북토크"), ("star_event", "토크쇼"), ("star_event", "제작발표회")])
      and len(_q) >= 25, [q for _, q in _q])
check("star rss expand: matches_kind — fanmeeting은 팬미팅·팬콘·하이터치, star_event는 GV(단어 경계)·시사회·북토크·토크쇼까지 받고 CGV는 거른다",
      all(_rmod.matches_kind("fanmeeting", t) for t in ["아이돌 팬미팅", "팬콘 개최", "하이터치회"]) and
      all(_rmod.matches_kind("star_event", t) for t in ["영화 GV 개최", "시사회", "북토크 개최", "토크쇼", "무대인사 확정"]) and
      _rmod.matches_kind("star_event", "CGV 영등포타임스퀘어 개봉") is False)
check("star rss expand: 해외 日 표현('日 첫 쇼케이스'·'日 3개 도시'·열도)도 해외 일정으로 제외",
      all(_rmod.overseas_reason(t) for t in ["열도 사로잡은 라잇썸, 日 첫 쇼케이스 2회차 전석 매진", "키스오브라이프, 日 3개 도시서 팬콘 투어 개최"])
      and _rmod.overseas_reason("서울 팬미팅 개최") is None and _rmod.overseas_reason("부산·대구→서울 무대인사 확정") is None)
# ================================================================== K-POP·콘서트 관심사(대중음악) + KOPIS 대중음악 상한
check("kpop web: label K-POP·콘서트 + keyword 대중음악, id kpop kept",
      "{ id: 'kpop', label: 'K-POP·콘서트', kws: ['K-POP', '케이팝', '아이돌', '대중음악'," in html
      and "{ id: 'kpop', label: 'K-POP·아이돌'" not in html)
wkk = new_ctx()
wkk.eval(APP + ".boot();")
flush(wkk)
rkk = json.loads(wkk.eval(r"""
(function(){
  var A = window.__eventsApp, out = {};
  var t = A.ALERT_TOPICS.filter(function(x){ return x.id === 'kpop'; })[0];
  out.id = t.id; out.label = t.label; out.hasGenreKw = t.kws.indexOf('대중음악') >= 0;
  out.count = A.alertTopicCount('kpop');
  var dm = __DATA.events.filter(function(e){ return e.genre === '대중음악'; });
  out.dmTotal = dm.length;
  out.dmMatched = dm.filter(function(e){ return A.alertTopicHayMatch(A.alertTopicHay(e), 'kpop'); }).length;
  out.totalMatched = __DATA.events.filter(function(e){ return A.alertTopicHayMatch(A.alertTopicHay(e), 'kpop'); }).length;
  return JSON.stringify(out);
})()
"""))
check("kpop web: id 'kpop' kept, label 'K-POP·콘서트', keyword 대중음악 present",
      rkk["id"] == "kpop" and rkk["label"] == "K-POP·콘서트" and rkk["hasGenreKw"] is True, rkk)
check("kpop web: every KOPIS 대중음악 event matches the K-POP·콘서트 topic (title+genre)",
      rkk["dmTotal"] > 0 and rkk["dmMatched"] == rkk["dmTotal"], (rkk["dmMatched"], rkk["dmTotal"]))
check("kpop web: live match count == oracle == %d (대중음악 %d + 제목·키워드 %d)" % (len(_w_rows(topics=["kpop"])), rkk["dmTotal"], len(_w_rows(topics=["kpop"])) - rkk["dmTotal"]),
      rkk["count"] == rkk["totalMatched"] == len(_w_rows(topics=["kpop"])) and rkk["count"] >= rkk["dmTotal"],
      (rkk["count"], rkk["totalMatched"], rkk["dmTotal"], len(_w_rows(topics=["kpop"]))))
# ---- 스타 실데이터: 스타 카테고리에 검증된 일정이 있으면 빈 안내 없이 칩·카드·핀이 보인다 ----
if N_STAR > 0:
    wsr = new_ctx(with_L=True)
    wsr.eval(APP + ".boot();")
    flush(wsr)
    wsr.eval(APP + ".state.cat = '스타'; " + APP + ".renderChips(); " + APP + ".renderList();")
    wsr.eval(APP + ".setView('map');")
    check("star web live: %d건의 스타 일정이 칩 필터에 잡히고 빈 안내가 숨는다" % N_STAR,
          wsr.eval(APP + ".visibleEvents().length") == N_STAR and wsr.eval(APP + ".isStarEmpty()") is False
          and wsr.eval("document.getElementById('empty').hidden") is True
          and all(e["category"] == "스타" for e in STAR_EVENTS),
          (wsr.eval(APP + ".visibleEvents().length"), wsr.eval(APP + ".isStarEmpty()"), wsr.eval("document.getElementById('empty').hidden")))
    check("star web live: 스타 카테고리 events.json 항목은 제목·날짜·장소·좌표를 갖춘다",
          all(e.get("title") and e.get("startDate") and e.get("endDate") and e.get("venue") and e.get("lat") is not None for e in STAR_EVENTS),
          [(e.get("title"), e.get("venue")) for e in STAR_EVENTS])
_other_collect = open(os.path.abspath(os.path.join(BASE, "..", "event-app-api-4sources", "collect.py")), encoding="utf-8").read()
check("KOPIS 대중음악 상한 상향: collect.py 두 사본 모두 대중음악 100건(다른 장르 그대로)",
      dict(_cmod.KOPIS_QUOTA)["대중음악"] == 100 and '("대중음악", 100), ("뮤지컬", 30), ("클래식", 25), ("연극", 20),' in c_src
      and '("대중음악", 100), ("뮤지컬", 30), ("클래식", 25), ("연극", 20),' in _other_collect
      and [(g, q) for g, q in _cmod.KOPIS_QUOTA] == [("대중음악", 100), ("뮤지컬", 30), ("클래식", 25), ("연극", 20), ("서커스/마술", 12), ("한국음악(국악)", 10), ("무용(서양/한국무용)", 6), ("복합", 4)],
      _cmod.KOPIS_QUOTA)

# ================================================================== RSS 후보 → Gemini 무인 자동 검증 파이프라인
_gspec = _ilu2.spec_from_file_location("events_gemini_web", os.path.join(BASE, "enrich_rss_gemini.py"))
_gmod = _ilu2.module_from_spec(_gspec)
_gspec.loader.exec_module(_gmod)
_g_src = open(os.path.join(BASE, "enrich_rss_gemini.py"), encoding="utf-8").read()
_wf = open(os.path.join(BASE, ".github", "workflows", "update-events.yml"), encoding="utf-8").read()
_auto = json.load(open(os.path.join(BASE, "docs", "auto_rss_events.json"), encoding="utf-8"))
_gcache = json.load(open(os.path.join(BASE, "docs", "auto_rss_cache.json"), encoding="utf-8"))
REF_DAY = "2027-01-01"   # 웹 테스트 기준일

check("gemini pipeline: v1beta generateContent + responseSchema JSON + flash 모델 폴백(2.5-flash 포함)",
      "generativelanguage.googleapis.com/v1beta/models/%s:generateContent" in _g_src and "gemini-2.5-flash" in _g_src
      and '"responseSchema": RESPONSE_SCHEMA' in _g_src and "responseMimeType" in _g_src
      and "gemini-3.5-flash-lite" in _g_src)
check("gemini pipeline: User-Agent 상수에 Pickle 없음 · 기사용은 브라우저 UA · Nominatim 은 EventsNowGeocoder/1.0 · 1초 이상 간격",
      "pickle" not in (_gmod.READER_UA + _gmod.GEO_UA).lower() and _gmod.READER_UA.startswith("Mozilla/5.0")
      and _gmod.GEO_UA == "EventsNowGeocoder/1.0" and _gmod.NOMINATIM_INTERVAL >= 1.0, (_gmod.READER_UA[:40], _gmod.GEO_UA))
check("gemini pipeline: GEMINI_API_KEY 없으면 조용히 경고 후 exit 0 (events.json 갱신을 깨지 않음)",
      "if not key:" in _g_src and "return 0" in _g_src and 'os.environ.get("GEMINI_API_KEY")' in _g_src)
check("gemini pipeline: link 기준 캐시(docs/auto_rss_cache.json) + 1회 최대 20건(--limit) + 원문 URL 해석",
      _gmod.MAX_NEW_PER_RUN == 20 and "auto_rss_cache.json" in _g_src and "resolve_article_url" in _g_src and "batchexecute" in _g_src)
_today = _gmod.today_kst()
_ok_res = {"isRealEvent": True, "isDomesticKorea": True, "category": "스타", "title": "아이돌 팬미팅", "startDate": _today, "endDate": _today,
           "venue": "고척스카이돔", "region": "서울", "address": "", "genre": "팬미팅", "confidence": "high", "reason": "테스트"}
_cand = {"kind": "fanmeeting", "title": "아이돌 팬미팅 개최"}
_g1 = _gmod.check_gate(_ok_res, _cand, _today)
check("gemini gate: 고신뢰·국내·미래 일정 통과 → 이벤트 필드",
      _g1[0] is True and _g1[2]["category"] == "스타" and _g1[2]["venue"] == "고척스카이돔" and _g1[2]["genre"] == "팬미팅", _g1)
_bad = [
    ({**_ok_res, "confidence": "medium"}, "confidence"),
    ({**_ok_res, "isDomesticKorea": False}, "국내"),
    ({**_ok_res, "isRealEvent": False}, "실제"),
    ({**_ok_res, "startDate": "2026-12-20", "endDate": "2026-12-31"}, "종료"),
    ({**_ok_res, "startDate": "2027-01-31", "endDate": "2027-01-01"}, "startDate>endDate"),
    ({**_ok_res, "endDate": ""}, "endDate"),
    ({**_ok_res, "startDate": ""}, "startDate"),
    ({**_ok_res, "venue": "서울"}, "장소"),
    ({**_ok_res, "venue": "미정"}, "장소"),
    ({**_ok_res, "venue": "온라인"}, "장소"),
    ({**_ok_res, "venue": "해외"}, "장소"),
    ({**_ok_res, "venue": "서울·대구·부산 극장"}, "장소"),
    ({**_ok_res, "category": "전시"}, "category"),
    ({**_ok_res, "title": "팝업스토어"}, "행사명"),
]
_bad_results = [_gmod.check_gate(r, _cand, _today) for r, _kw in _bad]
check("gemini gate: 지어내기·모호한 14종 판정을 모두 탈락시킨다(사유 포함)",
      all(not res[0] and _kw in res[1] for res, (_r, _kw) in zip(_bad_results, _bad)), _bad_results)
_tr = _gmod.check_gate({**_ok_res, "venue": "롯데시네마 광복 등 전국 주요 극장", "region": "부산"}, _cand, _today)
check("gemini gate: '… 등 전국 주요 극장' 꼬리를 잘라 대표 장소만 남긴다",
      _tr[0] is True and _tr[2]["venue"] == "롯데시네마 광복" and _tr[2]["region"] == "부산", _tr)
_oe = _gmod.check_gate({**_ok_res, "venue": "롯데시네마 노원 외"}, _cand, _today)
check("gemini gate: '롯데시네마 노원 외' 꼬리 제거(단 '해외' 같은 낱말은 건드리지 않는다)",
      _oe[0] is True and _oe[2]["venue"] == "롯데시네마 노원", _oe)
# ---- 2027-01-02 스타(star_event) 다중 극장/도시 무대인사 허용 ----
_star_cand = {"kind": "star_event", "title": "'고딩형사' 서울·대구·부산 무대인사 확정"}
_star_art = "‘고딩형사’가 1월 1일 수상한 전학생 특별 무대인사를 시작으로 서울·대구·부산까지 이어지는 무대인사 일정을 확정했다."
_sm = _gmod.check_gate({**_ok_res, "title": "영화 고딩형사 무대인사", "venue": "서울·대구·부산 극장", "region": "서울",
                         "description": "고딩형사 배우들이 새해 무대인사를 진행한다."}, _star_cand, _today, _star_art)
check("gemini gate star multi: star_event 다중 도시('서울·대구·부산 극장')는 대표 도시 1곳 + 전체 목록을 description에 넣어 통과",
      _sm[0] is True and _sm[2]["venue"] == "서울" and _sm[2]["region"] == "서울"
      and "서울·대구·부산" in _sm[2]["description"], _sm)
_sm2 = _gmod.check_gate({**_ok_res, "title": "뽀로로 극장판 무대인사", "venue": "메가박스 고양스타필드·롯데시네마 김포공항", "region": "경기",
                          "description": "개봉주 무대인사를 진행한다."}, _star_cand, _today,
                         "개봉 당일인 1일에는 메가박스 고양스타필드, 롯데시네마 김포공항에서 관객들과 만난다.")
check("gemini gate star multi: 여러 극장 나열은 가장 앞선 대표 극장 1곳만 venue에 남기고 나머지는 description에 보존",
      _sm2[0] is True and _sm2[2]["venue"] == "메가박스 고양스타필드" and _sm2[2]["region"] == "경기"
      and "롯데시네마 김포공항" in _sm2[2]["description"], _sm2)
_sm3 = _gmod.check_gate({**_ok_res, "title": "영화 고딩형사 무대인사", "venue": "서울·대구·부산 극장"}, _star_cand, _today, "관련 없는 본문")
check("gemini gate star multi: 대표 도시가 기사 본문에 없으면 탈락(지어내기 0%)", _sm3[0] is False and "장소" in _sm3[1], _sm3)
_bad_star = [_gmod.check_gate({**_ok_res, "venue": v}, _star_cand, _today, _star_art) for v in ("전국 주요 극장", "각 지역", "미정", "온라인", "해외", "")]
check("gemini gate star multi: '전국 주요 극장'·'각 지역'·미정·온라인·해외·빈 값은 star_event도 계속 탈락",
      all(not r[0] and "장소" in r[1] for r in _bad_star), _bad_star)
check("gemini gate star multi: 다중 도시 허용은 star_event에만 — fanmeeting은 '서울·대구·부산 극장' 그대로 탈락",
      _gmod.check_gate({**_ok_res, "venue": "서울·대구·부산 극장"}, _cand, _today, _star_art)[0] is False)
check("gemini pipeline: --requeue-rejected·--prefer-star 옵션과 스타 장르 확장(GV·시사회·팬콘·북토크 등)",
      '"--requeue-rejected"' in _g_src and '"--prefer-star"' in _g_src and "def pick_candidates(cands, cache, limit, priority_keys=None, prefer_star=False)" in _g_src
      and all(g in _gmod.STAR_GENRES for g in ("팬미팅", "팬콘", "하이터치", "무대인사", "GV", "시사회", "팬사인회", "쇼케이스", "포토월", "제작발표회", "북토크", "토크쇼")))
check("gemini gate: 출연·소개·가격·시간을 필드로 옮긴다(가격 '무료' → isFree=true, '전석 8만원' → false)",
      _gmod.check_gate({**_ok_res, "cast": "레드, 실버", "description": "소개", "price": "무료", "hours": "14:00"}, _cand, _today)[2]["isFree"] is True
      and _gmod.check_gate({**_ok_res, "price": "전석 88,000원"}, _cand, _today)[2]["isFree"] is False
      and _gmod.check_gate({**_ok_res, "price": ""}, _cand, _today)[2]["isFree"] is None)
check("gemini pipeline: 응답 스키마에 cast·description·price·hours 포함",
      all(k in _gmod.RESPONSE_SCHEMA["properties"] and k in _gmod.RESPONSE_SCHEMA["required"] for k in ("cast", "description", "price", "hours")))
check("gemini pipeline: og:image 추출(https만·로고/기본이미지 제외) → imageUrl",
      _gmod.extract_og_image('<meta property="og:image" content="https://img.example.com/a.jpg">') == "https://img.example.com/a.jpg"
      and _gmod.extract_og_image('<meta property="og:image" content="http://img.example.com/a.jpg">') == ""
      and _gmod.extract_og_image('<meta property="og:image" content="https://x.com/logo_default.png">') == "")

_auto_star = [it for it in _auto["items"] if it["category"] == "스타"]
check("auto_rss_events.json: 스타 %d건 모두 출연진(cast)·소개(description)·대표 사진(og:image)을 갖췄다" % len(_auto_star),
      len(_auto_star) >= 1 and all(it.get("cast") and it.get("description") and str(it.get("imageUrl", "")).startswith("https://") for it in _auto_star),
      [(it.get("title"), it.get("cast"), bool(it.get("description")), it.get("imageUrl", "")[:40]) for it in _auto_star])
check("auto_rss_events.json: 검증 항목마다 기사 og:image(https) 대표 사진·소개·가격/시간 필드가 있다",
      all(str(it.get("imageUrl", "")).startswith("https://") and it.get("description") for it in _auto["items"])
      and all((it.get("priceText") or "") and "isFree" in it for it in _auto["items"]),
      [(it.get("title"), it.get("priceText"), it.get("timeText")) for it in _auto["items"]])
check("auto_rss_events.json: %d건 — id(rss-해시)·제목·분류(팝업/스타)·날짜·장소·좌표·원문 링크·출처 충족" % len(_auto["items"]),
      _auto["count"] == len(_auto["items"]) and all(
          str(it.get("id", "")).startswith("rss-") and it.get("title") and it.get("category") in ("팝업", "스타")
          and _gmod.valid_date(it.get("startDate")) and _gmod.valid_date(it.get("endDate")) and it["startDate"] <= it["endDate"]
          and it["endDate"] >= REF_DAY and it.get("venue") and it.get("lat") is not None and it.get("lng") is not None
          and str(it.get("officialUrl", "")).startswith("http") and "news.google.com" not in it.get("officialUrl", "")
          and it.get("source") == "뉴스 검증(자동)" for it in _auto["items"]), _auto["items"][:1])
_ev_auto = [e for e in events if e.get("source") == "뉴스 검증(자동)"]
check("events.json: auto_rss_events.json 검증 통과분이 '뉴스 검증(자동)' 출처로 병합(%d건) — id 일치, 기사 원문 링크" % len(_ev_auto),
      {e["id"] for e in _ev_auto} == {it["id"] for it in _auto["items"]} and len(_ev_auto) == len(_auto["items"])
      and all("news.google.com" not in e.get("officialUrl", "") and e.get("link") for e in _ev_auto), [e["id"] for e in _ev_auto])
check("events.json: 카테고리 합계·sources 합계 = totalCount = %d, 스타 %d건 포함" % (N_EVENTS, N_STAR),
      sum(d["categories"].values()) == d["totalCount"] == len(events) and N_STAR >= sum(1 for it in _auto["items"] if it["category"] == "스타")
      and d["sources"].get("뉴스 검증(자동)", 0) == len(_ev_auto) and N_STAR >= 1)
check("auto_rss_cache.json: link 기준 판정 캐시 %d건(성공/탈락) + 성공 모델 기록(%s)" % (len(_gcache["items"]), _gcache.get("model")),
      len(_gcache["items"]) >= 10 and all(v.get("status") in ("accepted", "rejected") for v in _gcache["items"].values())
      and bool(_gcache.get("model")))
check("collect.py: docs/auto_rss_events.json 의 endDate>=오늘 검증 항목만 events.json 에 병합한다",
      'AUTO_RSS_SOURCE = "뉴스 검증(자동)"' in c_src and "def collect_auto_rss()" in c_src and "auto_rss_events.json" in c_src
      and "(AUTO_RSS_SOURCE, collect_auto_rss)" in c_src and "if end < TODAY:" in c_src)
check("collect.py: apply_star_category 는 뉴스 검증(자동) 항목의 Gemini 분류를 덮어쓰지 않는다",
      _cmod.apply_star_category([{"title": "아이돌 팬미팅 팝업", "category": "팝업", "source": "뉴스 검증(자동)"}]) == 0)
check("workflow: Collect popup news candidates 바로 뒤 Enrich RSS candidates with Gemini (continue-on-error, GEMINI_API_KEY, --merge-events)",
      "python3 collect_popup_rss.py" in _wf and _wf.index("python3 collect_popup_rss.py") < _wf.index("enrich_rss_gemini.py --merge-events")
      and re.search(r"- name: Enrich RSS candidates with Gemini[^\n]*\n\s+continue-on-error: true\n\s+env:\n\s+GEMINI_API_KEY: \$\{\{ secrets\.GEMINI_API_KEY \}\}\n\s+run: python3 enrich_rss_gemini\.py --merge-events", _wf) is not None,
      _wf[-900:])
check("workflow: 커밋 대상에 docs/auto_rss_events.json · docs/auto_rss_cache.json 포함",
      "git add docs/events.json docs/popup_candidates.json docs/auto_rss_events.json docs/auto_rss_cache.json" in _wf)
check("web: SOURCE_LABEL 에 '뉴스 검증(자동)' → '뉴스 검증' 표시",
      "'뉴스 검증(자동)': '뉴스 검증'" in html)

# ================================================================== 다녀온 스탬프 + 공유 카드 · sponsored 상단 고정 스위치
# ---- 정적 구조 ----
check("stamp: 상세 시트에 다녀왔어요 토글 버튼(#dStamp) + 다녀온 기록 시트(#stampOverlay) + 스탬프 카드 공유",
      'id="dStamp"' in html and 'id="dStampTxt">다녀왔어요<' in html and 'class="overlay" id="stampOverlay"' in html
      and 'id="stampShare"' in html and '스탬프 카드 공유' in html and 'sheet-body stamp-body' in html)
check("stamp: sticky 2줄 헤더는 그대로 — 다녀온 기록은 제목줄 컴팩트 버튼 + 필터 드로어에",
      'id="openStamps"' in html and 'id="openStampsDrawer"' in html and html.count('class="strip"') == 7 and 'class="strip" id="stamp' not in html)
_stamp_css = re.search(r"\.stamp-body \{([^}]*)\}", html).group(1)
check("stamp: 시트 내부 .sheet-body 스크롤(touch-action: pan-y · overscroll-behavior: contain), 바깥 .overlay 로 body.sheet-lock",
      "overflow-y: auto" in _stamp_css and "touch-action: pan-y" in _stamp_css and "overscroll-behavior: contain" in _stamp_css
      and ".stamp-sheet { display: flex; flex-direction: column; overflow: hidden;" in html)
check("stamp: 저장 키 stamp.<id> · stamp.list (fav.* · loc.* · alert.* 와 분리)",
      "STAMP_LIST_KEY = 'stamp.list'" in html and "const stampKey = id => 'stamp.' + id;" in html
      and "const favKey = id => 'fav.' + id;" in html and "const alertKey = {" in html)
check("stamp card: Canvas PNG 렌더 함수 + navigator.canShare({files}) → share, 미지원 시 <a download> 폴백",
      "function buildStampCardCanvas()" in html and "canvas.getContext('2d')" in html and "STAMP_CARD_W = 1080, STAMP_CARD_H = 1350" in html
      and "navigator.canShare({ files: [file] })" in html and "navigator.share({ files: [file], title: title, text: text })" in html
      and "a.href = url; a.download = STAMP_CARD_FILE;" in html and "yongun24.github.io/events-now" in html)
check("sponsored: 화면 배지·정렬 스위치 코드 — isSponsoredActive · AD 배지 · compare 상단 고정",
      "function isSponsoredActive(ev, today)" in html and 'class="badge ad" aria-label="광고">AD</span>' in html
      and "const spa = isSponsoredActive(a, TODAY) ? 0 : 1, spb = isSponsoredActive(b, TODAY) ? 0 : 1;" in html)

# ---- 동작: 다녀온 스탬프 토글 ----
st = new_ctx()
st.eval(APP + ".boot();")
flush(st)
sid = park_ev["id"]
check("stamp: 처음엔 스탬프 없음(카운트 0, 배지 숨김)", st.eval(APP + ".stampCount()") == 0 and st.eval("document.getElementById('stampEntryCount').hidden") is True
      and st.eval("document.getElementById('openStamps').getAttribute('aria-label')") == "다녀온 기록 (0)")
st.eval(APP + ".openDetail(" + json.dumps(sid) + ");")
check("stamp: 상세 열면 토글 꺼진 상태(다녀왔어요)", st.eval("document.getElementById('dStamp').getAttribute('aria-pressed')") == "false"
      and st.eval("document.getElementById('dStampTxt').textContent") == "다녀왔어요")
_st_on = st.eval(APP + ".toggleStamp(__DATA.events.find(function(e){return e.id===" + json.dumps(sid) + "}))")
st.eval(APP + ".updateDetailStamp();")
check("stamp: 누르면 다녀옴 ✓ 로 토글 + aria-pressed true", _st_on is True
      and st.eval("document.getElementById('dStamp').getAttribute('aria-pressed')") == "true"
      and st.eval("document.getElementById('dStampTxt').textContent") == "다녀옴 ✓")
_st_snap = json.loads(st.eval("localStorage.getItem('stamp.' + " + json.dumps(sid) + ")"))
check("stamp: 스냅샷 JSON 8필드(id·title·category·venue·region·startDate·endDate·stampedAt)",
      set(_st_snap.keys()) == {"id", "title", "category", "venue", "region", "startDate", "endDate", "stampedAt"}
      and _st_snap["id"] == sid and _st_snap["title"] == park_ev["title"] and _st_snap["category"] == park_ev["category"]
      and _st_snap["venue"] == park_ev.get("venue", "") and _st_snap["region"] == park_ev.get("region", "")
      and _st_snap["startDate"] == park_ev["startDate"] and _st_snap["endDate"] == park_ev["endDate"]
      and re.match(r"^\d{4}-\d{2}-\d{2}T", _st_snap["stampedAt"]) is not None, _st_snap)
check("stamp: stamp.list 에 id 저장 + isStamped · 카운트 배지 1",
      json.loads(st.eval("localStorage.getItem('stamp.list')")) == [sid] and st.eval(APP + ".isStamped(" + json.dumps(sid) + ")") is True
      and st.eval(APP + ".stampCount()") == 1 and st.eval("document.getElementById('stampEntryCount').textContent") == "1"
      and st.eval("document.getElementById('stampEntryCount').hidden") is False)
_st_off = st.eval(APP + ".toggleStamp(__DATA.events.find(function(e){return e.id===" + json.dumps(sid) + "}))")
st.eval(APP + ".updateDetailStamp();")
check("stamp: 다시 누르면 해제 — stamp.<id>·stamp.list 삭제 + 다녀왔어요 복귀", _st_off is False
      and st.eval("localStorage.getItem('stamp.' + " + json.dumps(sid) + ")") is None
      and st.eval("localStorage.getItem('stamp.list')") is None
      and st.eval(APP + ".isStamped(" + json.dumps(sid) + ")") is False
      and st.eval("document.getElementById('dStamp').getAttribute('aria-pressed')") == "false"
      and st.eval("document.getElementById('dStampTxt').textContent") == "다녀왔어요")

# ---- 종료 행사(events.json 에 없음) 스냅샷 유지 · 목록 표시 · 삭제 ----
st.eval(APP + ".stampEvent(__DATA.events.find(function(e){return e.id===" + json.dumps(sid) + "}), '2027-01-01T01:00:00.000Z');")
st.eval(APP + ".stampEvent({id:'ghost-event-1', title:'끝난 겨울 축제', category:'축제', venue:'광화문광장', region:'서울', startDate:'2026-11-01', endDate:'2026-12-20'}, '2027-01-01T02:00:00.000Z');")
st.eval(APP + ".stampEvent({id:'ghost-event-2', title:'끝난 가을 전시', category:'전시', venue:'예술의전당', region:'서울', startDate:'2026-10-01', endDate:'2026-12-15'}, '2027-01-01T03:00:00.000Z');")
check("stamp: events.json 에 없는 종료 행사 2건도 스냅샷으로 저장(총 3곳)",
      st.eval(APP + ".stampCount()") == 3 and st.eval(APP + ".isStamped('ghost-event-1')") is True
      and st.eval("__DATA.events.some(function(e){return e.id==='ghost-event-1';})") is False)
check("stamp: 종료 스냅샷은 stampLiveEvent=null, 살아있는 행사는 이벤트로 연결",
      st.eval(APP + ".stampLiveEvent(" + APP + ".loadStamp('ghost-event-1')) === null") is True
      and st.eval(APP + ".stampLiveEvent(" + APP + ".loadStamp(" + json.dumps(sid) + ")) !== null") is True)
_ord = json.loads(st.eval("JSON.stringify(" + APP + ".stampSnapshots().map(function(s){return s.id;}))"))
check("stamp: 다녀온 목록은 최신순(찍은 시각 내림차순)", _ord == ["ghost-event-2", "ghost-event-1", sid], _ord)
st.eval(APP + ".openStampSheet();")
check("stamp: 다녀온 기록 시트 열림 — 총 3곳 다녀옴 + 카테고리별 개수 요약",
      st.eval("document.getElementById('stampOverlay').classList.contains('open')") is True
      and st.eval("document.body.classList.contains('sheet-lock')") is True
      and "총 3곳 다녀옴" in st.eval("document.getElementById('stampSummary').innerHTML")
      and st.eval("document.getElementById('stampSummary').innerHTML").count('class="stamp-cat"') >= 2
      and "축제 <b>1</b>" in st.eval("document.getElementById('stampSummary').innerHTML"))
_st_cats = json.loads(st.eval("JSON.stringify(" + APP + ".stampByCategory(" + APP + ".stampSnapshots()))"))
_cat_sum = sum(c["count"] for c in _st_cats)
check("stamp: 카테고리 요약 합계 = 총 개수(3)", _cat_sum == 3 and any(c["category"] == "축제" and c["count"] == 1 for c in _st_cats), _st_cats)
_st_list = st.eval("document.getElementById('stampList').innerHTML")
check("stamp: 종료 행사는 종료 스냅샷 카드 + 삭제 버튼, 살아있는 행사는 탭→상세(data-stamp-open)",
      _st_list.count('stamp-item ended') == 2 and 'data-unstamp="ghost-event-1"' in _st_list and 'data-unstamp="ghost-event-2"' in _st_list
      and 'data-stamp-open="' + sid + '"' in _st_list and "끝난 겨울 축제" in _st_list and "종료" in _st_list
      and 'data-stamp-open="ghost-event-1"' not in _st_list)
check("stamp: 목록 순서 — 최신(ghost-event-2) → ghost-event-1 → 살아있는 행사",
      _st_list.index("끝난 가을 전시") < _st_list.index("끝난 겨울 축제") < _st_list.index(park_ev["title"]))
st.eval(APP + ".unstampEvent('ghost-event-1'); " + APP + ".renderStampSheet();")
_st_list2 = st.eval("document.getElementById('stampList').innerHTML")
check("stamp: 종료 스냅샷 삭제 → stamp.<id>·stamp.list 에서 빠지고 목록·요약 갱신(총 2곳)",
      st.eval(APP + ".isStamped('ghost-event-1')") is False and st.eval("localStorage.getItem('stamp.ghost-event-1')") is None
      and json.loads(st.eval("localStorage.getItem('stamp.list')")) == [sid, "ghost-event-2"]
      and "끝난 겨울 축제" not in _st_list2 and "총 2곳 다녀옴" in st.eval("document.getElementById('stampSummary').innerHTML"))
st.eval(APP + ".openDetail(" + json.dumps(sid) + ");")
check("stamp: 목록에서 살아있는 행사를 열면 상세가 열리고 스탬프 시트는 닫힘",
      st.eval("document.getElementById('detailOverlay').classList.contains('open')") is True
      and st.eval("document.getElementById('stampOverlay').classList.contains('open')") is False
      and st.eval("document.getElementById('dStamp').getAttribute('aria-pressed')") == "true")
st.eval(APP + ".closeOverlays();")
check("stamp: 시트를 닫으면 body.sheet-lock 해제", st.eval("document.body.classList.contains('sheet-lock')") is False)

# ---- 새로 열어도(재시작) 종료 스냅샷이 남는다 ----
_ls_now = json.loads(st.eval("JSON.stringify(__ls)"))
st2 = new_ctx()
st2.eval("__ls = " + json.dumps(_ls_now, ensure_ascii=False) + ";")
st2.eval(APP + ".boot();")
flush(st2)
st2.eval(APP + ".openStampSheet();")
_st2_list = st2.eval("document.getElementById('stampList').innerHTML")
check("stamp: 앱을 다시 열어도 events.json 에 없는 종료 스냅샷이 기록으로 남는다",
      st2.eval(APP + ".stampCount()") == 2 and st2.eval(APP + ".isStamped('ghost-event-2')") is True
      and "끝난 가을 전시" in _st2_list and "stamp-item ended" in _st2_list
      and "총 2곳 다녀옴" in st2.eval("document.getElementById('stampSummary').innerHTML"))
st2.eval(APP + ".closeOverlays();")

# ---- 스탬프 카드 Canvas 렌더링 (1080×1350, 외부 CDN 0건) ----
st.eval(r"""
(function(){
  var __c = { fillStyle: '', strokeStyle: '', lineWidth: 0, font: '', textAlign: '', textBaseline: '', lineCap: '', lineJoin: '' };
  globalThis.__cTexts = []; globalThis.__cOps = []; globalThis.__downloads = [];
  __c.fillRect = function(){ __cOps.push('fillRect'); };
  __c.beginPath = function(){}; __c.closePath = function(){};
  __c.moveTo = function(){}; __c.lineTo = function(){}; __c.arc = function(){}; __c.arcTo = function(){};
  __c.fill = function(){ __cOps.push('fill'); }; __c.stroke = function(){ __cOps.push('stroke'); };
  __c.fillText = function(t){ __cTexts.push(String(t)); };
  __c.measureText = function(t){ return { width: String(t).length * 24 }; };
  var __cv = { width: 0, height: 0, getContext: function(k){ return k === '2d' ? __c : null; }, toDataURL: function(){ return 'data:image/png;base64,AAAA'; } };
  document.createElement = function(tag){
    tag = String(tag).toLowerCase();
    if (tag === 'canvas') return __cv;
    if (tag === 'a') return { href: '', download: '', click: function(){ __downloads.push({ href: this.href, download: this.download }); } };
    return { style: {}, setAttribute: function(){}, click: function(){} };
  };
  document.body.appendChild = function(){}; document.body.removeChild = function(){};
})();
""")
_cv = st.eval("(function(){ var c = " + APP + ".buildStampCardCanvas(); return c ? JSON.stringify({ w: c.width, h: c.height, texts: __cTexts, ops: __cOps }) : ''; })()")
_cvj = json.loads(_cv) if _cv else None
check("stamp card: buildStampCardCanvas() 가 1080×1350 캔버스에 에러 없이 그린다",
      _cvj is not None and _cvj["w"] == 1080 and _cvj["h"] == 1350 and "fillRect" in _cvj["ops"] and len(_cvj["texts"]) > 5, _cvj and _cvj["ops"])
check("stamp card: 카드 문구 — 지금 행사 · 총 2곳 다녀옴 · 카테고리 도장(전시/공연) · 최근 행사 최대 5개 · 하단 주소",
      _cvj is not None and "지금 행사" in _cvj["texts"] and "총 2곳 다녀옴" in _cvj["texts"]
      and "최근 다녀온 행사" in _cvj["texts"] and "yongun24.github.io/events-now" in _cvj["texts"]
      and "끝난 가을 전시" in _cvj["texts"] and "전시" in _cvj["texts"] and "공연" in _cvj["texts"], _cvj and _cvj["texts"])
st.eval(APP + ".stampEvent({id:'ghost-event-3', title:'끝난 봄 축제', category:'축제', venue:'여의도', region:'서울', startDate:'2026-04-01', endDate:'2026-04-10'}, '2027-01-01T04:00:00.000Z');")
st.eval(APP + ".stampEvent({id:'ghost-event-4', title:'끝난 여름 공연', category:'공연', venue:'세종문화회관', region:'서울', startDate:'2026-07-01', endDate:'2026-07-10'}, '2027-01-01T05:00:00.000Z');")
st.eval(APP + ".stampEvent({id:'ghost-event-5', title:'끝난 겨울 박람회', category:'박람회', venue:'코엑스', region:'서울', startDate:'2026-12-01', endDate:'2026-12-28'}, '2027-01-01T06:00:00.000Z');")
st.eval(APP + ".stampEvent({id:'ghost-event-6', title:'끝난 가을 팝업', category:'팝업', venue:'성수', region:'서울', startDate:'2026-10-01', endDate:'2026-10-20'}, '2027-01-01T07:00:00.000Z');")
st.eval(APP + ".stampEvent({id:'ghost-event-7', title:'끝난 초여름 문화행사', category:'문화행사', venue:'서울광장', region:'서울', startDate:'2026-06-01', endDate:'2026-06-20'}, '2027-01-01T08:00:00.000Z');")
_cv2 = st.eval("(function(){ globalThis.__cTexts = []; var c = " + APP + ".buildStampCardCanvas(); return c ? JSON.stringify({ texts: __cTexts }) : ''; })()")
_cv2j = json.loads(_cv2) if _cv2 else {}
_titles_in = [x for x in _cv2j.get("texts", []) if x.startswith("끝난 ") and x != "끝난 "]
check("stamp card: 스탬프가 7건이어도 최근 5개만 그리고 제목·총 개수·'외 2곳' 표기는 그대로",
      bool(_cv2j) and "총 7곳 다녀옴" in _cv2j["texts"] and len(_titles_in) == 5
      and "끝난 초여름 문화행사" in _titles_in and "끝난 겨울 축제" not in _titles_in
      and "외 2곳" in _cv2j["texts"], (_titles_in, [x for x in _cv2j.get("texts", []) if x.startswith("외 ")]))
check("stamp card: 하단 파스텔 핑크 브랜드 바(풍선 점 3개 · 지금 행사 · 주소) + BRAND #FFD6DC",
      "const BRAND = '#FFD6DC'" in html and "c.fillStyle = BRAND; stampRoundRect(c, bx, by, bw, bh, bh / 2); c.fill();" in html
      and "c.fillText('지금 행사', bx + 126, dotY + 1);" in html and "['#F3C24F', '#F27C78', '#9FDCD3']" in html
      and "c.fillStyle = BRAND_DEEP; c.font = '800 50px ' + SANS; c.fillText('지금 행사', 104, 152);" in html)

# ---- 공유: 미지원 → <a download> PNG 폴백 + 안내 토스트 ----
_r = st.eval(APP + ".shareStampCard()")
_dls = json.loads(st.eval("JSON.stringify(__downloads)"))
check("stamp card: navigator.canShare 없으면 <a download> PNG 다운로드 폴백 + 안내 토스트",
      _r is True and len(_dls) == 1 and _dls[0]["download"] == "jimgeum-haengsa-stamp.png"
      and _dls[0]["href"].startswith("data:image/png") and "저장" in st.eval("document.getElementById('toast').textContent")
      and st.eval("document.getElementById('toast').classList.contains('show')") is True, _dls[:1])
st0 = new_ctx()
st0.eval(APP + ".boot();")
flush(st0)
st0.eval(APP + ".renderStampSheet();")
check("stamp: 기록이 없으면 빈 안내 + 공유는 안내 토스트만(다운로드 없음)",
      "아직 다녀온 기록이 없어요" in st0.eval("document.getElementById('stampSummary').innerHTML")
      and st0.eval(APP + ".shareStampCard()") is False
      and "아직 다녀온 기록이 없어요" in st0.eval("document.getElementById('toast').textContent"))

# ---- 시작일 전 스탬프 잠금(오늘 2027-01-01 기준) ----
def _lk_ev(**kw):
    e = {"region": "서울", "venue": "테스트홀", "isFree": True, "source": "TourAPI", "category": "축제", "lat": 37.5, "lng": 127.0}
    e.update(kw)
    return e

D_LOCK = {"updatedAt": d["updatedAt"], "totalCount": 3, "sources": {"TourAPI": 3}, "events": [
    _lk_ev(id="lk-future", title="아직 안 온 겨울 축제", startDate="2027-01-30", endDate="2027-02-10"),
    _lk_ev(id="lk-today", title="오늘 시작하는 전시", category="전시", startDate="2027-01-01", endDate="2027-01-10"),
    _lk_ev(id="lk-stamped", title="이미 찍어 둔 예정 공연", category="공연", startDate="2027-02-14", endDate="2027-02-20"),
]}
check("stamp lock: 정적 — 비활성 스타일 + 시작일 전 판정/라벨/가드/토스트 코드",
      '.stamp-btn[disabled], .stamp-btn[aria-disabled="true"]' in html and "function stampUpcoming(ev)" in html
      and "function stampLockLabel(startDate)" in html and "부터 찍기" in html
      and "if (stampUpcoming(ev)) return false;" in html
      and "행사 시작일(' + stampStartMD(sheetEvent.startDate) + ')부터 찍을 수 있어요." in html)
lk = new_ctx(data=D_LOCK)
lk.eval(APP + ".boot();")
flush(lk)
check("stamp lock: 라벨 형식 M/D — 2027-01-30 → 1/30부터 찍기, 2027-01-03 → 1/3부터 찍기(0 패딩 없음)",
      lk.eval(APP + ".stampLockLabel('2027-01-30')") == "1/30부터 찍기" and lk.eval(APP + ".stampLockLabel('2027-01-03')") == "1/3부터 찍기")
lk.eval(APP + ".openDetail('lk-future');")
_lf = json.loads(lk.eval("JSON.stringify({dis: document.getElementById('dStamp').disabled, aria: document.getElementById('dStamp').getAttribute('aria-disabled'), pressed: document.getElementById('dStamp').getAttribute('aria-pressed'), label: document.getElementById('dStampTxt').textContent})"))
check("stamp lock: 시작일 전 행사는 버튼 disabled + aria-disabled=true + 라벨 '1/30부터 찍기'",
      _lf == {"dis": True, "aria": "true", "pressed": "false", "label": "1/30부터 찍기"}, _lf)
_lp = lk.eval(APP + ".pressDetailStamp()")
check("stamp lock: 시작일 전 버튼을 눌러도 저장되지 않고 토스트 안내(행사 시작일(1/30)부터 찍을 수 있어요.)",
      _lp is False and lk.eval(APP + ".isStamped('lk-future')") is False and lk.eval("!__ls['stamp.lk-future']") is True
      and lk.eval("!__ls['stamp.list']") is True and lk.eval(APP + ".stampCount()") == 0
      and lk.eval("document.getElementById('toast').textContent") == "행사 시작일(1/30)부터 찍을 수 있어요."
      and lk.eval("document.getElementById('toast').classList.contains('show')") is True, _lp)
_lg = lk.eval(APP + ".toggleStamp(__DATA.events.find(function(e){return e.id==='lk-future';}))")
check("stamp lock: toggleStamp 도 시작일 전 신규 스탬프를 거부(false)하고 저장하지 않는다",
      _lg is False and lk.eval(APP + ".isStamped('lk-future')") is False and lk.eval(APP + ".stampCount()") == 0)
lk.eval(APP + ".openDetail('lk-today');")
_lt = json.loads(lk.eval("JSON.stringify({dis: document.getElementById('dStamp').disabled, aria: document.getElementById('dStamp').getAttribute('aria-disabled'), label: document.getElementById('dStampTxt').textContent})"))
check("stamp lock: 시작일 당일(2027-01-01) 행사는 잠기지 않는다 — 활성 + '다녀왔어요'",
      _lt == {"dis": False, "aria": None, "label": "다녀왔어요"}, _lt)
_ltp = lk.eval(APP + ".pressDetailStamp()")
check("stamp lock: 시작일 당일 행사는 정상적으로 찍힌다 — 다녀옴 ✓ + 저장",
      _ltp is True and lk.eval(APP + ".isStamped('lk-today')") is True and lk.eval(APP + ".stampCount()") == 1
      and lk.eval("document.getElementById('dStampTxt').textContent") == "다녀옴 ✓"
      and lk.eval("document.getElementById('dStamp').disabled") is False
      and lk.eval("document.getElementById('toast').textContent") == "다녀옴 스탬프를 찍었어요. 다녀온 기록(1)에 남아요.", _ltp)
lk.eval(APP + ".stampEvent(__DATA.events.find(function(e){return e.id==='lk-stamped';}));")
lk.eval(APP + ".openDetail('lk-stamped');")
_ls1 = json.loads(lk.eval("JSON.stringify({dis: document.getElementById('dStamp').disabled, aria: document.getElementById('dStamp').getAttribute('aria-disabled'), pressed: document.getElementById('dStamp').getAttribute('aria-pressed'), label: document.getElementById('dStampTxt').textContent})"))
check("stamp lock: 시작일 전이라도 이미 찍어 둔 스탬프는 '다녀옴 ✓' 활성(해제 가능)",
      _ls1 == {"dis": False, "aria": None, "pressed": "true", "label": "다녀옴 ✓"}, _ls1)
_lsoff = lk.eval(APP + ".pressDetailStamp()")
check("stamp lock: 이미 찍은 스탬프를 해제하면 다시 '2/14부터 찍기' 잠금으로 돌아간다",
      _lsoff is False and lk.eval(APP + ".isStamped('lk-stamped')") is False
      and lk.eval("document.getElementById('dStampTxt').textContent") == "2/14부터 찍기"
      and lk.eval("document.getElementById('dStamp').disabled") is True
      and lk.eval("document.getElementById('dStamp').getAttribute('aria-disabled')") == "true")
_ns = lk.eval(APP + ".toggleStamp({id:'lk-nostart', title:'날짜 없는 행사', category:'기타', startDate:'', endDate:'2027-01-05'})")
check("stamp lock: startDate 가 없는 행사는 기존대로 스탬프를 찍을 수 있다",
      _ns is True and lk.eval(APP + ".isStamped('lk-nostart')") is True)

# ================================================================== 4-c) 상세 하단 3버튼 — 다녀왔어요 · 공유 · 닫기
_bar_start = html.index('<div class="d-stamp">')
_bar_html = html[_bar_start:html.index('<!-- poster lightbox -->', _bar_start)]
check("상세 하단 3버튼: .d-stamp 안에 #dStamp · #dShareBottom · #dCloseBottom 한 줄 3버튼(공유·닫기 보조)",
      _bar_html.count('class="stamp-btn"') == 1 and _bar_html.count('class="d-stamp-side"') == 2
      and _bar_html.index('id="dStamp"') < _bar_html.index('id="dShareBottom"') < _bar_html.index('id="dCloseBottom"')
      and 'id="dShareBottom" aria-label="행사 정보 공유하기"><span id="dShareBottomTxt">공유</span>' in _bar_html
      and 'id="dCloseBottom" aria-label="행사 상세 닫기">닫기</button>' in _bar_html)
check("상세 하단 3버튼: CSS — flex 한 줄(nowrap) · min-width:0 · 50px 터치(≥44px) · 350px 이하 컴팩트 · 다크 대비 CSS 변수",
      ".d-stamp { margin-top: 8px; display: flex; gap: 8px; align-items: stretch; flex-wrap: nowrap; }" in html
      and ".d-stamp .stamp-btn { flex: 1 1 auto; width: auto; min-width: 0;" in html
      and ".d-stamp-side {" in html and "flex: 0 0 auto; min-width: 62px; height: 50px;" in html
      and "background: var(--fill); color: var(--text);" in html and "white-space: nowrap;" in html
      and "@media (max-width: 350px)" in html and ".d-stamp-side { min-width: 52px;" in html
      and ".d-stamp-side.done { color: var(--green); }" in html)
check("상세 하단 3버튼: 클릭 배선 — #dShareBottom 은 기존 공유 로직, #dCloseBottom 은 closeOverlays(), 상단 #dShare·#detailClose 유지",
      "e.target.closest('#dShare') || e.target.closest('#dShareBottom')" in html
      and "e.target.closest('#detailClose') || e.target.closest('#dCloseBottom')" in html
      and "document.addEventListener('click', onDocClick);" in html
      and 'class="share-btn" id="dShare" aria-label="행사 정보 공유하기"' in html and 'id="detailClose"' in html)
_db = new_ctx()
_db.eval(APP + ".boot();")
flush(_db)
_db.eval("window.scrollY = 120;")
_db.eval("globalThis.__shareCalls = []; globalThis.navigator = { share: function(p){ __shareCalls.push(p); return { then: function(ok){ ok(); } }; }, clipboard: null };")
_db.eval(APP + ".openDetail(" + json.dumps(park_ev["id"]) + ");")
check("상세 하단 3버튼: 상세를 열면 #dStamp 는 '다녀왔어요' 활성, 하단 버튼이 함께 있는 시트가 열린다",
      _db.eval("document.getElementById('detailOverlay').classList.contains('open')") is True
      and _db.eval("document.getElementById('dStamp').getAttribute('aria-pressed')") == "false"
      and _db.eval("document.getElementById('dStampTxt').textContent") == "다녀왔어요"
      and _db.eval("document.getElementById('dStamp').disabled") is False)
_db_share = json.loads(_db.eval(r"""(function(){
  var A = window.__eventsApp;
  var ev = A.data().events.find(function(e){ return e.id === __EV_ID__; });
  A.onDocClick({ target: { closest: function(sel){ return sel === '#dShareBottom' ? {} : null; } } });
  var out = { n: __shareCalls.length, call: __shareCalls[0], expect: A.sharePayload(ev),
    top: document.getElementById('dShareTxt').textContent, topDone: document.getElementById('dShare').classList.contains('done'),
    botDone: document.getElementById('dShareBottom').classList.contains('done') };
  __timers[__timers.length - 1]();
  out.topAfter = document.getElementById('dShareTxt').textContent;
  out.botAfter = document.getElementById('dShareBottom').classList.contains('done');
  return JSON.stringify(out);
})()""".replace("__EV_ID__", json.dumps(park_ev["id"]))))
check("상세 하단 공유: #dShareBottom 클릭 → 상단 #dShare 와 같은 공유 호출(navigator.share payload 동일) + done 피드백 + 1.8초 뒤 복귀",
      _db_share["n"] == 1 and _db_share["call"] == _db_share["expect"]
      and _db_share["top"] == "공유됨 ✓" and _db_share["topDone"] is True and _db_share["botDone"] is True
      and _db_share["topAfter"] == "공유" and _db_share["botAfter"] is False, _db_share)
_db_close = json.loads(_db.eval(r"""(function(){
  var A = window.__eventsApp;
  A.openDetail(__EV_ID__);
  var before = { open: document.getElementById('detailOverlay').classList.contains('open'), locked: A.scrollLockState().locked };
  A.onDocClick({ target: { closest: function(sel){ return sel === '#dCloseBottom' ? {} : null; } } });
  return JSON.stringify({ before: before, open: document.getElementById('detailOverlay').classList.contains('open'),
    aria: document.getElementById('detailOverlay').getAttribute('aria-hidden'),
    lock: document.body.classList.contains('sheet-lock'), locked: A.scrollLockState().locked });
})()""".replace("__EV_ID__", json.dumps(park_ev["id"]))))
check("상세 하단 닫기: #dCloseBottom 클릭 → 상세 시트 닫힘(open 해제 · aria-hidden=true · 스크롤 잠금 해제)",
      _db_close["before"] == {"open": True, "locked": True} and _db_close["open"] is False
      and _db_close["aria"] == "true" and _db_close["lock"] is False and _db_close["locked"] is False, _db_close)
_bl = new_ctx(data=D_LOCK)
_bl.eval(APP + ".boot();")
flush(_bl)
_bl.eval(APP + ".openDetail('lk-future');")
_bl_lock = json.loads(_bl.eval("JSON.stringify({ dis: document.getElementById('dStamp').disabled, aria: document.getElementById('dStamp').getAttribute('aria-disabled'), pressed: document.getElementById('dStamp').getAttribute('aria-pressed'), label: document.getElementById('dStampTxt').textContent })"))
_bl.eval("window.__eventsApp.onDocClick({ target: { closest: function(sel){ return sel === '#dStamp' ? {} : null; } } });")
_bl_after = json.loads(_bl.eval("JSON.stringify({ dis: document.getElementById('dStamp').disabled, aria: document.getElementById('dStamp').getAttribute('aria-disabled'), label: document.getElementById('dStampTxt').textContent, count: window.__eventsApp.stampCount(), toast: document.getElementById('toast').textContent })"))
check("상세 하단 3버튼 + M/D 잠금: 시작일 전 행사에서도 #dStamp 는 '1/30부터 찍기' disabled 유지(클릭해도 저장·토스트만) — 3버튼 행 그대로",
      _bl_lock == {"dis": True, "aria": "true", "pressed": "false", "label": "1/30부터 찍기"}
      and _bl_after["dis"] is True and _bl_after["aria"] == "true" and _bl_after["label"] == "1/30부터 찍기"
      and _bl_after["count"] == 0 and _bl_after["toast"] == "행사 시작일(1/30)부터 찍을 수 있어요.", (_bl_lock, _bl_after))

# ---- sponsored 상단 고정 스위치 ----
check("sponsored: 현재 라이브 events.json 에 sponsored 항목 0건(지금 화면 변화 없음)", sum(1 for e in events if "sponsored" in e or "sponsoredUntil" in e) == 0)

def _spa(ev, today="2027-01-01"):
    return sp_ctx_ref[0].eval(APP + ".isSponsoredActive(" + json.dumps(ev) + ", " + json.dumps(today) + ")")

def _sp_ev(**kw):
    e = {"region": "서울", "venue": "테스트홀", "isFree": True, "source": "TourAPI", "category": "전시", "lat": 37.5, "lng": 127.0}
    e.update(kw)
    return e

D_SP = {"updatedAt": d["updatedAt"], "totalCount": 6, "sources": {"TourAPI": 6}, "events": [
    _sp_ev(id="sp-s1", title="스폰서 진행중", category="팝업", startDate="2026-12-20", endDate="2027-03-30", sponsored=True, sponsoredUntil="2027-06-30"),
    _sp_ev(id="sp-s2", title="스폰서 예정", category="박람회", startDate="2027-02-01", endDate="2027-02-05", sponsored=True),
    _sp_ev(id="sp-s3", title="스폰서 만료", category="박람회", startDate="2026-12-20", endDate="2027-01-02", sponsored=True, sponsoredUntil="2026-12-31"),
    _sp_ev(id="sp-a1", title="일반 마감", category="공연", startDate="2026-12-20", endDate="2027-01-03"),
    _sp_ev(id="sp-c1", title="일반 진행 축제", category="축제", startDate="2026-12-20", endDate="2027-01-20"),
    _sp_ev(id="sp-b1", title="일반 진행 전시", category="전시", startDate="2026-12-20", endDate="2027-02-10"),
]}
sp_ctx = new_ctx(data=D_SP)
sp_ctx_ref = [sp_ctx]
sp_ctx.eval(APP + ".boot();")
flush(sp_ctx)
check("isSponsoredActive: true+미래 만료일=활성", _spa({"sponsored": True, "sponsoredUntil": "2027-01-02"}) is True)
check("isSponsoredActive: true+과거 만료일=비활성", _spa({"sponsored": True, "sponsoredUntil": "2026-12-31"}) is False)
check("isSponsoredActive: true+만료일 없음=활성", _spa({"sponsored": True}) is True)
check("isSponsoredActive: 미지정(sponsored 없음/ false)=비활성", _spa({}) is False and _spa({"sponsored": False}) is False and _spa(None) is False)
check("isSponsoredActive: 만료일 당일은 아직 활성(오늘 <= sponsoredUntil)", _spa({"sponsored": True, "sponsoredUntil": "2027-01-01"}) is True and _spa({"sponsored": True, "sponsoredUntil": "2027-01-01"}, "2027-01-02") is False)
_sp_order = json.loads(sp_ctx.eval("JSON.stringify(" + APP + ".visibleEvents().map(function(e){return e.id;}))"))
check("sponsored: 활성 sponsored 2건(진행중→곧 시작 순)이 항상 맨 위, 만료 sponsored 는 일반 정렬(곧 마감 맨 앞)",
      _sp_order == ["sp-s1", "sp-s2", "sp-s3", "sp-a1", "sp-c1", "sp-b1"], _sp_order)
sp_ctx.eval(APP + ".state.cat = '박람회'; " + APP + ".renderList();")
_sp_park = json.loads(sp_ctx.eval("JSON.stringify(" + APP + ".visibleEvents().map(function(e){return e.id;}))"))
check("sponsored: 카테고리 필터는 그대로 — 필터를 통과한 항목 중 활성 스폰서만 앞에(박람회: sp-s2 → sp-s3)",
      _sp_park == ["sp-s2", "sp-s3"], _sp_park)
sp_ctx.eval(APP + ".state.cat = '전체'; " + APP + ".state.q = '일반'; " + APP + ".renderList();")
_sp_search = json.loads(sp_ctx.eval("JSON.stringify(" + APP + ".visibleEvents().map(function(e){return e.id;}))"))
check("sponsored: 검색 필터도 그대로 — 검색에 안 걸리는 스폰서는 뜨지 않는다", _sp_search == ["sp-a1", "sp-c1", "sp-b1"], _sp_search)
sp_ctx.eval(APP + ".state.q = ''; " + APP + ".renderList();")
_sp_html = sp_ctx.eval("document.getElementById('list').innerHTML")
_sp_card = sp_ctx.eval(APP + ".cardHTML(__DATA.events.find(function(e){return e.id==='sp-s1';}), " + APP + ".statusOf(__DATA.events.find(function(e){return e.id==='sp-s1';}), " + APP + ".TODAY))")
_sp_card_exp = sp_ctx.eval(APP + ".cardHTML(__DATA.events.find(function(e){return e.id==='sp-s3';}), " + APP + ".statusOf(__DATA.events.find(function(e){return e.id==='sp-a1';}), " + APP + ".TODAY))")
_sp_card_norm = sp_ctx.eval(APP + ".cardHTML(__DATA.events.find(function(e){return e.id==='sp-a1';}), " + APP + ".statusOf(__DATA.events.find(function(e){return e.id==='sp-a1';}), " + APP + ".TODAY))")
check("sponsored: 활성 카드에 컴팩트 AD 배지(첫 배지로)", 'class="badge ad" aria-label="광고">AD</span>' in _sp_card and _sp_card.index("badge ad") < _sp_card.index("badge ongoing"))
check("sponsored: 일반·만료 sponsored 카드에는 AD 배지 없음", "badge ad" not in _sp_card_norm and "badge ad" not in _sp_card_exp)
check("sponsored: 목록 렌더에서도 첫 카드가 활성 스폰서 + AD 배지", _sp_html.index('data-id="sp-s1"') < _sp_html.index('data-id="sp-a1"') and _sp_html.count('class="badge ad"') == 2)
_sp_detail = sp_ctx.eval(APP + ".detailBadgesHTML(__DATA.events.find(function(e){return e.id==='sp-s1';}), " + APP + ".statusOf(__DATA.events.find(function(e){return e.id==='sp-s1';}), " + APP + ".TODAY))")
check("sponsored: 상세 시트 배지에도 AD(활성만)", 'class="badge ad" aria-label="광고">AD</span>' in _sp_detail and "badge ad" not in sp_ctx.eval(APP + ".detailBadgesHTML(__DATA.events.find(function(e){return e.id==='sp-a1';}), " + APP + ".statusOf(__DATA.events.find(function(e){return e.id==='sp-a1';}), " + APP + ".TODAY))"))

# ---- 광고 미리보기 (?previewAd=1, 웹 전용) ----
check("previewAd: 정적 — previewAdOn/applyPreviewAd + boot 가 applyPreviewAd(d || {}) 로 DATA 를 감싼다",
      "function previewAdOn()" in html and "function applyPreviewAd(d)" in html
      and "DATA = applyPreviewAd(d || {});" in html and "previewAdOn, applyPreviewAd" in html)
_pv_target = next(e for e in events if not e.get("sponsored") and e["endDate"] >= "2027-01-01")
pv0 = new_ctx()
pv0.eval(APP + ".boot();")
flush(pv0)
_pv0_html = pv0.eval("document.getElementById('list').innerHTML")
check("previewAd: 파라미터 없으면(일반 접속) 변화 0건 — previewAdOn false · AD 배지 0건 · sponsored 0건",
      pv0.eval(APP + ".previewAdOn()") is False
      and pv0.eval("__DATA.events.filter(function(e){return e.sponsored;}).length") == 0
      and pv0.eval(APP + ".visibleEvents().filter(function(e){return window.__eventsApp.isSponsoredActive(e, window.__eventsApp.TODAY);}).length") == 0
      and "badge ad" not in _pv0_html and _pv0_html.count('class="badge ad"') == 0)
pv = new_ctx(search="?previewAd=1")
pv.eval(APP + ".boot();")
flush(pv)
_pv_first = pv.eval(APP + ".visibleEvents()[0].id")
_pv_html = pv.eval("document.getElementById('list').innerHTML")
check("previewAd: ?previewAd=1 이면 첫 활성 행사 1건에만 sponsored 임시 부여 — 맨 위 고정 + AD 배지 1건",
      pv.eval(APP + ".previewAdOn()") is True and _pv_first == _pv_target["id"]
      and pv.eval("window.__eventsApp.visibleEvents().filter(function(e){return window.__eventsApp.isSponsoredActive(e, window.__eventsApp.TODAY);}).length") == 1
      and _pv_html.count('class="badge ad"') == 1
      and _pv_html.index('data-id="') == _pv_html.index('data-id="' + _pv_target["id"] + '"'), (_pv_first, _pv_target["id"], _pv_html.count('class="badge ad"')))
check("previewAd: 원본 데이터(__DATA)는 오염되지 않는다 — 복사본에서만 sponsored 부여",
      pv.eval("__DATA.events.some(function(e){return e.sponsored === true;})") is False
      and pv.eval(APP + ".data().events !== __DATA.events") is True
      and pv.eval(APP + ".data().events.filter(function(e){return e.sponsored === true;}).length") == 1)
_pv_detail = pv.eval(APP + ".detailBadgesHTML(" + APP + ".data().events.find(function(e){return e.id===" + json.dumps(_pv_target["id"]) + ";}), " + APP + ".statusOf(" + APP + ".data().events.find(function(e){return e.id===" + json.dumps(_pv_target["id"]) + ";}), " + APP + ".TODAY))")
pv.eval(APP + ".mapState.selectedId = " + json.dumps(_pv_target["id"]) + "; " + APP + ".renderMapPreview();")
_pv_map = pv.eval("document.getElementById('mapPreview').innerHTML")
check("previewAd: 상세 시트 배지·지도 미리보기 카드에도 AD 배지가 붙는다",
      'class="badge ad" aria-label="광고">AD</span>' in _pv_detail and 'class="badge ad" aria-label="광고">AD</span>' in _pv_map)
_pv_other = next(e for e in events if e["id"] != _pv_target["id"] and not e.get("sponsored") and e["endDate"] >= "2027-01-01")
check("previewAd: 다른 행사 카드에는 AD 배지가 없다(1건에만)",
      "badge ad" not in pv.eval(APP + ".detailBadgesHTML(" + APP + ".data().events.find(function(e){return e.id===" + json.dumps(_pv_other["id"]) + ";}), " + APP + ".statusOf(" + APP + ".data().events.find(function(e){return e.id===" + json.dumps(_pv_other["id"]) + ";}), " + APP + ".TODAY))"))
check("previewAd: previewAd=0·previewAd=10 같은 다른 값에는 켜지지 않는다",
      new_ctx(search="?previewAd=0").eval(APP + ".previewAdOn()") is False
      and new_ctx(search="?previewAd=10").eval(APP + ".previewAdOn()") is False
      and new_ctx(search="?event=x&previewAd=1").eval(APP + ".previewAdOn()") is True)

# ---- collect.py: sponsored · sponsoredUntil 보존 ----
_sp_rows = [{"id": "e1", "title": "A"}, {"id": "e2", "title": "B"}, {"id": "e3", "title": "C"}, {"id": "e4", "title": "D", "sponsored": True}]
_sp_prev = [{"id": "e1", "sponsored": True, "sponsoredUntil": "2027-03-31"}, {"id": "e2", "sponsored": True, "sponsoredUntil": "not-a-date"}, {"id": "e9", "sponsored": True}]
_sp_kept = _cmod.apply_sponsored(_sp_rows, _sp_prev)
check("collect.py: apply_sponsored — 기존 events.json 의 sponsored·sponsoredUntil 를 id 로 이어 받는다(형식 틀린 만료일·끊긴 id 는 제외)",
      _sp_kept == 3 and _sp_rows[0].get("sponsored") is True and _sp_rows[0].get("sponsoredUntil") == "2027-03-31"
      and _sp_rows[1].get("sponsored") is True and "sponsoredUntil" not in _sp_rows[1]
      and "sponsored" not in _sp_rows[2] and _sp_rows[3].get("sponsored") is True, (_sp_kept, _sp_rows))
check("collect.py: main 이 apply_sponsored(dedup, prev_events) 로 스위치를 보존한다",
      "def apply_sponsored(dedup, prev_events):" in c_src and "apply_sponsored(dedup, prev_events)" in c_src
      and 'SPONSORED_FIELDS = ("sponsored", "sponsoredUntil")' in c_src)
check("collect.py: enrich_rss_gemini 병합도 뉴스 검증(자동) 항목의 sponsored 를 잃지 않는다", "prev_sponsored" in _g_src and "ev.setdefault(k, v)" in _g_src)

# ================================================================== 1차 보완: 동적 날짜 창 · 종료 정리 · 상설 라벨 · norm_title · 오탐 · safeUrl
import os as _os
from datetime import datetime as _dtnow, timedelta as _td, timezone as _tz
_now_kst = _dtnow.now(_tz(_td(hours=9)))
_kst_today = _now_kst.strftime("%Y-%m-%d")
_kst_end = (_now_kst.date() + _td(days=90)).strftime("%Y-%m-%d")
check("collect.py: 수집 창은 실행일(KST) 오늘~+90일 슬라이딩 (하드코딩 날짜 제거)",
      _cmod.WINDOW_START == _kst_today and _cmod.WINDOW_END == _kst_end
      and _cmod.WINDOW_START_C == _kst_today.replace("-", "") and _cmod.WINDOW_END_C == _kst_end.replace("-", "")
      and all(x not in c_src for x in ("2027-01-01", "2027-03-31", "20270101", "20270331", '"202701"', '"202703"', "2027q1"))
      and '"eventStartDate": WINDOW_START_C' in c_src and '"stdate": WINDOW_START_C' in c_src
      and '"sdate": WINDOW_START, "edate": WINDOW_END' in c_src and '"searchStartMon": WINDOW_START_YM' in c_src
      and "for ym in window_months():" in c_src and "searchStartDt=%s&searchEndDt=%s" in c_src
      and "WINDOW_START_DOT" in c_src and "WINDOW_END_NEXT_DOT" in c_src and "kintex_list_cache_name(st)" in c_src
      and _cmod.window_months()[0] == _kst_today[:7].replace("-", "") and _cmod.window_months()[-1] == _kst_end[:7].replace("-", ""),
      (_cmod.WINDOW_START, _cmod.WINDOW_END))
_eg_src = open(_os.path.join(BASE, "enrich_images.py"), encoding="utf-8").read()
check("enrich_images.py: KINTEX 목록 요청도 같은 동적 창·캐시 이름 (하드코딩 날짜 제거)",
      "2027-01-01" not in _eg_src and "2027-03-31" not in _eg_src and "2027q1" not in _eg_src
      and '"searchStartDt": WINDOW_START, "searchEndDt": WINDOW_END' in _eg_src and "kintex_list_cache_name(st)" in _eg_src)
check("events.json: window 메타가 동적 계산값 · 종료 행사(endDate < 오늘 KST) 0건 · 날짜 이상 없음",
      d.get("window") == {"start": _kst_today, "end": _kst_end} and d["totalCount"] == len(events)
      and sum(1 for e in events if e["endDate"] < _kst_today) == 0
      and all(e["startDate"] <= e["endDate"] for e in events) and all(e["endDate"] <= "2100-12-31" for e in events)
      and sum(1 for e in events if e["endDate"] > (_now_kst.date() + _td(days=365)).strftime("%Y-%m-%d")) >= 1, d.get("window"))
check("events.json: 2626년 종료일 오타(seoul-158497) 없음 · 꽃본듯이([꽃본듯이])·소마미술관(군락) 중복 정리",
      not any(e["id"] == "seoul-158497" for e in events) and not any(e["id"] == "seoul-160619" for e in events)
      and not any(e["id"] == "seoul-160194" for e in events) and sum(1 for e in events if e["id"] == "kopis-PF307143") == 1
      and all(e.get("lat") is not None and e.get("lng") is not None for e in events)
      and all(e.get("lat") is not None for e in events if e["id"] in ("popup-bt21-love-house", "popup-luvfume-gift-hotel", "popup-nintendo-character", "rss-512f549f80", "rss-c4d3727135", "rss-050bc41812", "rss-86201c617a"))
      and all(e.get("address") and "초량3동 초량동" not in e.get("address", "") for e in events if e["id"] == "rss-86201c617a"))
check("collect.py: norm_title 은 괄호 안 작품명을 남긴다 (연극 [꽃본듯이] → 연극이 아니라 꽃본듯이 포함)",
      "꽃본듯이" in _cmod.norm_title("연극 [꽃본듯이]") and _cmod.norm_title("연극 [꽃본듯이]") != "연극"
      and _cmod.norm_title("연극 [A]") != _cmod.norm_title("연극 [B]"), _cmod.norm_title("연극 [꽃본듯이]"))
check("collect.py: fix_end_year_typo — 2626-08-08 → 2026-08-08 보정, 2099 상설은 그대로",
      _cmod.fix_end_year_typo("2026-07-18", "2626-08-08") == "2026-08-08"
      and _cmod.fix_end_year_typo("2023-10-06", "2099-12-31") == "2099-12-31")
_fx_rows = [
    {"id": "k1", "title": "꽃본듯이", "category": "공연", "region": "서울", "venue": "세종문화회관", "startDate": "2027-01-08", "endDate": "2027-02-07", "source": "KOPIS", "lat": 37.57, "lng": 126.97},
    {"id": "s1", "title": "연극 [꽃본듯이]", "category": "공연", "region": "서울", "venue": "세종문화회관 세종S씨어터", "startDate": "2027-01-08", "endDate": "2027-02-07", "source": "서울시", "contact": "02-000-0000", "lat": 37.57, "lng": 126.97},
    {"id": "s2", "title": "[소마미술관] 국립현대미술관미술은행 소장품기획전 《군락: 여섯 개의 뜰》", "category": "전시", "region": "서울", "venue": "소마미술관 2관 기획전시실", "startDate": "2026-10-09", "endDate": "2027-05-30", "source": "서울시"},
    {"id": "s3", "title": "군락: 여섯 개의 뜰 Cluster: Six Scenes", "category": "전시", "region": "서울", "venue": "소마미술관", "startDate": "2026-10-09", "endDate": "2027-05-30", "source": "서울시"},
    {"id": "bad", "title": "오타 행사", "category": "문화행사", "region": "서울", "venue": "어딘가", "startDate": "2026-07-18", "endDate": "2626-08-08", "source": "서울시"},
    {"id": "end", "title": "끝난 행사", "category": "축제", "region": "서울", "venue": "어딘가", "startDate": "2026-12-31", "endDate": "2027-01-01", "source": "서울시"},
    {"id": "live", "title": "살아있는 행사", "category": "전시", "region": "서울", "venue": "어딘가", "startDate": "2027-01-01", "endDate": "2027-01-31", "source": "서울시"},
    {"id": "other", "title": "코리아 스마트 그리드 엑스포 2027", "category": "박람회", "region": "서울", "venue": "코엑스 Hall A, B", "startDate": "2027-02-02", "endDate": "2027-02-04", "source": "COEX"},
    {"id": "other2", "title": "일렉스 코리아 2027", "category": "박람회", "region": "서울", "venue": "코엑스 Hall A", "startDate": "2027-02-02", "endDate": "2027-02-04", "source": "COEX"},
]
_fx_data, _fx_stats = _cmod.finalize_rows(_fx_rows, {}, [], today="2027-01-02")
_fx_ids = [e["id"] for e in _fx_data["events"]]
check("collect.py: finalize_rows — 종료(end<today)·연도 오타(2626) 행사는 저장 전 제외",
      "end" not in _fx_ids and "bad" not in _fx_ids and "live" in _fx_ids and _fx_stats["removed"]["ended"] == 2 and _fx_stats["removed"]["typo"] == 1, (_fx_stats, _fx_ids))
_fx_k1 = next((e for e in _fx_data["events"] if e["id"] == "k1"), {})
check("collect.py: finalize_rows — 꽃본듯이·소마미술관 중복은 병합(빈 필드 보강), 같은 기간 코엑스의 다른 두 박람회는 유지",
      "k1" in _fx_ids and "s1" not in _fx_ids and "s2" in _fx_ids and "s3" not in _fx_ids
      and "other" in _fx_ids and "other2" in _fx_ids and _fx_k1.get("contact") == "02-000-0000",
      (_fx_ids, _fx_k1.get("contact")))
check("collect.py: finalize_rows — window 메타는 동적 계산값", _fx_data.get("window") == {"start": _cmod.WINDOW_START, "end": _cmod.WINDOW_END}, _fx_data.get("window"))

# ---- collect.py: 소스별 격리 — 한 소스가 예외로 실패해도 나머지는 계속 수집하고, 실패 소스는 이전 활성 행을 보존 ----
import io as _io, contextlib as _ctxlib, tempfile as _tempfile
_iso_names = ["collect_tourapi", "collect_kopis", "collect_seoul", "collect_kintex", "collect_coex", "collect_popup_curated", "collect_auto_rss"]

def _iso_run(cmod, prev_rows, fakes):
    td = _tempfile.mkdtemp(prefix="events_iso_")
    outp = os.path.join(td, "events.json")
    with open(outp, "w", encoding="utf-8") as f:
        json.dump({"events": prev_rows}, f, ensure_ascii=False)
    saved = {n: getattr(cmod, n) for n in _iso_names}
    saved_out = cmod.OUT
    buf = _io.StringIO()
    rc = None
    try:
        cmod.OUT = outp
        for n, fake in zip(_iso_names, fakes):
            setattr(cmod, n, fake)
        with _ctxlib.redirect_stdout(buf):
            rc = cmod.main([])
    finally:
        for n, v in saved.items():
            setattr(cmod, n, v)
        cmod.OUT = saved_out
    raw = open(outp, encoding="utf-8").read()
    return rc, raw, buf.getvalue()

def _mkrow(id_, source, title, venue, end="2099-12-31"):
    return {"id": id_, "title": title, "category": "전시", "region": "서울", "venue": venue, "startDate": "2027-01-01", "endDate": end, "source": source}

_iso_prev = [_mkrow("old-tour", "TourAPI", "지난 투어행사", "테스트홀A"), _mkrow("kin-keep", "KINTEX", "킨텍스 보존 행사", "테스트홀B"), _mkrow("kin-ended", "KINTEX", "킨텍스 끝난 행사", "테스트홀C", end="2020-01-01")]
def _iso_timeout():
    raise TimeoutError("timed out")
_iso_rc, _iso_raw, _iso_log = _iso_run(_cmod, [dict(x) for x in _iso_prev], [
    lambda: [_mkrow("new-tour", "TourAPI", "새 투어행사", "테스트홀D")], lambda: [], lambda: [],
    _iso_timeout, lambda: [], lambda: [], lambda: []])
_iso = json.loads(_iso_raw) if _iso_raw else {}
_iso_ids = [e["id"] for e in _iso.get("events", [])]
check("collect.py 소스별 격리: KINTEX 예외 시 [WARN] 로그를 남기고 나머지 소스는 계속 수집한다(TourAPI 새 행 new-tour 저장·rc 0)",
      _iso_rc == 0 and "[WARN] KINTEX failed: timed out -> keeping previous rows" in _iso_log
      and "new-tour" in _iso_ids and _iso.get("sourceCollected", {}).get("TourAPI") == 1, (_iso_rc, _iso_log.splitlines()[-8:], _iso_ids))
check("collect.py 소스별 격리: 실패 소스(KINTEX)는 기존 events.json 의 활성 행(kin-keep)만 보존 — 끝난 행(kin-ended)·성공 소스의 옛 행(old-tour)은 남기지 않는다",
      "kin-keep" in _iso_ids and "kin-ended" not in _iso_ids and "old-tour" not in _iso_ids
      and _iso.get("sourceCollected", {}).get("KINTEX") == 1 and _iso["sources"].get("KINTEX") == 1,
      (_iso_ids, _iso.get("sourceCollected"), _iso.get("sources")))
_iso2_prev = [_mkrow("kin-ended", "KINTEX", "킨텍스 끝난 행사", "테스트홀C", end="2020-01-01")]
def _iso_boom():
    raise RuntimeError("boom")
_iso2_rc, _iso2_raw, _iso2_log = _iso_run(_cmod, [dict(x) for x in _iso2_prev], [_iso_boom] * 7)
check("collect.py 소스별 격리: 모든 소스가 실패하고 보존할 행도 0건이면 기존 events.json 을 덮어쓰지 않는다(rc 1)",
      _iso2_rc == 1 and json.loads(_iso2_raw) == {"events": _iso2_prev} and "[WARN] all 7 sources failed" in _iso2_log
      and _iso2_log.count("[WARN] ") >= 8, (_iso2_rc, _iso2_log.splitlines()[-4:], _iso2_raw[:80]))

# ---- 상설 라벨(끝이 1년 넘게 남은 행사) — 상세 상태줄·상태 라벨 ----
_wb = _web_ctx()
_r = json.loads(_wb.eval(r"""
(function(){ var A = window.__eventsApp;
  var longEv = {startDate:'2023-10-06', endDate:'2099-12-31'};
  var longEv2 = {startDate:'2025-10-23', endDate:'2028-08-31'};
  var shortEv = {startDate:'2027-01-01', endDate:'2027-01-31'};
  var liveLong = (__DATA.events || []).filter(function(e){ return A.statusOf(e, A.TODAY).key !== 'ended' && A.isLongRunning(e, A.TODAY); });
  return JSON.stringify({ longLabel: A.statusOf(longEv, A.TODAY).label, longLine: A.statusLine(longEv), longLine2: A.statusLine(longEv2),
    shortLabel: A.statusOf(shortEv, A.TODAY).label, shortLine: A.statusLine(shortEv), longFlag: A.isLongRunning(longEv, A.TODAY), shortFlag: A.isLongRunning(shortEv, A.TODAY),
    liveLong: liveLong.map(function(e){ return A.statusLine(e); }) }); })()
"""))
check("상설 라벨: 1년 넘게 남은 행사는 '상설'(N일 남음 없음), 보통 진행중은 '진행중 · N일 남음'",
      _r["longLabel"] == "상설" and _r["longLine"].startswith("상설 · 2099.12.31") and "일 남음" not in _r["longLine"]
      and _r["longLine2"].startswith("상설 · ") and "일 남음" not in _r["longLine2"]
      and _r["shortLabel"] == "진행중" and _r["shortLine"].startswith("진행중 · ") and _r["shortLine"].endswith("일 남음")
      and _r["longFlag"] is True and _r["shortFlag"] is False, _r)
check("상설 라벨: 실제 데이터의 초장기 행사(%d건)도 모두 '상설'로 표시되고 '일 남음'이 없다" % len(_r["liveLong"]),
      len(_r["liveLong"]) >= 1 and all(x.startswith("상설 · ") and "일 남음" not in x for x in _r["liveLong"]), _r["liveLong"])

# ---- 출처 표기 · 기사 원문 CTA · safeUrl ----
_r = json.loads(_wb.eval(r"""
(function(){ var A = window.__eventsApp; return JSON.stringify({
  popup: A.sourceLabel({source:'팝업큐레이션'}),
  news: A.sourceLabel({source:'뉴스 검증(자동)', officialUrl:'https://www.topstarnews.net/news/articleView.html?idxno=1'}),
  newsSub: A.sourceLabel({source:'뉴스 검증(자동)', officialUrl:'https://news.chosun.com/x'}),
  newsUnknown: A.sourceLabel({source:'뉴스 검증(자동)', link:'https://unknown.example.com/a'}),
  ctaNews: A.detailCtaText({source:'뉴스 검증(자동)'}), ctaKopis: A.detailCtaText({source:'KOPIS'}),
  safeJs: A.safeUrl('javascript:alert(1)'), safeData: A.safeUrl('data:text/html,hi'), safeHttp: A.safeUrl('http://ticket.interpark.com/x'), safeHttps: A.safeUrl('https://example.com/a')
}); })()
"""))
check("출처 표기: 팝업큐레이션 → '팝업 정보', 뉴스 검증은 기사 도메인 기반 언론사명(모르면 '뉴스 검증')",
      _r["popup"] == "팝업 정보" and _r["news"] == "톱스타뉴스" and _r["newsSub"] == "조선일보" and _r["newsUnknown"] == "뉴스 검증", _r)
check("뉴스 검증 CTA 문구는 '기사 원문 보기', 일반 행사는 '공식 페이지·예매 열기'",
      _r["ctaNews"] == "기사 원문 보기" and _r["ctaKopis"] == "공식 페이지·예매 열기", _r)
check("safeUrl: http(s)만 허용(javascript:·data: 차단)",
      _r["safeJs"] == "" and _r["safeData"] == "" and _r["safeHttp"].startswith("http://") and _r["safeHttps"].startswith("https://"), _r)
check("openDetail: dOpen href·표시에 safeUrl 적용 + CTA 문구를 detailCtaText 로 설정",
      "const openUrl = safeUrl(ev.officialUrl);" in html and "$('dOpen').href = openUrl || '#';" in html
      and "$('dOpen').style.display = openUrl ? '' : 'none';" in html and "$('dOpenTxt').textContent = detailCtaText(ev);" in html
      and 'id="dOpenTxt"' in html and "esc(detailCtaText(ev))" in html)
check("지도 저작권 표기 상시: ATTR_MAP 에 CARTO 없음 · OpenStreetMap contributors · © Esri",
      re.search(r"const ATTR_MAP = '([^']*)'", html) is not None
      and "OpenStreetMap contributors" in re.search(r"const ATTR_MAP = '([^']*)'", html).group(1)
      and "CARTO" not in re.search(r"const ATTR_MAP = '([^']*)'", html).group(1)
      and "Esri" in re.search(r"const ATTR_MAP = '([^']*)'", html).group(1))

# ---- ALERT_TOPICS 오탐 5종(단위 + 실제 데이터) ----
_r = json.loads(_wb.eval(r"""
(function(){ var A = window.__eventsApp;
  function ev(o){ var e = {id:'t', title:'', startDate:'2027-01-01', endDate:'2027-01-02', region:'서울', category:'전시'}; for (var k in o) e[k] = o[k]; return e; }
  function hits(o){ var e = ev(o), h = A.alertTopicHay(e); return A.ALERT_TOPICS.filter(function(t){ return A.alertTopicHayMatch(h, t.id); }).map(function(t){ return t.id; }); }
  var out = {
    kpopIllu: hits({title:'K-일러스트레이션페어 서울 2027'}), kpopS: hits({title:'스트레이 키즈 월드투어 서울'}),
    artMed: hits({title:'제42회 국제 의료기기 및 병원설비 전시회'}), artJogak: hits({title:'조각조각 가족이야기 엮기'}),
    artBo: hits({title:'2026 생활문화전시회 조각보 展'}), artJogakDeul: hits({title:'[서울역사박물관] 다시 모은 조각들, 인사동의 시간'}), artSculpt: hits({title:'야외조각전 《저 지평선을 어지럽혀라》'}),
    classicGukak: hits({title:'국립국악관현악단, 신년 음악회', genre:'한국음악(국악)'}), classicSym: hits({title:'[서울시립교향악단] 2027 서울시향 신년 음악회'}),
    kidsYooa: hits({title:'유아 첫 아시아 팬미팅: 서울', genre:'팬미팅'}), kidsChild: hits({title:'어린이 서커스 쇼 [양주]', genre:'서커스/마술'}),
    tradDance: hits({title:'공생', genre:'무용(서양/한국무용)'}), tradGukak: hits({title:'토요명품', genre:'한국음악(국악)'})
  };
  function live(id){ return __DATA.events.filter(function(e){ return A.statusOf(e, A.TODAY).key !== 'ended' && A.alertTopicHayMatch(A.alertTopicHay(e), id); }).map(function(e){ return (e.title || '') + '|' + (e.genre || ''); }); }
  out.live = {};
  ['kpop','art','classic','kids','trad'].forEach(function(id){ out.live[id] = live(id); });
  return JSON.stringify(out); })()
"""))
check("오탐 제거 kpop: '스트레이 키즈'만 매칭 — K-일러스트레이션페어는 kpop 아님",
      "kpop" not in _r["kpopIllu"] and "kpop" in _r["kpopS"], _r["kpopIllu"])
check("오탐 제거 art: 의료기기 전시회·조각보·조각조각·조각들 비매칭, 야외조각전은 매칭(제외어만 거름)",
      "art" not in _r["artMed"] and "art" not in _r["artJogak"] and "art" not in _r["artBo"] and "art" not in _r["artJogakDeul"] and "art" in _r["artSculpt"],
      (_r["artMed"], _r["artJogak"], _r["artBo"], _r["artJogakDeul"], _r["artSculpt"]))
check("오탐 제거 classic: 국악관현악단은 비매칭(국악으로 분류), 교향악단은 클래식 매칭",
      "classic" not in _r["classicGukak"] and "classic" in _r["classicSym"] and "trad" in _r["classicGukak"], (_r["classicGukak"], _r["classicSym"]))
check("오탐 제거 kids: 가수 유아 팬미팅은 비매칭, 어린이 공연은 매칭",
      "kids" not in _r["kidsYooa"] and "kids" in _r["kidsChild"], (_r["kidsYooa"], _r["kidsChild"]))
check("오탐 제거 trad: 무용(서양/한국무용) 장르는 비매칭(한국무용 키워드 제거), 국악 공연은 매칭",
      "trad" not in _r["tradDance"] and "trad" in _r["tradGukak"], (_r["tradDance"], _r["tradGukak"]))
check("오탐 제거 실데이터: kpop 에 일러스트레이션 없음 · art 에 의료기기/조각보/조각조각/조각들 없음 · classic 에 국악관현악 없음 · kids 에 유아 팬미팅 없음 · trad 에 무용 장르 없음",
      not any("일러스트레이션" in x for x in _r["live"]["kpop"])
      and not any(any(w in x for w in ("의료기기", "조각보", "조각조각", "조각들")) for x in _r["live"]["art"])
      and not any("국악관현악" in x for x in _r["live"]["classic"])
      and not any("유아 첫 아시아 팬미팅" in x for x in _r["live"]["kids"])
      and not any("무용(서양/한국무용)" in x for x in _r["live"]["trad"]),
      {k: len(v) for k, v in _r["live"].items()})

# ================================================================== 2차 보완: 브랜드 키트 · 디자인 완성도
import struct

ASSETS = os.path.join(BASE, "docs", "assets")


def _png_size(path):
    with open(path, "rb") as fh:
        b = fh.read(24)
    return struct.unpack(">II", b[16:24])


for _fn, _size in [("icon-512.png", (512, 512)), ("icon-192.png", (192, 192)), ("apple-touch-icon.png", (180, 180)), ("favicon-32.png", (32, 32)), ("og-image.png", (1200, 630)), ("brand-mark.png", (64, 64))]:
    _p = os.path.join(ASSETS, _fn)
    _ok = os.path.exists(_p) and open(_p, "rb").read(8) == b"\x89PNG\r\n\x1a\n" and _png_size(_p) == _size
    check("brand asset: docs/assets/%s (%dx%d PNG, 비어 있지 않음)" % (_fn, _size[0], _size[1]), _ok and os.path.getsize(_p) > 800, (_png_size(_p) if os.path.exists(_p) else None))

_mani_p = os.path.join(BASE, "docs", "manifest.webmanifest")
_mani = json.load(open(_mani_p, encoding="utf-8")) if os.path.exists(_mani_p) else {}
check("manifest: name/short_name '지금 행사' · start_url /events-now/ · standalone · theme/background #FFD6DC",
      _mani.get("name") == "지금 행사" and _mani.get("short_name") == "지금 행사" and _mani.get("start_url") == "/events-now/"
      and _mani.get("display") == "standalone" and str(_mani.get("theme_color", "")).upper() == "#FFD6DC"
      and str(_mani.get("background_color", "")).upper() == "#FFD6DC", _mani)
_icons = _mani.get("icons", [])
check("manifest: icons 192·512(metadata + PNG) — 실제 파일 존재",
      sorted(i.get("sizes") for i in _icons) == ["192x192", "512x512"] and all(i.get("type") == "image/png" for i in _icons)
      and all(os.path.exists(os.path.join(os.path.dirname(_mani_p), i.get("src", ""))) for i in _icons), _icons)

check("head: rel=icon(favicon-32) · apple-touch-icon(180) · manifest 연결",
      '<link rel="icon" type="image/png" sizes="32x32" href="./assets/favicon-32.png">' in html
      and '<link rel="apple-touch-icon" sizes="180x180" href="./assets/apple-touch-icon.png">' in html
      and '<link rel="manifest" href="./manifest.webmanifest">' in html)
check("head: og:image 절대 URL(1200×630) + twitter:image + twitter:card summary_large_image",
      '<meta property="og:image" content="https://yongun24.github.io/events-now/assets/og-image.png">' in html
      and '<meta property="og:image:width" content="1200">' in html and '<meta property="og:image:height" content="630">' in html
      and '<meta name="twitter:card" content="summary_large_image">' in html
      and '<meta name="twitter:image" content="https://yongun24.github.io/events-now/assets/og-image.png">' in html)

_faint = re.search(r"--faint: (#[0-9A-Fa-f]{6});", html).group(1)
check("css: --faint 저대비 보완 — 흰 카드·--ground 대비 4.5:1 이상 (%s, 이전 #9AA0A8 제거)" % _faint,
      _faint.upper() != "#9AA0A8" and contrast_ratio(_faint, "#FFFFFF") >= 4.5 and contrast_ratio(_faint, "#F6F7F9") >= 4.5,
      (_faint, round(contrast_ratio(_faint, "#FFFFFF"), 2), round(contrast_ratio(_faint, "#F6F7F9"), 2)))
check("badge: 무료는 틸 계열 — 진행중 초록(--green)과 색 분리",
      ".badge.free { background: var(--teal-bg); color: var(--teal); }" in html and "--teal: #0B6E8A;" in html and "--teal-bg: #E1F3F8;" in html
      and ".badge.ongoing { background: var(--green-bg); color: var(--green); }" in html)
_b = json.loads(ctx.eval("""(function(){ var A = window.__eventsApp, T = A.TODAY;
  var st = A.statusOf({startDate:'2026-12-20', endDate:'2027-01-02'}, T);
  var st0 = A.statusOf({startDate:'2026-12-20', endDate:T}, T);
  var ev = {id:'cl', title:'마감 임박', startDate:'2026-12-20', endDate:'2027-01-02', region:'서울', venue:'홀', category:'전시', isFree:true, source:'TourAPI'};
  return JSON.stringify({b: A.badgeText(ev, st), b0: A.badgeText(ev, st0), hb: A.hotBadges(ev, st), card: A.cardHTML(ev, st)});
})()"""))
check("badge: 곧 마감 + D-N → 한 배지 '곧 마감 D-1' (dday 배지 중복 제거 · 오늘까지는 '곧 마감 오늘까지')",
      _b["b"] == "곧 마감 D-1" and "곧 마감 D-1" in _b["card"] and "badge dday" not in _b["card"]
      and "badge dday" not in _b["hb"] and _b["b0"] == "곧 마감 오늘까지", _b)

check("상세 포스터: 넓은 4:5 프레임 + object-fit: contain + var(--card) 배경(다크모드 통일)",
      ".thumb.d-poster {" in html and "aspect-ratio: 4 / 5; max-height: 420px;" in html
      and ".thumb.d-poster img { object-fit: contain; background: var(--card); }" in html
      and 'class="thumb big d-poster" id="dThumb"' in html and "flex-direction: column" in re.search(r"\.d-top \{(.*?)\}", html, re.S).group(1))
check("상세 포스터: 클릭 시 기존 전체화면 라이트박스(zoomable·openLightbox) 유지",
      "closest('#dThumb')" in app_js and "function openLightbox()" in app_js and "if (e.target.closest('#dThumb')) { openLightbox(); return; }" in app_js)
check("랜딩 다크모드 레터박스 P1-8: .landing-poster img 배경 #fff → var(--card)",
      ".landing-poster img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; display: block; background: var(--card); }" in html)

MAILTO = "mailto:yongun2437@gmail.com?subject=%5B%EC%A7%80%EA%B8%88%20%ED%96%89%EC%82%AC%5D%20%ED%96%89%EC%82%AC%20%EB%93%B1%EB%A1%9D%C2%B7%EC%A0%9C%ED%9C%B4%20%EB%AC%B8%EC%9D%98"
check("푸터: '행사 등록·제휴 문의' mailto 링크 1줄 (목록 푸터 + 랜딩 푸터)",
      html.count('href="' + MAILTO + '"') == 2 and html.count(">행사 등록·제휴 문의</a>") == 2 and 'class="foot-inquiry"' in html)

check("터치 영역: .drawer-close·.sum-chip·.view-seg button·.chip·.toggle ::after 확장(보이는 높이는 그대로)",
      all(x in html for x in ['.drawer-close::after { content: ""; position: absolute; inset: -6px -6px; }', '.sum-chip::after { content: ""; position: absolute; inset: -8px -3px; }', '.view-seg button::after { content: ""; position: absolute; inset: -3px -2px; }', '.chip::after { content: ""; position: absolute; inset: -4px -2px; }', '.toggle::after { content: ""; position: absolute; inset: -4px -2px; }'])
      and ".view-seg button {\n    width: 38px; height: 38px;" in html)
check("상단 제목줄: 🎪 이모지 대신 브랜드 마크(assets/brand-mark.png, 30px)",
      '<img class="brand-mark" src="./assets/brand-mark.png" width="30" height="30" alt="">지금 행사' in html and "🎪" not in html
      and ".brand-mark { width: 30px; height: 30px;" in html)


# ================================================================== 2027-01-02 UI 개편: 빈 포스터 컴팩트 배너 · 타이틀 줄 · 알림 시트
pctx = new_ctx()
pctx.eval(APP + ".boot();")
flush(pctx)
_tl = pctx.eval("document.getElementById('todayLine').textContent")
check("타이틀 줄 날짜: 짧게 축약(1.1(금) · 진행중 N) — 연도·'곧 시작' 없이 한 줄에 들어감, title 에는 전체 날짜",
      re.match(r"^1\.1\(금\) · 진행중 \d+$", _tl) is not None and "곧 시작" not in _tl and "년" not in _tl
      and "2027년 1월 1일 금요일" in pctx.eval("document.getElementById('todayLine').getAttribute('title')"), _tl)
check("타이틀 줄 css: safe-area inset 은 맨 위 .title-line 이 맡고 header.top 은 padding 4px 14px 6px(스크롤 시 두 줄만 고정), 지도 모드는 header 가 inset 회복",
      ".title-line { display: flex; align-items: center; gap: 8px; padding: calc(6px + env(safe-area-inset-top)) 2px 2px; }" in html
      and "margin: 0 -14px; padding: 4px 14px 6px;" in html
      and "body.map-mode header.top { padding-top: calc(6px + env(safe-area-inset-top)); }" in html)

_noimg_ev2 = next(e for e in events if not e.get("imageUrl"))
_withimg_ev = next(e for e in events if e.get("imageUrl"))
pctx.eval(APP + ".openDetail(" + json.dumps(_noimg_ev2["id"]) + ");")
_dth = pctx.eval("document.getElementById('dThumb').innerHTML")
check("상세(사진 없음): 4:5 빈 포스터 대신 납작한 컴팩트 배너 — d-compact + 모노그램/분류명/'대표 사진 준비 중', zoom-badge·role 없음",
      pctx.eval("document.getElementById('dThumb').classList.contains('d-compact')") is True
      and 'class="pc-mono"' in _dth and 'class="pc-cat"' in _dth and "대표 사진 준비 중" in _dth
      and 'zoom-badge' not in _dth and pctx.eval("document.getElementById('dThumb').getAttribute('role')") is None
      and pctx.eval("document.getElementById('dThumb').getAttribute('tabindex')") is None, _dth[:300])
check("상세(사진 없음) css: 컴팩트 배너 높이 76px · 모서리 14px · 은은한 카테고리 그라데이션(라이트/다크 공용 color-mix)",
      ".thumb.d-poster.d-compact {" in html and "height: 76px; max-height: 76px; aspect-ratio: auto;" in html
      and "border-radius: 14px; padding: 0 14px; display: flex; align-items: center; justify-content: flex-start; gap: 10px;" in html
      and "color-mix(in srgb, var(--c, #555) 15%, var(--card))" in html
      and ".thumb.d-poster.d-compact .pc-note, .landing-poster.is-compact .pc-note {" in html)
pctx.eval(APP + ".openDetail(" + json.dumps(_withimg_ev["id"]) + ");")
check("상세(사진 있음): 기존 4:5 포스터 프레임 유지 — zoom-badge + role=button, d-compact 아님",
      'zoom-badge' in pctx.eval("document.getElementById('dThumb').innerHTML")
      and pctx.eval("document.getElementById('dThumb').classList.contains('d-compact')") is False
      and pctx.eval("document.getElementById('dThumb').getAttribute('role')") == "button")
pctx.eval("var __fi = { style: {}, getAttribute: function(){ return '2'; }, setAttribute: function(){}, parentNode: document.getElementById('dThumb') }; window.__evImgErr(__fi);")
check("상세: 사진 로드 실패(onerror 재시도 소진 → __evImgErr) → 납작한 컴팩트 배너로 전환, 크게 보기 불가",
      pctx.eval("__fi.style.display") == "none"
      and pctx.eval("document.getElementById('dThumb').classList.contains('d-compact')") is True
      and "대표 사진 준비 중" in pctx.eval("document.getElementById('dThumb').innerHTML")
      and pctx.eval("document.getElementById('dThumb').getAttribute('role')") is None
      and pctx.eval(APP + ".openLightbox()") is False)

# 공유 랜딩(?event=) 도 사진 없는 행사는 같은 컴팩트 배너
l2 = new_ctx(search="?event=" + _noimg_ev2["id"])
l2.eval(APP + ".boot();")
flush(l2)
lh2 = l2.eval("document.getElementById('landingWrap').innerHTML")
_lp_seg = lh2[lh2.index('landing-poster'):lh2.index('l-badges')] if 'landing-poster' in lh2 and 'l-badges' in lh2 else ''
check("랜딩: 사진 없는 행사 → landing-poster is-compact(76px) + lp-compact 모노그램/'대표 사진 준비 중', 안에 <img> 없음",
      'class="landing-poster is-compact"' in lh2 and 'class="lp-compact"' in lh2 and "대표 사진 준비 중" in lh2 and 'class="pc-mono"' in lh2
      and '<img' not in _lp_seg, _lp_seg[:300])
check("랜딩 css: .landing-poster.is-compact 76px·모서리 14px, .lp-compact 는 사진 있을 때 숨김",
      ".landing-poster.is-compact {" in html and "aspect-ratio: auto; height: 76px; border-radius: 14px;" in html
      and ".landing-poster .lp-compact { display: none; }" in html and ".landing-poster.is-compact .lp-compact { display: flex;" in html)
l3 = new_ctx(search="?event=" + ev_id)
l3.eval(APP + ".boot();")
flush(l3)
l3.eval("var __lb = { classList: { __cls: {}, contains: function(c){ return c === 'landing-poster'; }, add: function(c){ this.__cls[c] = true; } } }; window.__evPosterFail({ parentNode: __lb });")
check("랜딩: 사진 로드 실패(__evPosterFail) → is-compact 로 전환", l3.eval("!!__lb.classList.__cls['is-compact']") is True)

# 팝업큐레이션 30건 og:image 보강
_pop_ev = [e for e in events if e.get("source") == "팝업큐레이션"]
_pop_img = [e for e in _pop_ev if e.get("imageUrl")]
check("팝업큐레이션: 30건 중 28건 대표 이미지(https) — 인스타그램 2건은 빈 값 유지(우회 안 함)",
      len(_pop_ev) == 30 and len(_pop_img) >= 28 and all(str(e["imageUrl"]).startswith("https://") for e in _pop_img)
      and all(not e.get("imageUrl") for e in _pop_ev if "instagram.com" in (e.get("officialUrl") or "")),
      (len(_pop_ev), len(_pop_img), [e["id"] for e in _pop_ev if not e.get("imageUrl")]))
_cur = json.load(open(os.path.join(BASE, "popup_curated.json"), encoding="utf-8"))
check("popup_curated.json: 30건 중 28건 imageUrl(https) 채움",
      len(_cur["items"]) == 30 and sum(1 for it in _cur["items"] if it.get("imageUrl")) >= 28
      and all(it.get("imageUrl", "").startswith("https://") for it in _cur["items"] if it.get("imageUrl")))
check("enrich_popup_images.py: og:image/twitter:image 추출 · https만 · 실제 이미지 시그니처·크기 확인 · 인스타그램 우회 없음",
      os.path.exists(os.path.join(BASE, "enrich_popup_images.py")) and "def extract_for(" in open(os.path.join(BASE, "enrich_popup_images.py"), encoding="utf-8").read()
      and "instagram.com" in open(os.path.join(BASE, "enrich_popup_images.py"), encoding="utf-8").read())

# 알림 시트 컴팩트화
check("알림 시트: 안내 팁을 1~2줄로 축약(패딩 8px 11px · 12px · 원형 표시 18px)",
      '<p><b>안드로이드 앱 출시 때</b> 고른 주제·키워드·지역의 새 행사만 알려드려요</p>' in html
      and ".notice {\n    display: flex; gap: 8px; align-items: flex-start; background: var(--fill); border-radius: 12px;\n    padding: 8px 11px; margin: 4px 0 0; font-size: 12px;" in html
      and ".notice .mark { flex-shrink: 0; width: 18px; height: 18px;" in html)
check("알림 시트 css: 관심 주제 칩 34px · padding 0 10px 0 12px · gap 6px · 터치 ::after 44px",
      ".checks { display: flex; flex-wrap: wrap; gap: 6px; }" in html
      and ".check > span {\n    position: relative; display: inline-flex; align-items: center; gap: 5px; height: 34px; padding: 0 10px 0 12px; border-radius: 999px;" in html
      and ".check > span::after { content: \"\"; position: absolute; inset: -5px -3px; }" in html)
check("알림 시트 css: 건수 배지 11px 소형 알약 — 칩 스타일을 물려받지 않게 .check > span 로 한정, 선택 칩 위에서는 은은한 반투명(on-key 18%)",
      ".check span {" not in html and ".check > span {" in html
      and ".check .cnt {\n    display: inline-grid; place-items: center; min-width: 18px; height: 18px; padding: 0 5px; border-radius: 999px;" in html
      and "font-size: 11px; font-weight: 700; line-height: 1; letter-spacing: 0;" in html
      and ".check input:checked + span .cnt { background: color-mix(in srgb, var(--on-key) 18%, transparent); color: inherit; }" in html)


# ================================================================== 2027-01-02 3차: PLATFORM 스위치 · GA4 자리 · 약관·방침 · 출시 패키지
check("platform: 기본값 상수 PLATFORM_DEFAULT = 'web' · IS_TOSS 분기 · ?platform= 쿼리 지원",
      "const PLATFORM_DEFAULT = 'web';" in app_js and "const IS_TOSS = PLATFORM === 'toss';" in app_js
      and "replace(/^\\?/, '').split('&')" in app_js and "=== 'platform'" in app_js
      and "(q === 'web' || q === 'play' || q === 'toss' || q === 'pickle')" in app_js
      and "const PLATFORM = (function () {" in app_js)
check("platform: 기본(웹) PLATFORM='web' · IS_TOSS=false · applyPlatformCopy()는 아무것도 바꾸지 않음",
      ctx.eval(APP + ".PLATFORM") == "web" and ctx.eval(APP + ".IS_TOSS") is False and ctx.eval(APP + ".applyPlatformCopy()") is False)
check("platform: 웹 알림 카드·시트 정적 제목은 기본 그대로(내 관심 분야 알림 설정) + 분기용 id(alertCardTitle·alertNotice·alertSwitchRow)",
      'id="alertCardTitle">내 관심 분야 알림 설정</h2>' in html and 'id="aTitle">내 관심 분야 알림 설정</h2>' in html
      and 'id="alertSwitchRow" for="alertOn"' in html and 'id="alertNotice"' in html
      and 'id="alertSummary">관심 분야와 지역을 골라 두면 안드로이드 앱 출시 때 새 행사 알림으로 이어져요.</p>' in html)

# ?platform=toss 쿼리로 전환
tq = new_ctx(search="?platform=toss")
tq.eval(APP + ".boot();")
flush(tq)
check("platform(toss): ?platform=toss 쿼리 → PLATFORM='toss' · IS_TOSS=true",
      tq.eval(APP + ".PLATFORM") == "toss" and tq.eval(APP + ".IS_TOSS") is True)
check("platform(toss): 상단 알림 버튼 aria-label → '내 관심 분야 저장'",
      tq.eval("document.getElementById('openAlert').getAttribute('aria-label')") == "내 관심 분야 저장")
check("platform(toss): 카드 제목·시트 제목 → '내 관심 분야 저장' (알림 문구 없음)",
      tq.eval("document.getElementById('alertCardTitle').textContent") == "내 관심 분야 저장"
      and tq.eval("document.getElementById('aTitle').textContent") == "내 관심 분야 저장"
      and "알림" not in tq.eval("document.getElementById('alertCardTitle').textContent + document.getElementById('aTitle').textContent"))
_nt = tq.eval("document.getElementById('alertNotice').innerHTML")
check("platform(toss): 안내 문구에서 '안드로이드 앱 출시' 제거 → '이 기기에만 저장'+'내 관심사' 안내로 교체",
      "안드로이드" not in _nt and "이 기기에만 저장" in _nt and "내 관심사" in _nt, _nt)
check("platform(toss): 푸시 알림 스위치 행 숨김(hidden + display:none)",
      tq.eval("document.getElementById('alertSwitchRow').hidden") is True
      and tq.eval("document.getElementById('alertSwitchRow').style.display") == "none")
_sm0 = tq.eval("document.getElementById('alertSummary').textContent")
check("platform(toss): 관심사 없을 때 요약 문구도 알림 대신 '내 관심사 필터' 안내",
      "안드로이드" not in _sm0 and "알림" not in _sm0 and "내 관심사" in _sm0, _sm0)
_tt = json.loads(tq.eval("(function(){ var A = window.__eventsApp; var tid = A.ALERT_TOPICS[0].id; A.setAlertTopic(tid, true); A.setAlertRegion('서울', true); A.renderAlertSheet(); return JSON.stringify({ summary: document.getElementById('alertSummary').textContent, hasOn: document.getElementById('openAlert').classList.contains('has-on'), interest: A.alertHasInterest(), region: A.alertHasRegion(), topics: A.alertState.topics.size, regs: A.alertState.regs.size, swHidden: document.getElementById('alertSwitchRow').hidden, notice: document.getElementById('alertNotice').innerHTML }); })()"))
check("platform(toss): 주제·지역 저장은 그대로 동작(내 관심사 필터용) — 요약 '저장한 관심사: …', 벨 has-on, 스위치·안내는 유지",
      _tt["interest"] is True and _tt["region"] is True and _tt["topics"] == 1 and _tt["regs"] == 1
      and _tt["summary"].startswith("저장한 관심사: ") and "내 관심사 필터" in _tt["summary"]
      and "안드로이드" not in _tt["summary"] and _tt["hasOn"] is True and _tt["swHidden"] is True
      and "안드로이드" not in _tt["notice"], _tt)

# ?platform=play: 알림 UI 유지
pq = new_ctx(search="?platform=play")
pq.eval(APP + ".boot();")
flush(pq)
_pl = json.loads(pq.eval("(function(){ var A = window.__eventsApp; var tid = A.ALERT_TOPICS[0].id; A.setAlertTopic(tid, true); A.setAlertOn(true); A.renderAlertSheet(); return JSON.stringify({ platform: A.PLATFORM, toss: A.IS_TOSS, summary: document.getElementById('alertSummary').textContent, swHidden: document.getElementById('alertSwitchRow').hidden, copy: A.applyPlatformCopy(), label: document.getElementById('openAlert').getAttribute('aria-label') }); })()"))
check("platform(play): PLATFORM='play' · 알림 UI 유지(스위치 표시 · '알림 조건' 요약 · applyPlatformCopy no-op)",
      _pl["platform"] == "play" and _pl["toss"] is False and _pl["swHidden"] is False and _pl["copy"] is False
      and _pl["summary"].startswith("알림 조건: ") and "안드로이드 정식 앱 출시 때" in _pl["summary"]
      and _pl["label"] is None, _pl)

# ---- GA4 방문 통계 자리 ----
check("GA4: 상수 GA_MEASUREMENT_ID = '' 빈 값 + 로더(initGA4·ga4ScriptUrl) · 정적 HTML 에 gtag <script> 없음",
      "const GA_MEASUREMENT_ID = '';" in app_js and "function initGA4(" in app_js and "function ga4ScriptUrl(" in app_js
      and app_js.count("googletagmanager.com/gtag/js") == 1
      and re.search(r"<script[^>]*googletagmanager", html) is None and "googletagmanager" not in html[:html.index("<script>")])
check("GA4: boot() 가 initGA4() 를 호출한다", "  function boot() {\n    applyPlatformCopy();\n    initGA4();" in app_js)
gctx = new_ctx()
gctx.eval("""
var __appended = [];
document.createElement = function (t) { return { tagName: String(t).toUpperCase(), id: '', src: '', async: false }; };
document.head = { appendChild: function (el) { __appended.push(el); return el; } };
""")
_g0 = json.loads(gctx.eval("(function(){ var A = window.__eventsApp; return JSON.stringify({ url: A.ga4ScriptUrl(), init: A.initGA4(), n: __appended.length, gtag: typeof window.gtag, layer: typeof window.dataLayer }); })()"))
check("GA4: GA_MEASUREMENT_ID 빈 값이면 initGA4() false · 스크립트 미로드(gtag·dataLayer 없음)",
      _g0["url"] == "" and _g0["init"] is False and _g0["n"] == 0 and _g0["gtag"] == "undefined" and _g0["layer"] == "undefined", _g0)
_gbad = json.loads(gctx.eval("(function(){ var A = window.__eventsApp; return JSON.stringify({ url: A.ga4ScriptUrl('not-a-ga-id'), init: A.initGA4('not-a-ga-id'), n: __appended.length }); })()"))
check("GA4: 형식이 아닌 값은 거부(스크립트 미로드)", _gbad["url"] == "" and _gbad["init"] is False and _gbad["n"] == 0, _gbad)
_g1 = json.loads(gctx.eval("(function(){ var A = window.__eventsApp; var r = A.initGA4('G-TEST123456'); return JSON.stringify({ r: r, n: __appended.length, src: __appended.length ? __appended[0].src : '', async: __appended.length ? __appended[0].async : null, id: __appended.length ? __appended[0].id : '', layer: (window.dataLayer || []).map(function (a) { return Array.prototype.slice.call(a); }), again: A.initGA4('G-TEST123456'), n2: __appended.length }); })()"))
check("GA4: 측정 ID 한 줄을 넣으면 gtag.js 1회 로드 + js·config(기본 page_view) 전송 준비 · 중복 로드 없음",
      _g1["r"] is True and _g1["n"] == 1 and _g1["src"] == "https://www.googletagmanager.com/gtag/js?id=G-TEST123456" and _g1["async"] is True
      and _g1["id"] == "ga4-gtag" and len(_g1["layer"]) == 2 and _g1["layer"][0][0] == "js" and _g1["layer"][1] == ["config", "G-TEST123456"]
      and _g1["again"] is True and _g1["n2"] == 1, _g1)
bb = new_ctx()
bb.eval("var __appended = []; document.createElement = function (t) { return { tagName: String(t).toUpperCase(), id: '', src: '', async: false }; }; document.head = { appendChild: function (el) { __appended.push(el); return el; } };")
bb.eval(APP + ".boot();")
flush(bb)
check("GA4: boot() 를 실제로 돌려도 빈 값이면 gtag 스크립트 0건(쿠키·트래킹 0)",
      bb.eval("__appended.length") == 0 and bb.eval("typeof window.gtag") == "undefined")

# ---- P0-3: 개인정보처리방침 · 이용약관 정적 페이지 ----
PRIV_PATH = os.path.join(BASE, "docs", "privacy.html")
TERMS_PATH = os.path.join(BASE, "docs", "terms.html")
check("약관: docs/privacy.html · docs/terms.html 존재", os.path.exists(PRIV_PATH) and os.path.exists(TERMS_PATH))
priv = open(PRIV_PATH, encoding="utf-8").read() if os.path.exists(PRIV_PATH) else ""
terms = open(TERMS_PATH, encoding="utf-8").read() if os.path.exists(TERMS_PATH) else ""
check("privacy.html: 서비스명 지금 행사 · 문의 yongun2437@gmail.com · 시행일 2027-01-02",
      "지금 행사" in priv and "yongun2437@gmail.com" in priv and "2027-01-02" in priv and "개인정보처리방침" in priv)
check("privacy.html: 수집하는 개인정보 없음 · 회원가입·로그인 없음",
      "개인정보를 수집하지 않는" in priv and "회원가입·로그인" in priv and "수집하거나 저장하지 않습니다" in priv)
check("privacy.html: 기기 내 저장(localStorage) — 찜·다녀온 스탬프·관심 주제·등록 위치",
      "localStorage" in priv and "찜" in priv and "스탬프" in priv and "관심 주제" in priv and "등록한 위치" in priv and "sessionStorage" in priv)
check("privacy.html: 위치 — '내 주변'에서 누를 때만 1회성 요청 · 서버 미저장",
      "내 주변" in priv and "1회성" in priv and "서버에 저장하지 않습니다" in priv and "현재 위치 사용하기" in priv)
check("privacy.html: 제3자 제공 없음 + 외부 연동(GitHub Pages·OpenStreetMap/Nominatim·출처 기관 공개 이미지)",
      "제3자" in priv and "판매·대여·제공하지 않습니다" in priv and "GitHub Pages" in priv and "Nominatim" in priv
      and "OpenStreetMap" in priv and "한국관광공사" in priv and "언론사" in priv)
check("privacy.html: 이용자 권리(브라우저·앱 데이터 삭제로 즉시 삭제) · 광고/통계 없음",
      "이용자의 권리" in priv and "사이트 데이터" in priv and "즉시" in priv and "광고" in priv and "쿠키" in priv)
check("terms.html: 서비스 소개(단기 행사 정보 큐레이션) · 시행일 2027-01-02 · 문의처",
      "단기 행사" in terms and "큐레이션" in terms and "2027-01-02" in terms and "yongun2437@gmail.com" in terms)
check("terms.html: 정보 정확성·변동 면책(주최 측 사정·공식 페이지 확인 안내)",
      "정확성" in terms and "변동" in terms and "주최 측 사정" in terms and "공식 페이지" in terms and "책임지지 않습니다" in terms)
check("terms.html: 외부 링크·저작권(원천 출처 표기) · 스폰서(AD) 표시 원칙",
      "저작권" in terms and "출처" in terms and "AD" in terms and "스폰서" in terms and "광고" in terms)
for nm, src in [("privacy.html", priv), ("terms.html", terms)]:
    check("%s: 모바일 뷰포트 · 라이트/다크 대응 · 파스텔 핑크 포인트 · 외부 CDN 0건" % nm,
          'name="viewport"' in src and "prefers-color-scheme: dark" in src and ("#FFD6E0" in src and "#FFECF2" in src)
          and "<script" not in src and "fonts.googleapis" not in src and "cdn." not in src and "@import" not in src
          and "http://" not in src)
check("푸터(웹): 목록·공유 랜딩 모두 개인정보처리방침 · 이용약관 링크(./privacy.html · ./terms.html)",
      html.count('href="./privacy.html"') == 2 and html.count('href="./terms.html"') == 2
      and html.count('<p class="foot-legal"><a href="./privacy.html">개인정보처리방침</a> · <a href="./terms.html">이용약관</a></p>') == 2
      and '<p class="foot-legal"><a href="./privacy.html">개인정보처리방침</a> · <a href="./terms.html">이용약관</a></p>' in ctx.eval(APP + ".footerHTML()"))
_rc = new_ctx(search="?event=" + ev_id)
_rc.eval(APP + ".boot();")
flush(_rc)
check("푸터(공유 랜딩): 렌더된 랜딩 푸터에도 정책 링크 2개",
      _rc.eval("document.getElementById('landingWrap').innerHTML").count('href="./privacy.html"') == 1
      and _rc.eval("document.getElementById('landingWrap').innerHTML").count('href="./terms.html"') == 1)

# ---- 출시 패키지 문서 ----
CHK_PATH = os.path.join(BASE, "LAUNCH_CHECKLIST.md")
chk = open(CHK_PATH, encoding="utf-8").read() if os.path.exists(CHK_PATH) else ""
check("LAUNCH_CHECKLIST.md 존재", os.path.exists(CHK_PATH) and len(chk) > 1500)
check("LAUNCH_CHECKLIST: Google Play Data safety 답안(수집 없음 · 위치 기기 내 일회성 · 광고 없음)",
      "Data safety" in chk and "수집·공유하는 데이터 없음" in chk and "기기에서 일회성 처리" in chk
      and "광고 없음" in chk and "데이터 공유" in chk and "데이터 삭제" in chk)
_m_short = re.search(r"### 짧은 설명[^\n]*\n```\n(.+?)\n```", chk)
_short = _m_short.group(1).strip() if _m_short else ""
_m_long = re.search(r"### 긴 설명[^\n]*\n```\n(.+?)\n```", chk, re.S)
_long = _m_long.group(1).strip() if _m_long else ""
_m_kw = re.search(r"### 키워드\n```\n(.+?)\n```", chk)
_kw = _m_kw.group(1).strip() if _m_kw else ""
check("LAUNCH_CHECKLIST: 짧은 설명 80자 이내 · 긴 설명 1문단 · 키워드 목록",
      bool(_short) and len(_short) <= 80 and len(_long) >= 120 and "\n\n" not in _long and "지금 행사" in _long
      and all(k in _kw for k in ["전시", "박람회", "축제", "공연", "팝업", "K-pop"]), (len(_short), len(_long)))
check("LAUNCH_CHECKLIST: 자산 경로 — icon-512.png · og-image.png · privacy.html · terms.html",
      all(a in chk for a in ["docs/assets/icon-512.png", "docs/assets/og-image.png", "docs/privacy.html", "docs/terms.html"]))
check("LAUNCH_CHECKLIST: 출시 직전 수동 입력 3곳 체크박스(STORE_URLS · GA_MEASUREMENT_ID · PLATFORM)",
      all(a in chk for a in ["- [ ] **① `STORE_URLS`**", "- [ ] **② `GA_MEASUREMENT_ID`**", "- [ ] **③ `PLATFORM_DEFAULT`**"]))
check("LAUNCH_CHECKLIST: P0-2 미니앱 데이터 동기화 안내(수동 빌드 절차 + 정기 액션 등록 안 함)",
      "P0-2" in chk and "build_app.py" in chk and "build_image_map.py" in chk and "cp work/events-now/docs/events.json mini-apps/events-now/events.json" in chk
      and "정기 액션 등록은 하지 않았습니다" in chk and "mini-app update e45e8f52-d1a2-4c15-b940-483a91664ffe" in chk)

# ================================================================== 상세 시트 스크롤 초기화(닫고 다른 행사 열면 맨 위)
def flush_rafs(c):
    for _ in range(4):
        if not c.eval("__rafs.length"):
            break
        c.eval("(function(){ var q = __rafs.splice(0, __rafs.length); for (var i = 0; i < q.length; i++) q[i](); })()")

_rs0 = app_js.index("function resetOverlayScroll")
_rs1 = app_js.index("function openOverlay", _rs0)
_rsa = app_js.index("function clearOverlayScroll")
check("스크롤 초기화(구조): 시트 스크롤 영역(.sheet·.sheet-body·.legal-body) 선택 상수 + 즉시 0 + rAF 1회 재적용(지연 타이머 없음)",
      "const OVERLAY_SCROLLS = '.sheet, .sheet-body, .legal-body';" in app_js
      and _rsa < _rs0 < _rs1
      and "scrollers[i].scrollTop = 0;" in app_js[_rsa:_rs0]
      and "if (typeof o.scrollTop === 'number' && o.scrollTop !== 0) o.scrollTop = 0;" in app_js[_rsa:_rs0]
      and "requestAnimationFrame(function () { clearOverlayScroll(o); });" in app_js[_rs0:_rs1]
      and "setTimeout" not in app_js[_rsa:_rs1] and "setInterval" not in app_js[_rsa:_rs1])
check("스크롤 초기화(배선): openOverlay 가 open 처리 직후 resetOverlayScroll(o) · closeOverlays 가 모든 오버레이 clearOverlayScroll(o) · 필터 드로어도 열 때 초기화",
      "o.setAttribute('aria-hidden', 'false');\n    resetOverlayScroll(o);\n    lockBodyScroll();" in app_js
      and ".forEach(o => { o.classList.remove('open'); o.setAttribute('aria-hidden', 'true'); clearOverlayScroll(o); });" in app_js
      and "if (d && state.filterOpen) clearOverlayScroll(d);" in app_js)
check("스크롤 초기화(대상): 상세 시트의 실제 스크롤 영역은 overflow-y:auto 인 .sheet (resetOverlayScroll 대상에 .sheet 포함)",
      re.search(r"\.sheet \{\s*width: 100%; max-width: 760px; max-height: 88vh; overflow-y: auto;", html) is not None
      and ".sheet" in ctx.eval(APP + ".OVERLAY_SCROLLS") and ".sheet-body" in ctx.eval(APP + ".OVERLAY_SCROLLS"))

sctx = new_ctx()
sctx.eval(APP + ".boot();")
flush(sctx)
_s_a = events[0]["id"]
_s_b = next(e["id"] for e in events[1:] if e["id"] != _s_a)
sctx.eval("var __A = " + APP + "; var __ov = document.getElementById('detailOverlay'); var __sc = __ov.querySelectorAll('.sheet')[0];")
_sr = json.loads(sctx.eval("""(function(){
  __A.openDetail(%s);
  var a = { open: __ov.classList.contains('open'), initial: __sc.scrollTop, title: document.getElementById('dTitle').textContent };
  __sc.scrollTop = 999;
  __A.closeOverlays();
  var afterClose = __sc.scrollTop;
  __sc.scrollTop = 999;
  __A.openDetail(%s);
  var afterOpen = __sc.scrollTop;
  var rafs = __rafs.length;
  __sc.scrollTop = 999;
  var q = __rafs.splice(0, __rafs.length); for (var i = 0; i < q.length; i++) q[i]();
  return JSON.stringify({ a: a, afterClose: afterClose, afterOpen: afterOpen, rafs: rafs, afterRaf: __sc.scrollTop, title: document.getElementById('dTitle').textContent });
})()""" % (json.dumps(_s_a), json.dumps(_s_b))))
check("스크롤 초기화: 상세 시트를 scrollTop=999 로 내려 둔 채 닫고 다른 행사 열면 scrollTop === 0 (닫을 때도 0으로 비움)",
      _sr["a"]["open"] is True and _sr["a"]["initial"] == 0 and _sr["afterClose"] == 0 and _sr["afterOpen"] == 0
      and _sr["title"] != _sr["a"]["title"], _sr)
check("스크롤 초기화: rAF 안전 재적용 — 표시 뒤 WebView 가 스크롤 위치를 되돌려도 다음 프레임에 다시 0 · 타이머 없음(즉시 1회)",
      _sr["rafs"] >= 1 and _sr["afterRaf"] == 0 and sctx.eval("__timers.length") == 0, _sr)
_sr2 = json.loads(sctx.eval("""(function(){
  __sc.scrollTop = 640;
  __A.openDetail(%s);
  return JSON.stringify({ top: __sc.scrollTop, rafs: __rafs.length });
})()""" % json.dumps(_s_a)))
check("스크롤 초기화: 닫지 않고 바로 다른 상세를 다시 열어도 즉시 0", _sr2["top"] == 0 and _sr2["rafs"] >= 1, _sr2)
_sov = json.loads(sctx.eval("""(function(){
  var ids = ['stampOverlay', 'calendarOverlay', 'locOverlay', 'alertOverlay', 'detailOverlay'];
  var out = {};
  for (var i = 0; i < ids.length; i++) {
    var o = document.getElementById(ids[i]);
    var ks = o.querySelectorAll('.sheet, .sheet-body');
    ks[0].scrollTop = 777; ks[1].scrollTop = 888;
    __A.openOverlay(ids[i]);
    out[ids[i]] = [ks[0].scrollTop, ks[1].scrollTop, o.classList.contains('open')];
  }
  var od = document.getElementById('detailOverlay');
  var kd = od.querySelectorAll('.sheet, .sheet-body');
  __A.closeOverlays();
  out.closed = [kd[0].scrollTop, kd[1].scrollTop, od.classList.contains('open')];
  return JSON.stringify(out);
})()"""))
check("스크롤 초기화: 다른 바텀시트(다녀온 기록·캘린더·내 위치·알림)도 열 때 .sheet·.sheet-body scrollTop = 0 · 닫을 때도 0",
      all(_sov[k] == [0, 0, True] for k in ["stampOverlay", "calendarOverlay", "locOverlay", "alertOverlay", "detailOverlay"])
      and _sov["closed"] == [0, 0, False], _sov)
_sfd = json.loads(sctx.eval("(function(){ var d = document.getElementById('filterDrawer'); d.scrollTop = 320; __A.setFilterDrawer(true); var opened = d.scrollTop; d.scrollTop = 120; __A.setFilterDrawer(false); return JSON.stringify({ opened: opened, closed: d.scrollTop, hidden: d.hidden, filterOpen: __A.state.filterOpen }); })()"))
check("스크롤 초기화: 필터 드로어(setFilterDrawer(true))도 열 때 scrollTop = 0 (닫을 때는 건드리지 않음)",
      _sfd["opened"] == 0 and _sfd["closed"] == 120 and _sfd["hidden"] is True and _sfd["filterOpen"] is False, _sfd)

# ================================================================== 스킨 4종 (dark 기본 · pink · paper · orig)
_skin_path = os.path.join(BASE, "docs", "assets", "skin.js")
_skin_js = open(_skin_path, encoding="utf-8").read() if os.path.exists(_skin_path) else ""
check("skin: 정적 <html lang=\"ko\" data-wide> 는 그대로(첫 페인트 전에 skin.js 가 data-skin 을 정한다)",
      '<html lang="ko" data-wide>' in html and 'data-skin=' not in html[html.index('<html'):html.index('<head>')])
check("skin: <head>에서 ./assets/skin.js 로드(본문 페인트 전에 data-skin 적용) · 로컬 파일 존재",
      '<script src="./assets/skin.js"></script>' in html[html.index('<head>'):html.index('</head>')]
      and html.index('<script src="./assets/skin.js"></script>') < html.index('<style>') and len(_skin_js) > 500)
check("skin: 임시 미리보기 바(#skinPreviewBar·.skin-preview-bar) 제거 — 화면에는 팔레트 버튼(#skinBtn)과 시트(#skinOverlay)만",
      'skinPreviewBar' not in html and 'skin-preview-bar' not in html and 'data-skin-pick="editorial"' not in html)
_tl_a = html.index('<div class="title-line">')
_tl_b = html.index('<header class="top" id="topBar">')
_tl = html[_tl_a:_tl_b]
check("skin: .title-line 에 팔레트 아이콘 버튼 #skinBtn(.icon-btn) — 다녀온 기록·알림 아이콘 바로 뒤, 시트 제어",
      'id="openStamps"' in _tl and 'id="openAlert"' in _tl and 'id="skinBtn"' in _tl
      and _tl.index('id="openStamps"') < _tl.index('id="openAlert"') < _tl.index('id="skinBtn"')
      and 'class="icon-btn" id="skinBtn"' in _tl and 'aria-label="스킨 바꾸기"' in _tl
      and 'aria-controls="skinOverlay"' in _tl and _tl.index('id="skinBtn"') < _tl.index('</div>'))
_ov_a = html.index('<div class="overlay" id="skinOverlay"')
_ov_b = html.index('</div>\n</div>', _ov_a) + len('</div>\n</div>')
_ov = html[_ov_a:_ov_b]
check("skin: #skinOverlay 는 기존 오버레이 패턴(.overlay > .sheet · grab · sheet-head · sheet-close #skinClose) 그대로",
      'class="overlay" id="skinOverlay" aria-hidden="true"' in _ov and 'class="sheet skin-sheet"' in _ov
      and 'role="dialog" aria-modal="true" aria-labelledby="skinTitle"' in _ov and 'class="grab"' in _ov
      and 'id="skinClose"' in _ov and 'id="skinTitle">스킨</h2>' in _ov)
check("skin: #skinOverlay 4장 카드가 2×2 그리드 — 다크 · 핑크 · 페이퍼 · 원본 순서, 각 카드에 색 미리보기(.skin-prev) + 이름 + 체크",
      _ov.count('class="skin-card" data-skin-pick=') == 4
      and _ov.count('class="skin-prev sp-') == 4 and _ov.count('class="skin-check"') == 4
      and all(x in _ov for x in ['data-skin-pick="dark"', 'data-skin-pick="pink"', 'data-skin-pick="paper"', 'data-skin-pick="orig"',
                                 '>다크<', '>핑크<', '>페이퍼<', '>원본<', 'sp-dark', 'sp-pink', 'sp-paper', 'sp-orig'])
      and _ov.index('data-skin-pick="dark"') < _ov.index('data-skin-pick="pink"') < _ov.index('data-skin-pick="paper"') < _ov.index('data-skin-pick="orig"')
      and 'data-skin-pick="sky"' not in html and '스카이' not in _ov)
check("skin CSS: 선택 시트 — 2열 그리드(grid-template-columns: 1fr 1fr), 카드 선택 표시(aria-pressed=true → 체크 표시 + --key 링)",
      '.skin-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px;' in html
      and '.skin-card[aria-pressed="true"] { box-shadow: inset 0 0 0 2px var(--key); }' in html
      and '.skin-card[aria-pressed="true"] .skin-check { display: grid; }' in html
      and '.skin-prev.sp-dark {' in html and '.skin-prev.sp-pink {' in html and '.skin-prev.sp-paper {' in html and '.skin-prev.sp-orig {' in html)
_skin_a = html.index('/* ---------- 스킨 선택 시트 (팔레트 아이콘 #skinBtn → #skinOverlay) ---------- */')
_skin_b = html.index('</style>')
_skin_css = html[_skin_a:_skin_b]
check("skin CSS: 스킨별 규칙은 모두 html[data-skin=...] 로만 스코프(4종) — sky 없음, editorial 스킨 블록 없음",
      all(('html[data-skin="%s"]' % k) in _skin_css for k in ['dark', 'pink', 'paper', 'orig'])
      and _skin_css.count('html[data-skin') >= 80 and 'html[data-skin="sky"]' not in html and 'html[data-skin="editorial"]' not in html)
_dark_css = _skin_css[_skin_css.index('/* ---------- 다크 (dark)'):_skin_css.index('/* ---------- 핑크 (pink)')]
check("skin CSS dark(기본): OS 라이트에서도 강제 다크 — #0D0E12 지면 · #171920 카드 · rgb(255 255 255 / .08) 테두리 · 0 4px 16px rgb(0 0 0 / .32) · --text #F5F6F8 --quiet #B8BCC8 --faint #8F95A3 --fill .08 --key #FB7185 --on-key #0D0E12 · 활성 칩 로즈 글로우",
      'html[data-skin="dark"] {\n    color-scheme: dark;\n    --ground: #0D0E12;' in _dark_css
      and '--card: #171920;' in _dark_css and '--fill: rgb(255 255 255 / .08);' in _dark_css
      and '--text: #F5F6F8;' in _dark_css and '--quiet: #B8BCC8;' in _dark_css and '--faint: #8F95A3;' in _dark_css
      and '--key: #FB7185;' in _dark_css and '--on-key: #0D0E12;' in _dark_css
      and 'border: 1px solid rgb(255 255 255 / .08); box-shadow: 0 4px 16px rgb(0 0 0 / .32);' in _dark_css
      and 'box-shadow: 0 0 0 1px rgb(251 113 133 / .50), 0 0 14px rgb(251 113 133 / .42);' in _dark_css
      and 'html[data-skin="dark"] .thumb-cat' in _dark_css and '@media' not in _dark_css)
_pink_css = _skin_css[_skin_css.index('/* ---------- 핑크 (pink)'):_skin_css.index('/* ---------- 페이퍼 (paper)')]
check("skin CSS pink(과감한 로즈 팝): #FBD8E5 지면 · 헤더 #FBD8E5/95% + #F472B6 아래 강조선 · 흰 카드 1.5px #F472B6 테두리 · 0 4px 16px rgb(225 29 72 / .14) · 20px · 핫로즈 #E11D48/흰 글자 · 검색 #FFF5F8 + #F472B6 · 로즈→핑크 그라데이션 프로모와 흰 알약 버튼",
      'html[data-skin="pink"] {\n    color-scheme: light;\n    --ground: #FBD8E5;' in _pink_css
      and '--card: #FFFFFF;' in _pink_css and '--key: #E11D48;' in _pink_css and '--on-key: #FFFFFF;' in _pink_css
      and 'border-bottom: 2px solid #F472B6;' in _pink_css
      and 'background: #FFF5F8; border: 1.5px solid #F472B6; border-radius: 999px;' in _pink_css
      and 'background: #FFFFFF; border: 1.5px solid #F472B6; border-radius: 20px; box-shadow: 0 4px 16px rgb(225 29 72 / .14);' in _pink_css
      and 'background: linear-gradient(135deg, #BE123C 0%, #E11D48 100%);' in _pink_css
      and 'html[data-skin="pink"] .promo-btn { background: #FFFFFF; color: #BE123C;' in _pink_css
      and '@media' not in _pink_css)
_paper_css = _skin_css[_skin_css.index('/* ---------- 페이퍼 (paper)'):_skin_css.index('/* ---------- 원본 (orig)')]
check("skin CSS paper(과감한 레트로 인쇄): #EFE2C8 지면 · 헤더 #EFE2C8/96% + 2px #1C1917 아래 바 · #FFFDF7 카드 2px #1C1917 테두리 · 4px 각진 모서리 · 3px 3px 0 #1C1917 오프셋 그림자 · 테라코타 #C2410C NEW·활성 칩·프로모와 잉크 #1C1917 버튼",
      'html[data-skin="paper"] {\n    color-scheme: light;\n    --ground: #EFE2C8;' in _paper_css
      and '--card: #FFFDF7;' in _paper_css and '--key: #1C1917;' in _paper_css and '--on-key: #FFFDF7;' in _paper_css
      and 'border-bottom: 2px solid #1C1917;' in _paper_css
      and 'background: #FFFDF7; border: 2px solid #1C1917; border-radius: 4px; box-shadow: 3px 3px 0 #1C1917;' in _paper_css
      and 'html[data-skin="paper"] .badge.new { background: #C2410C; color: #FFFDF7;' in _paper_css
      and 'background: #C2410C; color: #FFFDF7; border: 2px solid #1C1917; border-radius: 4px; box-shadow: 3px 3px 0 #1C1917;' in _paper_css
      and 'background: #1C1917; color: #FFFDF7; border: 2px solid #1C1917; border-radius: 4px; font-weight: 800;' in _paper_css
      and '@media' not in _paper_css)
_orig_css = _skin_css[_skin_css.index('/* ---------- 원본 (orig)'):]
check("skin CSS orig(원본): 처음 기본 모습 그대로 — #F6F7F9 지면 · #FFFFFF 카드 · #111214 --key · OS 다크에서도 라이트 유지(color-scheme: light)",
      'html[data-skin="orig"] {\n    color-scheme: light;\n    --ground: #F6F7F9;' in _orig_css
      and '--card: #FFFFFF;' in _orig_css and '--key: #111214;' in _orig_css and '--on-key: #FFFFFF;' in _orig_css
      and '--fill: #F3F4F6;' in _orig_css and 'html[data-skin="orig"] .thumb-cat' in _orig_css)
check("skin CSS: 스킨 시트의 지도·상세 시트·필터 드로어·약관 시트까지 4종 모두 커버(맵·시트·드로어 규칙이 각 스킨 블록에 존재)",
      all(x in _dark_css for x in ['.sheet', '.map-surface', '.filter-drawer'])
      and all(x in _pink_css for x in ['.sheet', '.map-surface', '.filter-drawer', '.mp-detail'])
      and all(x in _paper_css for x in ['.sheet', '.map-surface', '.filter-drawer', '.mp-detail'])
      and 'html[data-skin="orig"] .sheet' not in html)
check("skin JS: 오버레이 뒤 배경 탭으로 닫기 + 닫기 버튼 + 카드 선택 처리(저장·주소 정리) — 웹·미니앱 공통",
      "e.target.id === 'skinOverlay'" in html and "closest('#skinBtn')" in html and "closest('#skinClose')" in html
      and "closest('[data-skin-pick]')" in html and "window.EvSkin.set(pickedSkin, { save: true, cleanUrl: true })" in html)
check("skin JS: 지도 타일도 스킨 밝기를 따른다 — dark→다크 타일, pink·paper·orig→라이트 타일, __onSkinChange 로 즉시 교체",
      'function skinDark()' in html and "s === 'dark') return true;" in html and "s === 'pink' || s === 'paper' || s === 'orig'" in html
      and 'window.__onSkinChange' in html and "function mapTileKind() { return themeIsDark() ? 'esri-dark' : 'osm'; }" in html)

SKIN_STUB = r"""
var __skin = { url: null, rootAttrs: {}, metas: [], onChange: [] };
var __store = {};
var localStorage = {
  getItem: function (k) { return Object.prototype.hasOwnProperty.call(__store, k) ? __store[k] : null; },
  setItem: function (k, v) { __store[k] = String(v); },
  removeItem: function (k) { delete __store[k]; }
};
function __mkMeta(media, content) {
  return { a: { media: media, content: content }, getAttribute: function (k) { return this.a[k] === undefined ? null : this.a[k]; }, setAttribute: function (k, v) { this.a[k] = String(v); } };
}
var __metas = [__mkMeta('(prefers-color-scheme: light)', '#F6F7F9'), __mkMeta('(prefers-color-scheme: dark)', '#101114')];
var __cards = ['dark', 'pink', 'paper', 'orig'].map(function (k) {
  return { a: { 'data-skin-pick': k, 'aria-pressed': 'false' }, getAttribute: function (n) { return this.a[n] === undefined ? null : this.a[n]; }, setAttribute: function (n, v) { this.a[n] = String(v); } };
});
var document = {
  readyState: 'complete',
  documentElement: { getAttribute: function (k) { return __skin.rootAttrs[k] === undefined ? null : __skin.rootAttrs[k]; }, setAttribute: function (k, v) { __skin.rootAttrs[k] = String(v); } },
  getElementById: function () { return null; },
  querySelectorAll: function (sel) {
    if (sel === 'meta[name="theme-color"]') return __metas;
    if (sel === '[data-skin-pick]') return __cards;
    return [];
  },
  addEventListener: function () {}
};
var window = {
  location: { search: '', pathname: '/events-now/', hash: '' },
  history: { replaceState: function (a, b, url) { __skin.url = url; } },
  __onSkinChange: function (s) { __skin.onChange.push(s); }
};
"""


def run_skin(search, saved=None, after=""):
    c = quickjs.Context()
    c.eval(SKIN_STUB)
    if saved is not None:
        c.eval("__store['ev.skin'] = " + json.dumps(saved) + ";")
    c.eval("window.location.search = " + json.dumps(search) + ";")
    c.eval(_skin_js)
    if after:
        c.eval(after)
    return json.loads(c.eval("JSON.stringify({ skin: __skin.rootAttrs['data-skin'] === undefined ? null : __skin.rootAttrs['data-skin'], metas: __metas.map(function(m){return m.a.content;}), pressed: __cards.map(function(b){return b.a['aria-pressed'];}), saved: Object.prototype.hasOwnProperty.call(__store, 'ev.skin') ? __store['ev.skin'] : null, url: __skin.url, onChange: __skin.onChange, api: !!window.EvSkin })"))


_r0 = run_skin("")
_r1 = run_skin("?event=tour-4144229")
check("skin JS: 주소에 ?skin= 없고 저장값도 없으면 기본은 dark — data-skin=dark · 테마색 #0D0E12 둘 다 · 다크 카드 활성 · 저장은 하지 않음",
      _r0["skin"] == "dark" and _r0["metas"] == ['#0D0E12', '#0D0E12'] and _r0["pressed"] == ['true', 'false', 'false', 'false']
      and _r0["saved"] is None and _r0["url"] is None and _r0["api"] is True and _r1["skin"] == "dark" and _r1["saved"] is None, (_r0, _r1))
_r2 = run_skin("", saved="pink")
check("skin JS: 저장값(localStorage ev.skin=pink)이 있으면 ?skin= 없이도 핑크 — data-skin=pink · 테마색 #FBD8E5 · 핑크 카드 활성",
      _r2["skin"] == "pink" and _r2["metas"] == ['#FBD8E5', '#FBD8E5'] and _r2["pressed"] == ['false', 'true', 'false', 'false'] and _r2["saved"] == "pink", _r2)
_r3 = run_skin("?skin=pink", saved="orig")
check("skin JS: ?skin=pink 는 저장값(orig)을 이번 방문만 덮어쓴다 — 저장값은 그대로 orig, data-skin=pink",
      _r3["skin"] == "pink" and _r3["saved"] == "orig" and _r3["metas"] == ['#FBD8E5', '#FBD8E5'], _r3)
_r4 = run_skin("?skin=paper")
_r5 = run_skin("?skin=orig")
check("skin JS: ?skin=paper → paper(data-skin paper · 테마색 #EFE2C8 · 페이퍼 카드 활성) · ?skin=orig → orig(테마색 #F6F7F9 · 원본 카드 활성)",
      _r4["skin"] == "paper" and _r4["metas"] == ['#EFE2C8', '#EFE2C8'] and _r4["pressed"] == ['false', 'false', 'true', 'false']
      and _r5["skin"] == "orig" and _r5["metas"] == ['#F6F7F9', '#F6F7F9'] and _r5["pressed"] == ['false', 'false', 'false', 'true'], (_r4, _r5))
_r6 = run_skin("?skin=default")
_r7 = run_skin("?skin=")
_r8 = run_skin("?skin=editorial", saved="pink")
check("skin JS: ?skin=default · 빈 ?skin= → orig, 옛 ?skin=editorial → paper (저장값보다 주소가 우선)",
      _r6["skin"] == "orig" and _r6["pressed"] == ['false', 'false', 'false', 'true']
      and _r7["skin"] == "orig" and _r8["skin"] == "paper" and _r8["metas"] == ['#EFE2C8', '#EFE2C8'], (_r6, _r7, _r8))
_r9 = run_skin("?skin=PINK")
_r10 = run_skin("?skin=nope")
_r11 = run_skin("?skin=nope", saved="paper")
check("skin JS: 대소문자 무시(PINK→pink) · 모르는 값(nope)은 무시하고 저장값/기본으로(저장 없으면 dark, paper 저장이면 paper)",
      _r9["skin"] == "pink" and _r10["skin"] == "dark" and _r10["metas"] == ['#0D0E12', '#0D0E12'] and _r11["skin"] == "paper", (_r9, _r10, _r11))
_r12 = run_skin("?skin=editorial", saved="nope")
_r13 = run_skin("", saved="editorial")
check("skin JS: 옛 저장값 editorial→paper · 알 수 없는 저장값 nope→무시하고 dark",
      _r12["skin"] == "paper" and _r13["skin"] == "paper", (_r12, _r13))
_r14 = run_skin("?event=abc&skin=pink&platform=toss", after="window.EvSkin.set('paper', { save: true, cleanUrl: true });")
check("skin JS: 카드 선택 EvSkin.set('paper') → data-skin 교체 · localStorage ev.skin=paper 저장 · 주소에서 ?skin= 만 지우고 ?event·?platform 보존 · __onSkinChange 호출",
      _r14["skin"] == "paper" and _r14["saved"] == "paper" and _r14["url"] == "/events-now/?event=abc&platform=toss"
      and _r14["pressed"] == ['false', 'false', 'true', 'false'] and _r14["metas"] == ['#EFE2C8', '#EFE2C8']
      and _r14["onChange"] == ['paper'], _r14)
_r15 = run_skin("?skin=pink", after="window.EvSkin.set('orig', { save: true, cleanUrl: true });")
_r16 = run_skin("", saved="orig", after="window.EvSkin.set('sky');")
check("skin JS: 카드에서 원본(orig) 선택 → data-skin=orig · ev.skin=orig 저장 · 주소 ?skin= 제거 · 없는 스킨(sky)은 dark 로 되돌림",
      _r15["skin"] == "orig" and _r15["saved"] == "orig" and _r15["url"] == "/events-now/" and _r15["pressed"] == ['false', 'false', 'false', 'true']
      and _r16["skin"] == "dark" and _r16["saved"] == "dark", (_r15, _r16))

# ================================================================== 결과
fails = [c for c in checks if not c[1]]
print("checks:", len(checks), "passed:", len(checks) - len(fails), "failed:", len(fails))
if fails:
    for n, _, det in fails:
        print("  FAIL:", n, det)
    sys.exit(1)
print("OK — 지금 행사 웹 버전 검증 통과")

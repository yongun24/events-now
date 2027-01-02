#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""지금 행사 — Google News RSS 후보 기사 '무인 자동 검증' 파이프라인 (무료 Gemini API)

docs/popup_candidates.json 의 새 후보(popup · fanmeeting · star_event)에 대해
  1) Google News 리다이렉트 링크 → 언론사 원문 URL 로 해석 (batchexecute Fbv4je)
  2) 원문 기사 본문 발췌 (실패 시 제목·언론사·발행일만)
  3) Gemini REST API (generateContent, responseSchema JSON) 로 엄격 판정
  4) '지어내기 0%' 강제 안전 게이트 통과분만 docs/auto_rss_events.json 에 저장
  5) venue + region 으로 좌표 보강 (내장 사전 → Nominatim 1초 간격·캐시 → 지역 중심)

비용·멱등성
- docs/auto_rss_cache.json 에 link 기준 성공/탈락 판정을 기록해 이미 본 기사는 다시 부르지 않는다.
- 새 후보는 1회 최대 15건(--limit)만 처리한다. (무료 티어 RPM 보호)
- 기사는 articleCount 높은 순 → 최신순.

안전 규칙
- GEMINI_API_KEY 는 환경변수로만 읽고 절대 출력·로그·파일에 쓰지 않는다.
- 키가 없으면 조용히 경고만 하고 exit 0 — 본 docs/events.json 갱신을 절대 막지 않는다.
- HTTP User-Agent 에 'Pickle' 을 쓰지 않는다.
  · 기사 원문·Google News 조회: 일반 브라우저 UA
  · Nominatim: EventsNowGeocoder/1.0

옵션
  --limit N        이번 실행에서 새로 검증할 최대 후보 수 (기본 20)
  --merge-events   검증 결과(docs/auto_rss_events.json)를 docs/events.json 에 바로 병합
  --reverify       기존 통과 항목을 새 프롬프트로 다시 검증
  --requeue-rejected [KIND ...]  탈락 캐시 항목을 후보로 되살려 다시 검증(기본 star_event·fanmeeting)
  --prefer-star    스타(팬미팅·공식 홍보 일정) 후보를 먼저, 최신 기사 순으로 고른다
"""

import argparse
import hashlib
import html as html_mod
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
BASE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.join(BASE, "docs")
CANDIDATES_PATH = os.environ.get("POPUP_CANDIDATES_OUT") or os.path.join(DOCS, "popup_candidates.json")
AUTO_EVENTS_PATH = os.environ.get("AUTO_RSS_EVENTS_OUT") or os.path.join(DOCS, "auto_rss_events.json")
CACHE_PATH = os.environ.get("AUTO_RSS_CACHE_PATH") or os.path.join(DOCS, "auto_rss_cache.json")
EVENTS_PATH = os.environ.get("EVENTS_JSON") or os.path.join(DOCS, "events.json")

AUTO_SOURCE = "뉴스 검증(자동)"
CANDIDATE_KINDS = ("popup", "fanmeeting", "star_event")   # expo(aT센터 박람회)는 이 검증기의 대상이 아니다
KIND_LABEL = {"popup": "팝업스토어 후보", "fanmeeting": "팬미팅 후보", "star_event": "공식 홍보 일정 후보"}

# 기사 원문·Google News 조회용 UA — 일반 브라우저 UA (Pickle 금지)
READER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)
GEO_UA = "EventsNowGeocoder/1.0"
TIMEOUT_NEWS = 25
TIMEOUT_ARTICLE = 20
TIMEOUT_GEMINI = 90
TIMEOUT_GEO = 20

MAX_NEW_PER_RUN = 20          # 무료 티어 보호 — 1회 최대 처리 건수 (스타 쿼리 확장으로 15 → 20)
MAX_BODY_CHARS = 3500         # 프롬프트에 넣는 본문 발췌 길이
SLEEP_BETWEEN_CALLS = 1.2     # Gemini 호출 간 간격(초)
NOMINATIM_INTERVAL = 1.1      # Nominatim 호출 간 최소 간격(초)

# 무료 티어에서 작동하는 flash 계열을 순서대로 자동 확인한다.
# (GEMINI_MODEL 환경변수가 있으면 그것부터, 캐시에 성공 모델이 있으면 그것부터 시도)
MODEL_FALLBACKS = [
    "gemini-2.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-flash-lite-latest",
    "gemini-2.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-flash-latest",
]

ALLOWED_CATEGORIES = ("팝업", "스타")
STAR_GENRES = ("팬미팅", "팬콘", "하이터치", "무대인사", "GV", "시사회",
               "팬사인회", "쇼케이스", "포토월", "제작발표회", "북토크", "토크쇼")
ALLOWED_GENRES = ("팝업스토어",) + STAR_GENRES
ALLOWED_CONFIDENCE = ("high", "medium", "low")

# ------------------------------------------------------------------ 지역
REGION_ALIASES = {
    "서울특별시": "서울", "서울시": "서울", "서울": "서울",
    "경기도": "경기", "경기": "경기",
    "인천광역시": "인천", "인천시": "인천", "인천": "인천",
    "부산광역시": "부산", "부산시": "부산", "부산": "부산",
    "대구광역시": "대구", "대구시": "대구", "대구": "대구",
    "대전광역시": "대전", "대전시": "대전", "대전": "대전",
    "광주광역시": "광주", "광주시": "광주", "광주": "광주",
    "울산광역시": "울산", "울산시": "울산", "울산": "울산",
    "세종특별자치시": "세종", "세종시": "세종", "세종": "세종",
    "강원특별자치도": "강원", "강원도": "강원", "강원": "강원",
    "충청북도": "충북", "충북": "충북",
    "충청남도": "충남", "충남": "충남",
    "전북특별자치도": "전북", "전라북도": "전북", "전북": "전북",
    "전라남도": "전남", "전남": "전남",
    "경상북도": "경북", "경북": "경북",
    "경상남도": "경남", "경남": "경남",
    "제주특별자치도": "제주", "제주도": "제주", "제주": "제주",
}
REGIONS = ("서울", "경기", "인천", "부산", "대구", "대전", "광주", "울산", "세종",
           "강원", "충북", "충남", "전북", "전남", "경북", "경남", "제주")
# 시·도 중심 좌표 (Nominatim 실패 시 최후 폴백)
REGION_CENTER = {
    "서울": (37.5665, 126.9780), "경기": (37.2636, 127.0286), "인천": (37.4560, 126.7052),
    "부산": (35.1796, 129.0756), "대구": (35.8714, 128.6014), "대전": (36.3504, 127.3845),
    "광주": (35.1595, 126.8526), "울산": (35.5384, 129.3114), "세종": (36.4800, 127.2890),
    "강원": (37.8813, 127.7300), "충북": (36.6424, 127.4890), "충남": (36.6500, 126.6700),
    "전북": (35.8200, 127.1500), "전남": (34.9904, 126.4817), "경북": (36.5684, 128.7294),
    "경남": (35.2280, 128.6811), "제주": (33.4996, 126.5312),
}

# ------------------------------------------------------------------ 내장 주요 장소 사전
# (키워드들, 표시 이름, 위도, 경도, 주소) — 2027-01 Nominatim(EventsNowGeocoder/1.0)으로 확인한 좌표
VENUE_DICT = [
    (("더현대 대구", "더현대대구"), "더현대 대구", 35.866678, 128.590601, "대구광역시 중구 달구벌대로 2077"),
    (("현대백화점 판교점", "현대백화점판교점", "판교점"), "현대백화점 판교점", 37.392800, 127.111991,
     "경기도 성남시 분당구 판교역로146번길 20"),
    (("더현대 서울", "더현대서울", "더 현대 서울", "더현대"), "더현대 서울", 37.525964, 126.928418,
     "서울특별시 영등포구 여의대로 108"),
    (("롯데월드몰",), "롯데월드몰", 37.513742, 127.104247, "서울특별시 송파구 올림픽로 300"),
    (("롯데월드타워",), "롯데월드타워", 37.512554, 127.102679, "서울특별시 송파구 올림픽로 300"),
    (("롯데에비뉴엘", "에비뉴엘"), "롯데 에비뉴엘 잠실", 37.512938, 127.101529, "서울특별시 송파구 올림픽로 300"),
    (("롯데백화점 잠실", "롯데백화점잠실", "롯데 잠실"), "롯데백화점 잠실점", 37.512092, 127.099419,
     "서울특별시 송파구 올림픽로 240"),
    (("잠실종합운동장", "잠실주경기장", "잠실올림픽주경기장"), "잠실종합운동장", 37.515026, 127.073725,
     "서울특별시 송파구 올림픽로 25"),
    (("잠실",), "잠실", 37.5133, 127.1001, "서울특별시 송파구 잠실동"),
    (("코엑스", "coex"), "코엑스", 37.511873, 127.059111, "서울특별시 강남구 영동대로 513"),
    (("현대백화점 무역센터", "무역센터점"), "현대백화점 무역센터점", 37.508494, 127.059560,
     "서울특별시 강남구 테헤란로 517"),
    (("용산 아이파크몰", "아이파크몰", "아이파크 몰"), "용산 아이파크몰", 37.529657, 126.963711,
     "서울특별시 용산구 한강대로23길 55"),
    (("원그로브",), "원그로브", 37.561293, 126.825903, "서울특별시 강서구 공항대로 165"),
    (("성수동", "성수"), "성수", 37.5446, 127.0556, "서울특별시 성동구 성수동"),
    (("서울숲",), "서울숲", 37.543592, 127.044740, "서울특별시 성동구 뚝섬로 273"),
    (("고척스카이돔", "고척 돔", "고척스카이"), "고척스카이돔", 37.498194, 126.867073,
     "서울특별시 구로구 경인로 430"),
    (("동대문디자인플라자", "ddp"), "동대문디자인플라자(DDP)", 37.567069, 127.009899,
     "서울특별시 중구 을지로 281"),
    (("올림픽체조경기장", "kspo돔", "kspo 돔", "올림픽공원"), "올림픽공원", 37.519224, 127.127470,
     "서울특별시 송파구 올림픽로 424"),
    (("예술의전당",), "예술의전당", 37.480645, 127.013560, "서울특별시 서초구 남부순환로 2406"),
    (("서울월드컵경기장", "상암월드컵", "월드컵경기장"), "서울월드컵경기장", 37.568302, 126.897248,
     "서울특별시 마포구 월드컵로 240"),
    (("킨텍스", "kintex"), "킨텍스", 37.665214, 126.748326, "경기도 고양시 일산서구 킨텍스로 217-60"),
    (("벡스코", "bexco"), "벡스코", 35.171571, 129.136097, "부산광역시 해운대구 APEC로 55"),
    (("송도컨벤시아", "컨벤시아"), "송도컨벤시아", 37.388776, 126.646738, "인천광역시 연수구 센트럴로 123"),
    (("홍대입구", "홍대"), "홍대입구", 37.557275, 126.923820, "서울특별시 마포구 양화로 160"),
    (("명동",), "명동", 37.561313, 126.985086, "서울특별시 중구 명동"),
    (("타임스퀘어",), "타임스퀘어", 37.517209, 126.904037, "서울특별시 영등포구 영중로 15"),
    (("인스파이어 아레나", "인스파이어"), "인스파이어 아레나", 37.466781, 126.390642,
     "인천광역시 중구 공항문화로 127"),
    (("블루스퀘어",), "블루스퀘어", 37.540904, 127.002581, "서울특별시 용산구 이태원로 294"),
    (("예스24 라이브홀", "yes24 라이브홀", "yes24라이브홀"), "예스24 라이브홀", 37.545752, 127.107998,
     "서울특별시 광진구 구천면로 20"),
    (("장충체육관",), "장충체육관", 37.559047, 127.005802, "서울특별시 중구 동호로 241"),
    (("롯데시네마 광복",), "롯데시네마 광복(부산 중구)", 35.097300, 129.036370, "부산광역시 중구 중앙대로 2"),
    (("롯데시네마 노원",), "롯데시네마 노원", 37.655006, 127.061060, "서울특별시 노원구 동일로"),
    # 2027-01-02 스타 확장 — 다중 극장 무대인사의 대표 극장(스타필드 고양, Nominatim 확인)
    (("메가박스 고양스타필드", "고양스타필드", "스타필드 고양"), "메가박스 고양스타필드(스타필드 고양)",
     37.647158, 126.894881, "경기도 고양시 덕양구 고양대로 1955"),
    (("스타필드 하남",), "스타필드 하남", 37.545445, 127.224057, "경기도 하남시 미사대로 750"),
    (("at센터", "aT센터"), "aT센터", 37.468370, 127.039053, "서울특별시 서초구 강남대로 517"),
    (("세종대학교 대양홀", "세종대학교", "대양홀"), "세종대학교 대양홀", 37.550848, 127.074607,
     "서울특별시 광진구 능동로 209"),
    (("건대입구", "커먼그라운드", "건대"), "건대입구", 37.5404, 127.0694, "서울특별시 광진구 아차산로 243"),
    (("강남역", "강남"), "강남역", 37.4979, 127.0276, "서울특별시 강남구 강남대로 396"),
    # 2027-01-02 보완 — 서울시청 기본 좌표로 떨어지던 장소 3곳 (좌표·주소 확인: Nominatim·OSM·TourAPI)
    (("아트하우스 모모", "아트하우스모모"), "아트하우스 모모", 37.561210, 126.946586,
     "서울특별시 서대문구 이화여대길 52 (이화캠퍼스복합단지 ECC 지하)"),
    (("성암아트홀", "성암아트센터", "gb성암아트홀"), "성암아트홀", 37.511053, 127.043021,
     "서울특별시 강남구 선릉로111길 6 (성암아트센터 3층)"),
    (("노바포탈", "노바 포탈", "nova portal"), "노바포탈", 37.544027, 127.056611,
     "서울특별시 성동구 아차산로 116"),
]

# venue 가 이 값뿐이면 '구체적 장소'가 아니다 (지어내기 방지 게이트)
VAGUE_VENUE_WORDS = {
    "", "서울", "서울시", "서울특별시", "경기", "경기도", "인천", "인천시", "인천광역시",
    "부산", "부산시", "부산광역시", "대구", "대구시", "대구광역시", "대전", "대전시", "대전광역시",
    "광주", "광주시", "광주광역시", "울산", "울산시", "울산광역시", "세종", "세종시", "세종특별자치시",
    "강원", "강원도", "강원특별자치도", "충북", "충청북도", "충남", "충청남도", "전북", "전라북도",
    "전북특별자치도", "전남", "전라남도", "경북", "경상북도", "경남", "경상남도", "제주", "제주도",
    "제주특별자치도", "국내", "전국", "한국", "기타", "미정", "온라인", "해외", "추후공지", "추후 공지",
    "tbd", "미정.", "장소 미정", "장소미정", "온라인 진행", "비대면", "온라인전시", "온라인 전시",
}
VAGUE_VENUE_SUBSTRINGS = ("미정", "온라인", "해외", "추후 공지", "추후공지", "tbd")


# ------------------------------------------------------------------ 공통 유틸
def now_kst():
    return datetime.now(KST)


def today_kst():
    return now_kst().strftime("%Y-%m-%d")


def iso_now():
    return now_kst().isoformat(timespec="seconds")


def nfc(s):
    return unicodedata.normalize("NFC", str(s or ""))


def norm_key(s):
    """비교용 정규화 — NFC, 소문자, 공백·문장부호 제거."""
    return re.sub(r"[^0-9a-z가-힣]+", "", nfc(s).lower())


def tight(s):
    return re.sub(r"[\s\(\)\[\]·,~\-–—/]+", "", nfc(s).lower())


def link_key(link):
    """캐시 키 — Google News 링크의 추적 파라미터(?oc=)를 뗀 고정 주소."""
    return (str(link or "").split("?oc=")[0]).rstrip("/")


def sha1_10(s):
    return hashlib.sha1(s.encode("utf-8")).hexdigest()[:10]


def valid_date(s):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(s or "")):
        return False
    try:
        datetime.strptime(s, "%Y-%m-%d")
        return True
    except ValueError:
        return False


def clean_ws(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def clean_event_title(s):
    t = clean_ws(s)
    t = re.sub(r"^[\[\(]?(?:단독|속보|포토|영상|종합|인터뷰|현장|기획)[\]\)]?\s*", "", t)
    t = t.strip(" \"'“”‘’「」『』")
    t = re.sub(r"\.{2,}|…+", "", t).strip()
    t = re.sub(r"^(?:\[[^\]]{1,20}\]\s*)+", "", t).strip()
    # 작은따옴표·큰따옴표가 제목 안에 남으면(“'리틀 플래닛”처럼 한쪽만 지워진 경우 포함) 지우고 공백을 정리한다
    t = re.sub(r"[\"'“”‘’「」『』]", " ", t)
    return clean_ws(t)


# ------------------------------------------------------------------ 캐시
def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return default


def load_cache():
    c = load_json(CACHE_PATH, {})
    if not isinstance(c, dict):
        c = {}
    c.setdefault("version", 1)
    c.setdefault("model", None)
    c.setdefault("items", {})
    c.setdefault("geo", {})
    if not isinstance(c["items"], dict):
        c["items"] = {}
    if not isinstance(c["geo"], dict):
        c["geo"] = {}
    return c


def save_json_atomic(path, payload, indent=2):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=indent)
        f.write("\n")
    os.replace(tmp, path)


# ------------------------------------------------------------------ 1) Google News 링크 → 원문 URL
def resolve_article_url(link, timeout=TIMEOUT_NEWS):
    """Google News RSS 리다이렉트 링크를 언론사 원문 URL 로 바꾼다. 실패하면 None."""
    link = str(link or "")
    if "/articles/" not in link:
        # 이미 일반 언론사 URL 이면 그대로
        return link if link.startswith("http") and "news.google." not in link else None
    aid = link.split("/articles/", 1)[1].split("?")[0].split("/")[0]
    try:
        url = "https://news.google.com/rss/articles/%s?hl=ko&gl=KR&ceid=KR:ko" % aid
        req = urllib.request.Request(url, headers={"User-Agent": READER_UA, "Accept-Language": "ko-KR,ko;q=0.9"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            page = r.read().decode("utf-8", "replace")
        m_sg = re.search(r'data-n-a-sg="([^"]+)"', page)
        m_ts = re.search(r'data-n-a-ts="([^"]+)"', page)
        if not (m_sg and m_ts):
            return None
        sg, ts = m_sg.group(1), m_ts.group(1)
        payload = [
            "garturlreq",
            [["X", "X", ["X", "X"], None, None, 1, 1, "US:en", None, 1, None, None, None, None, None, 0, 1],
             "X", "X", 1, [1, 1, 1], 1, 1, None, 0, 0, None, 0],
            aid, int(ts), sg,
        ]
        freq = [[["Fbv4je", json.dumps(payload, separators=(",", ":"))]]]
        form = urllib.parse.urlencode({"f.req": json.dumps(freq, separators=(",", ":"))}).encode("utf-8")
        req2 = urllib.request.Request(
            "https://news.google.com/_/DotsSplashUi/data/batchexecute", data=form,
            headers={"User-Agent": READER_UA, "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
                     "Accept-Language": "ko-KR,ko;q=0.9"},
        )
        with urllib.request.urlopen(req2, timeout=timeout) as r2:
            txt = r2.read().decode("utf-8", "replace")
        for line in txt.split("\n"):
            if "wrb.fr" not in line:
                continue
            try:
                arr = json.loads(line)
                inner = json.loads(arr[0][2])
            except Exception:  # noqa: BLE001
                continue
            if isinstance(inner, list) and len(inner) >= 2 and inner[0] == "garturlres" and inner[1]:
                return str(inner[1])
    except Exception as e:  # noqa: BLE001
        print("    [warn] 원문 URL 해석 실패: %s" % e)
    return None


# ------------------------------------------------------------------ 2) 기사 본문 발췌
_STRIP_BLOCKS = re.compile(
    r"<(script|style|noscript|iframe|svg|template|header|footer|nav|aside|form|select)\b[^>]*>.*?</\1\s*>",
    re.I | re.S,
)
_P_RE = re.compile(r"<p\b[^>]*>(.*?)</p\s*>", re.I | re.S)
_TAG_RE = re.compile(r"<[^>]+>")
_META_CHARSET = re.compile(rb'charset=["\']?\s*([a-zA-Z0-9_\-]+)', re.I)


def _decode_html(raw, content_type=""):
    charset = ""
    m = re.search(r"charset=([a-zA-Z0-9_\-]+)", content_type or "", re.I)
    if m:
        charset = m.group(1)
    if not charset:
        m = _META_CHARSET.search(raw[:4096])
        if m:
            charset = m.group(1).decode("ascii", "ignore")
    for enc in (charset, "utf-8", "cp949", "euc-kr"):
        if not enc:
            continue
        try:
            return raw.decode(enc)
        except Exception:  # noqa: BLE001
            continue
    return raw.decode("utf-8", "replace")


def _strip_tags_to_text(fragment):
    t = _TAG_RE.sub(" ", fragment)
    t = html_mod.unescape(t)
    return clean_ws(t)


_META_TAG_RE = re.compile(r"<meta\b[^>]*>", re.I)
_META_ATTR_RE = re.compile(r"([a-zA-Z:_-]+)\s*=\s*(?:\"([^\"]*)\"|'([^']*)')")
_IMG_BAD_WORDS = ("logo", "favicon", "noimage", "no_image", "no-img", "default", "blank", "og_default",
                  "sns_default", "common_img", "common/img", "icon_")


def extract_og_image(page):
    """기사 HTML 의 og:image(또는 twitter:image) 중 https:// 로 시작하는 대표 사진 URL 하나.
    언론사 로고·기본 썸네일·비트맵이 아닌 값은 버린다."""
    candidates = []
    for tag in _META_TAG_RE.findall(page or ""):
        attrs = {}
        for m in _META_ATTR_RE.finditer(tag):
            attrs[m.group(1).lower()] = html_mod.unescape(m.group(2) if m.group(2) is not None else m.group(3) or "")
        key = (attrs.get("property") or attrs.get("name") or "").lower()
        if key in ("og:image", "og:image:url", "og:image:secure_url", "twitter:image", "twitter:image:src"):
            content = clean_ws(attrs.get("content", ""))
            if content:
                candidates.append((key.startswith("og:image"), content))
    candidates.sort(key=lambda x: 0 if x[0] else 1)
    for _, url in candidates:
        if not url.startswith("https://"):
            continue
        low = url.lower()
        if ".svg" in low or low.endswith(".ico"):
            continue
        if any(w in low for w in _IMG_BAD_WORDS):
            continue
        if len(url) > 500:
            continue
        return url
    return ""


def fetch_article(url, timeout=TIMEOUT_ARTICLE):
    """원문 기사 페이지에서 제목·요약·본문·대표 이미지(og:image)를 뽑는다. 실패하면 None."""
    if not url or not url.startswith("http"):
        return None
    try:
        req = urllib.request.Request(url, headers={
            "User-Agent": READER_UA,
            "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
            "Accept-Language": "ko-KR,ko;q=0.9",
        })
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read(3_000_000)
            ctype = r.headers.get("Content-Type", "")
        if not raw:
            return None
        page = _decode_html(raw, ctype)
        if "html" not in ctype.lower() and "<html" not in page[:2000].lower():
            return None
        og_title = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']', page, re.I)
        og_desc = re.search(r'<meta[^>]+(?:property=["\']og:description["\']|name=["\']description["\'])[^>]+content=["\']([^"\']+)["\']', page, re.I)
        title_el = re.search(r"<title[^>]*>(.*?)</title>", page, re.I | re.S)
        meta_desc = clean_ws(html_mod.unescape(og_desc.group(1))) if og_desc else ""
        page_title = clean_ws(html_mod.unescape(og_title.group(1))) if og_title else (
            _strip_tags_to_text(title_el.group(1)) if title_el else "")

        cleaned = _STRIP_BLOCKS.sub(" ", page)
        # 본문 후보 1: <p> 문단들을 모아 붙인다 (언론사 CMS 본문은 대부분 <p>)
        paras = []
        for pm in _P_RE.finditer(cleaned):
            txt = _strip_tags_to_text(pm.group(1))
            if len(txt) >= 25:
                paras.append(txt)
        body = "\n".join(paras)
        if len(body) < 300:
            # 본문 후보 2: 남은 전체 텍스트(메뉴 잡음 포함)로 폴백
            whole = _strip_tags_to_text(cleaned)
            body = (body + "\n" + whole).strip() if body else whole
        body = clean_ws(body)[:MAX_BODY_CHARS]
        if not body and not meta_desc:
            return None
        return {"title": page_title[:200], "description": meta_desc[:500], "text": body,
                "image": extract_og_image(page)}
    except Exception as e:  # noqa: BLE001
        print("    [warn] 기사 본문 fetch 실패: %s" % e)
        return None


# ------------------------------------------------------------------ 3) Gemini 판정
SYSTEM_PROMPT = """너는 '지금 행사' 앱의 행사 검증 담당 편집자다. 입력은 한국 언론 기사(제목·언론사·발행일·본문 발췌)이고, 이 기사가 "실제로 열리는 특정 단기 행사"를 다루는지 엄격하게 판단해 JSON 한 건으로만 답한다.

규칙:
1. 오늘 날짜(KST)는 프롬프트에 주어진다. 기사에 적힌 사실만 근거로 삼는다. 기사에 없는 날짜·장소·행사명을 절대 지어내지 말 것.
2. isRealEvent=true 조건: 기사가 (a) 특정 브랜드·작품·아티스트가 여는 하나의 구체적인 단기 행사(팝업스토어 / 팬미팅 / 팬콘 / 하이터치 / 무대인사 / GV / 시사회 / 팬사인회 / 쇼케이스 / 포토월 / 제작발표회 / 북토크 / 토크쇼)를 알리고, (b) 그 행사가 실제로 개최(예정)된다는 내용이 기사에 있을 때.
   다음은 반드시 false: 업계 동향·마케팅 분석·칼럼, 여러 행사를 나열한 추천·정리 기사, 날짜와 장소가 전혀 없는 막연한 소식, 이미 끝난 행사 후기(성료·폐막), 취소·연기, 추측·미확정, 광고·협찬성 기사, 행사가 아닌 인물·작품·제품 자체 소식, 기관·학교·도서관·교육청·연구원·기업·단체가 여는 설명회·정책 토크쇼·교육/취업/패션/웨딩/게임 쇼케이스·학술 세미나·일반 북토크(연예인·아티스트의 공식 홍보 일정이 아닌 것).
3. isDomesticKorea=true 는 행사 장소가 대한민국 국내일 때만. 해외(일본·중화권·동남아·북미·유럽 등) 또는 온라인 전용이면 false.
4. category: 브랜드·캐릭터 팝업스토어/팝업 전시면 "팝업". 연예인·아티스트(가수·배우·아이돌·영화)의 공식 홍보 일정(팬미팅·팬콘·하이터치·무대인사·GV·시사회·팬사인회·쇼케이스·포토월·제작발표회·북토크·토크쇼)이면 "스타".
5. genre: category 가 "팝업"이면 "팝업스토어". "스타"이면 기사에 맞는 팬미팅 / 팬콘 / 하이터치 / 무대인사 / GV / 시사회 / 팬사인회 / 쇼케이스 / 포토월 / 제작발표회 / 북토크 / 토크쇼 중 하나.
6. title: 앱에 보여 줄 깔끔한 행사명. 브랜드·아티스트·행사 성격이 드러나게 20자 안팎으로. 기사 제목을 그대로 옮기지 말고 따옴표·말줄임(...)·언론사명·"개최 확정" 같은 기사체를 뺀다. 예: "젠틀몬스터 더현대 팝업", "케이 단독 팬미팅 리틀 플래닛".
7. startDate/endDate: 기사에 날짜가 명시되면 YYYY-MM-DD. 하루짜리면 startDate=endDate. 월·일만 있고 연도가 없으면 발행일과 오늘 날짜를 참고해 가장 가까운 연도를 고른다(오늘 이후로 진행 중이거나 예정인 날짜). 날짜가 기사에 없으면 빈 문자열 ""로 두고 confidence 를 medium 이하로.
8. venue: 특정 건물·몰·공연장의 정식 이름(브랜드·지점명을 함께. 예: "더현대 서울", "롯데백화점 에비뉴엘 잠실점", "현대백화점 판교점", "롯데시네마 노원", "홍대 H-STAGE"). 기사에 구체적 장소가 없으면 "서울" 같은 지역명만 쓰지 말고 빈 문자열 ""로 두고 confidence 를 medium 이하로.
   단, 스타 일정(무대인사·GV·시사회·팬사인회 등)이 여러 극장·도시에서 함께 열린다고 기사에 적혀 있으면 이 규칙의 예외다: venue 에는 기사에 먼저 나온 대표 극장 1곳의 이름만 적는다(예: "메가박스 고양스타필드"). 극장 이름 없이 도시만 나열된 경우에는 대표 도시 1곳(예: "서울")만 적고, 날짜와 개최 사실이 기사에 확정되어 있으면 confidence 를 high 로 한다. "전국 주요 극장"·"전국"·"각 지역"처럼 묶은 표현은 쓰지 말고, 장소 정보가 정말 없으면(미정·온라인·해외 포함) 빈 문자열 ""로 두고 confidence 를 medium 이하로.
9. region: "서울","경기","인천","부산","대구","대전","광주","울산","세종","강원","충북","충남","전북","전남","경북","경남","제주" 중 하나. 여러 곳에서 열리면 venue 로 고른 대표 극장·대표 도시의 지역.
10. address: 기사에 도로명·지번 주소가 있으면 그대로, 없으면 "".
11. confidence:
    - "high": 기사에 행사 개최 사실 + 구체적 장소(건물·몰·공연장) + 날짜(기간 또는 단일 일자)가 모두 명시되어 있고, 오늘 이후(진행 중 포함)에 열리는 것이 분명함. 스타 일정이 여러 극장·도시에서 열려 venue 가 대표 극장 1곳 또는 대표 도시 1곳뿐이어도, 확정된 날짜와 그 대표 장소가 기사에 명시되어 있으면 high.
    - "medium": 셋 중 하나가 기사에 없거나 약간의 추론이 필요.
    - "low": 날짜·장소를 추정해야 하거나 행사 개최가 확정적이지 않음.
12. reason: 판단 근거를 한국어 한 줄(60자 이내)로. 통과(high)면 기사에서 확인한 날짜·장소를 함께 적는다.
13. cast: 기사에 적힌 출연자·배우·가수·아티스트 명단만 "이름, 이름" 형식으로(예: "류승룡, 박해준, 옹성우", "러블리즈 케이", "레드, 실버"). 기사에 없으면 "".
14. description: 행사 핵심 소개 2~3문장. 기사에 있는 사실만 쓴다(무엇을·어디서·언제·무엇을 하는지). "~라고 밝혔다" 같은 기사체·광고 문구·구독 유도는 빼고 앱 상세에 어울리는 담백한 문장으로. 기사에 내용이 없으면 "". 스타 일정이 여러 극장·도시에서 열리면 기사에 적힌 전체 극장·도시 이름과 날짜별 일정을 모두 요약해 넣는다(일부만 쓰지 말 것).
15. price: 입장료·티켓 가격이 기사에 있으면 그대로 적는다(예: "전석 88,000원", "1일권 15,000원", "무료"). 없으면 "".
16. hours: 운영·공연 시간이 기사에 있으면 그대로 적는다(예: "18:00", "11:00~20:00", "매일 10:30~20:00"). 없으면 "".
"""

RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "isRealEvent": {"type": "BOOLEAN", "description": "기사가 실제로 열리는 특정 단기 행사를 다루면 true"},
        "isDomesticKorea": {"type": "BOOLEAN", "description": "행사 장소가 대한민국 국내면 true"},
        "category": {"type": "STRING", "enum": ["팝업", "스타"]},
        "title": {"type": "STRING", "description": "깔끔한 행사명"},
        "startDate": {"type": "STRING", "description": "YYYY-MM-DD, 없으면 빈 문자열"},
        "endDate": {"type": "STRING", "description": "YYYY-MM-DD, 없으면 빈 문자열"},
        "venue": {"type": "STRING", "description": "구체적인 장소/건물명, 없으면 빈 문자열"},
        "region": {"type": "STRING", "description": "서울/경기/인천/... 시도 약칭"},
        "address": {"type": "STRING", "description": "도로명·지번 주소, 없으면 빈 문자열"},
        "genre": {"type": "STRING", "description": "팝업스토어/팬미팅/무대인사/팬사인회/쇼케이스/포토월/제작발표회"},
        "confidence": {"type": "STRING", "enum": ["high", "medium", "low"]},
        "reason": {"type": "STRING", "description": "근거 한 줄(한국어, 60자 이내)"},
        "cast": {"type": "STRING", "description": "출연자·배우·가수·아티스트 명단(기사에 있을 때만), 없으면 빈 문자열"},
        "description": {"type": "STRING", "description": "행사 핵심 소개 2~3문장(기사 사실만), 없으면 빈 문자열"},
        "price": {"type": "STRING", "description": "입장료·티켓 가격(기사에 있을 때만), 없으면 빈 문자열"},
        "hours": {"type": "STRING", "description": "운영·공연 시간(기사에 있을 때만), 없으면 빈 문자열"},
    },
    "required": ["isRealEvent", "isDomesticKorea", "category", "title", "startDate", "endDate",
                 "venue", "region", "address", "genre", "confidence", "reason",
                 "cast", "description", "price", "hours"],
    "propertyOrdering": ["isRealEvent", "isDomesticKorea", "category", "title", "startDate", "endDate",
                         "venue", "region", "address", "genre", "confidence", "reason",
                         "cast", "description", "price", "hours"],
}


def build_prompt(cand, art, today):
    lines = [
        "오늘 날짜(KST): %s" % today,
        "후보 유형: %s" % KIND_LABEL.get(cand.get("kind"), cand.get("kind")),
        "기사 발행일: %s" % (cand.get("publishedAt") or "미상"),
        "언론사: %s" % (cand.get("source") or "미상"),
        "기사 제목: %s" % (cand.get("title") or ""),
    ]
    if art and (art.get("text") or art.get("description")):
        desc = art.get("description") or ""
        body = art.get("text") or ""
        if desc and desc[:60] not in body[:400]:
            body = desc + "\n" + body
        lines.append("기사 본문 발췌:")
        lines.append(body[:MAX_BODY_CHARS])
    else:
        lines.append("기사 본문: (원문을 불러오지 못했습니다. 제목·발행일만으로 판단하되, 날짜·장소가 확인되지 않으면 confidence 를 medium 이하로 두세요.)")
    lines.append("위 기사를 규칙에 따라 JSON 한 건으로 판정하세요.")
    return "\n".join(lines)


def gemini_generate(model, prompt, key, timeout=TIMEOUT_GEMINI):
    url = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % urllib.parse.quote(model)
    body = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseSchema": RESPONSE_SCHEMA,
            "temperature": 0,
        },
    }
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={
        "Content-Type": "application/json; charset=utf-8",
        "x-goog-api-key": key,
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            err = json.loads(raw)
        except Exception:  # noqa: BLE001
            err = {"error": {"message": raw[:300]}}
        return e.code, err
    except Exception as e:  # noqa: BLE001
        return 0, {"error": {"message": str(e)}}


def _gemini_text(data):
    try:
        cands = data.get("candidates") or []
        if not cands:
            return None
        parts = ((cands[0].get("content") or {}).get("parts") or [])
        texts = []
        for p in parts:
            if p.get("thought") is True:
                continue
            if isinstance(p.get("text"), str):
                texts.append(p["text"])
        if not texts:
            return None
        return "".join(texts).strip()
    except Exception:  # noqa: BLE001
        return None


def _retry_delay_seconds(data):
    try:
        for d in (data.get("error") or {}).get("details") or []:
            if isinstance(d, dict) and "retryDelay" in d:
                return float(str(d["retryDelay"]).rstrip("s")) + 1.0
    except Exception:  # noqa: BLE001
        pass
    return 15.0


class ModelState:
    """무료 티어에서 실제로 응답하는 flash 모델을 자동으로 골라 기억한다."""

    def __init__(self, order, current=None):
        self.order = [m for m in order if m]
        self.current = current if current in self.order else None
        self.dead = set()
        self.calls = 0
        self.last_model_version = None

    def candidates(self):
        out = []
        if self.current and self.current not in self.dead:
            out.append(self.current)
        for m in self.order:
            if m not in out and m not in self.dead:
                out.append(m)
        return out


def _is_model_unavailable(status, msg):
    low = (msg or "").lower()
    if status == 404:
        return True
    if status == 400 and ("not found" in low or "not supported" in low or "no longer available" in low
                          or "unknown name" in low or "invalid model" in low):
        return True
    return False


def call_gemini(prompt, key, mstate, verbose=True):
    """모델 폴백·재시도를 포함한 Gemini 호출. {'ok', 'model', 'result', 'err'} 반환."""
    last_err = None
    for model in mstate.candidates():
        for attempt in range(3):
            status, data = gemini_generate(model, prompt, key)
            mstate.calls += 1
            if status == 200:
                text = _gemini_text(data)
                if text:
                    try:
                        parsed = json.loads(text)
                        mstate.current = model
                        mstate.last_model_version = data.get("modelVersion") or model
                        return {"ok": True, "model": model, "modelVersion": mstate.last_model_version,
                                "result": parsed, "usage": data.get("usageMetadata") or {}}
                    except Exception as e:  # noqa: BLE001
                        last_err = ("parse_error", model, "JSON 파싱 실패: %s / %s" % (e, text[:120]))
                else:
                    last_err = ("empty", model, "응답 본문이 비어 있음")
                break
            err = (data or {}).get("error") or {}
            msg = str(err.get("message") or "")[:200]
            if _is_model_unavailable(status, msg):
                mstate.dead.add(model)
                if verbose:
                    print("    [model] %s 사용 불가(%s) → 다음 모델 시도" % (model, status))
                last_err = ("model_unavailable", model, msg)
                break
            if status == 429:
                last_err = ("rate_limited", model, msg)
                if attempt == 0:
                    delay = min(max(_retry_delay_seconds(data), 5.0), 45.0)
                    if verbose:
                        print("    [quota] %s 429 — %.0f초 후 재시도" % (model, delay))
                    time.sleep(delay)
                    continue
                break
            if status in (500, 502, 503, 504) or status == 0:
                last_err = ("server_error", model, "HTTP %s %s" % (status, msg))
                if attempt < 2:
                    time.sleep(2.0 * (attempt + 1))
                    continue
                break
            last_err = ("error", model, "HTTP %s %s" % (status, msg))
            break
    return {"ok": False, "err": last_err}


# ------------------------------------------------------------------ 4) 강제 안전 게이트
def _norm_region(raw, venue, address):
    s = clean_ws(raw)
    if s in REGION_ALIASES:
        return REGION_ALIASES[s]
    for k in sorted(REGION_ALIASES, key=len, reverse=True):
        if k and k in s:
            return REGION_ALIASES[k]
    for text in (address or "", venue or ""):
        for k in sorted(REGION_ALIASES, key=len, reverse=True):
            if k and k in text:
                return REGION_ALIASES[k]
    return s or "기타"


def _pick_genre(cat, genre_raw, title, cand_title, kind):
    genre = clean_ws(genre_raw)
    if cat == "팝업":
        return "팝업스토어"
    if genre in STAR_GENRES:
        return genre
    text = (title or "") + " " + (cand_title or "")
    flat = text.replace(" ", "")
    for g in ("무대인사", "팬사인회", "쇼케이스", "포토월", "제작발표회", "팬미팅", "팬콘", "하이터치",
              "시사회", "관객과의대화", "북토크", "토크쇼", "GV"):
        if g in flat:
            return "GV" if g == "관객과의대화" else g
    if re.search(r"(?<![A-Za-z])GV(?![A-Za-z])", text):
        return "GV"
    if kind == "fanmeeting":
        return "팬미팅"
    if kind == "star_event":
        return "쇼케이스"
    return "팬미팅"


def _is_vague_venue(venue):
    v = clean_ws(venue)
    if not v:
        return True
    n = norm_key(v)
    if not n or n in {norm_key(w) for w in VAGUE_VENUE_WORDS}:
        return True
    low = v.lower()
    for sub in VAGUE_VENUE_SUBSTRINGS:
        if sub in low:
            return True
    # 지역명 + '일대/전역/전체'처럼 구체적 장소가 아닌 표현
    if re.fullmatch(r"(서울|경기|인천|부산|대구|대전|광주|울산|세종|강원|충북|충남|전북|전남|경북|경남|제주)\s*(시|도|특별시|광역시)?\s*(일대|전역|전체|전체 지역|지역)?", v):
        return True
    # '전국 주요 극장'처럼 여러 지역을 묶은 표현
    if any(w in v for w in ("전국", "주요 극장", "각 지역")):
        return True
    if re.search(r"[·/,→>]", v):
        parts = re.split(r"[\s·/,→>]+", v)
        hits = {REGION_ALIASES[p] for p in parts if p in REGION_ALIASES}
        if len(hits) >= 2:
            return True
    return False


# 여러 곳을 묶은 표현 — 대표 장소로 쓸 수 없는 조각
_VENUE_GENERIC_TOKENS = frozenset((
    "전국", "주요", "극장", "극장가", "각", "지역", "각지역", "일대", "전역", "전체", "상영관",
    "및", "등", "외", "그리고", "주요극장", "전국극장",
))
_REGION_ONLY_RE = re.compile(
    r"(서울|경기|인천|부산|대구|대전|광주|울산|세종|강원|충북|충남|전북|전남|경북|경남|제주)\s*(시|도|특별시|광역시)?"
)


def _venue_piece_ok(piece):
    """대표 장소로 쓸 수 있는 조각인지 — '전국·주요·극장·각 지역' 같은 묶음 표현만 있으면 False."""
    toks = [clean_ws(t).strip("()[]{}.,'\"") for t in re.split(r"\s+", piece or "")]
    toks = [t for t in toks if t]
    return any(t not in _VENUE_GENERIC_TOKENS for t in toks)


def _place_parts(text):
    """'서울·대구·부산 극장' → ['서울','대구','부산'] — 묶음 표현·조사 꼬리는 뺀다."""
    out = []
    for p in re.split(r"[·/,→>]+|\s+", text or ""):
        p = clean_ws(p).strip("()[]{},")
        if p and p not in _VENUE_GENERIC_TOKENS:
            out.append(p)
    return out


def _star_representative_venue(venue, text=""):
    """스타 일정(무대인사·GV·시사회 등)에 한해 여러 극장/도시가 나열되면 대표 1곳을 고른다.

    반환: (대표 장소 또는 None, 전체 장소 목록 문자열 또는 "", 대표를 뽑아냈는지)
    - '서울·대구·부산 극장' → ('서울', '서울·대구·부산 극장', True)
    - '메가박스 고양스타필드·롯데시네마 김포공항' → ('메가박스 고양스타필드', 원문, True)
    - '서울' → ('서울', '', True)  (대표 도시가 기사 본문에 있을 때만)
    - '전국 주요 극장' · '미정' · '온라인' · '해외' → (None, '', False)
    """
    v = clean_ws(venue)
    if not v:
        return None, "", False
    low = v.lower()
    if any(s in low for s in VAGUE_VENUE_SUBSTRINGS):
        return None, "", False
    sep_parts = [clean_ws(p) for p in re.split(r"[·/,→>]+", v) if clean_ws(p)]
    rep, multi, derived = None, "", False
    if len(sep_parts) >= 2:
        rep = next((p for p in sep_parts if _venue_piece_ok(p)), None)
        multi, derived = v, True
    else:
        toks = [t.strip("()[],") for t in v.split() if t.strip("()[],")]
        region_hits = [REGION_ALIASES.get(t, t) for t in toks if t in REGION_ALIASES or t in REGIONS]
        if len(region_hits) >= 2:
            rep, multi, derived = region_hits[0], v, True
        elif _REGION_ONLY_RE.fullmatch(v):
            m = _REGION_ONLY_RE.fullmatch(v)
            rep, derived = REGION_ALIASES.get(m.group(1), m.group(1)), True
        else:
            return v, "", False
    if not rep or not _venue_piece_ok(rep):
        return None, "", False
    # 대표 장소(도시 포함)가 기사 본문에 실제로 있는지 — 지어내기 0% (본문이 있을 때만 확인)
    if derived and text and norm_key(rep) not in norm_key(text):
        return None, "", False
    return rep, multi, derived


def check_gate(res, cand, today, text=""):
    """Gemini 판정을 강제 안전 게이트에 통과시킨다. (ok, fail_reason, fields) 반환.
    text 는 기사 본문(대표 장소가 본문에 실제로 있는지 확인할 때만 쓴다)."""
    if not isinstance(res, dict):
        return False, "응답 형식 오류", None
    if res.get("isRealEvent") is not True:
        return False, "실제 단기 행사 아님(isRealEvent=false)", None
    if res.get("isDomesticKorea") is not True:
        return False, "국내 일정 아님(isDomesticKorea=false)", None
    conf = clean_ws(res.get("confidence", "")).lower()
    if conf != "high":
        return False, "confidence=%s" % (conf or "없음"), None
    cat = clean_ws(res.get("category", ""))
    if cat not in ALLOWED_CATEGORIES:
        return False, "category=%s" % (cat or "없음"), None
    sd = clean_ws(res.get("startDate", ""))
    ed = clean_ws(res.get("endDate", ""))
    if not valid_date(sd):
        return False, "startDate 형식 오류(%s)" % (sd or "빈 값"), None
    if not valid_date(ed):
        return False, "endDate 형식 오류(%s)" % (ed or "빈 값"), None
    if sd > ed:
        return False, "startDate>endDate(%s>%s)" % (sd, ed), None
    if ed < today:
        return False, "이미 종료(%s < %s)" % (ed, today), None
    max_day = (datetime.strptime(today, "%Y-%m-%d") + timedelta(days=366)).strftime("%Y-%m-%d")
    if sd > max_day:
        return False, "너무 먼 일정(%s)" % sd, None
    kind = cand.get("kind", "")
    venue = clean_ws(res.get("venue", ""))
    # '롯데시네마 광복 등 전국 주요 극장', '스타필드 하남 외' 같은 꼬리는 잘라 대표 장소만 남긴다
    venue = re.split(r"\s+등(?:\s|$)", venue)[0].strip(" ,;/")
    venue = re.sub(r"\s+외(?:\s*\d+\s*개소)?$", "", venue).strip(" ,;/")
    # 스타 일정(무대인사·GV·시사회 등)이 여러 극장/도시에서 열리면 대표 1곳만 venue 에 둔다.
    multi_places, rep_derived = "", False
    if kind == "star_event" and venue:
        rep, multi_places, rep_derived = _star_representative_venue(venue, text)
        if rep:
            venue = rep
    vague = _is_vague_venue(venue)
    if vague and not (kind == "star_event" and rep_derived and venue in REGION_ALIASES):
        return False, "장소 모호(%s)" % (venue or "빈 값"), None
    title = clean_event_title(res.get("title", ""))
    tn = norm_key(title)
    core = tn
    for g in ("팝업스토어", "팝업", "팬미팅", "무대인사", "팬사인회", "쇼케이스", "포토월", "제작발표회"):
        core = core.replace(g, "")
    if not tn or len(core) < 2:
        return False, "행사명 불명확(%s)" % (title or "빈 값"), None
    if len(title) > 80:
        title = title[:80].rstrip()
    genre = _pick_genre(cat, res.get("genre", ""), title, cand.get("title", ""), cand.get("kind", ""))
    region = _norm_region(res.get("region", ""), venue, res.get("address", ""))
    if kind == "star_event" and venue in REGION_ALIASES:
        region = REGION_ALIASES[venue]   # 대표 도시로 좁힌 경우 지역도 그 도시로 맞춘다
    address = clean_ws(res.get("address", ""))
    if len(address) > 120:
        address = address[:120].rstrip()
    reason = clean_ws(res.get("reason", ""))[:160]
    # 출연자·소개·가격·시간 — 기사에 실제로 적힌 것만(없으면 "")
    cast = clean_ws(res.get("cast", ""))[:120]
    description = clean_ws(res.get("description", ""))[:600]
    # 여러 극장/도시 목록이 description 에 빠졌으면 기사에 명시된 전체 목록을 덧붙인다.
    if multi_places:
        missing = [p for p in _place_parts(multi_places) if norm_key(p) not in norm_key(description)]
        if missing:
            suffix = " 전체 일정 장소: %s." % multi_places
            if len(description) + len(suffix) > 600:
                description = description[:600 - len(suffix)].rstrip()
            description = (description + suffix).strip()
    price = clean_ws(res.get("price", ""))[:60]
    hours = clean_ws(res.get("hours", ""))[:60]
    if price:
        is_free = True if ("무료" in price and not re.search(r"\d", price)) else False
    else:
        is_free = None
    return True, "", {
        "title": title,
        "category": cat,
        "region": region,
        "venue": venue[:80],
        "startDate": sd,
        "endDate": ed,
        "genre": genre,
        "address": address,
        "confidence": conf,
        "reason": reason,
        "cast": cast,
        "description": description,
        "price": price,
        "hours": hours,
        "isFree": is_free,
    }


# ------------------------------------------------------------------ 4-b) 본문 대조(지어내기 0%)
def _digits(s):
    return re.sub(r"[^0-9]", "", s or "")


def _flat(s):
    return re.sub(r"[\s\"'“”‘’「」『』,·／/]+", "", str(s or ""))


def sanitize_extras(fields, text):
    """Gemini 가 뽑은 가격·시간·출연자를 기사 본문과 대조해 본문에 없는 값은 버린다(지어내기 0%)."""
    body = text or ""
    flat_body = _flat(body)
    notes = []

    price = fields.get("price") or ""
    if price:
        ok = False
        if "무료" in price:
            ok = ("무료" in body) or ("free" in body.lower())
        nd = _digits(price)
        if not ok and nd:
            ok = nd in _digits(body) or _flat(price) in flat_body
        if not ok:
            notes.append("가격 '%s' 본문에 없음" % price)
            fields["price"] = ""
            fields["isFree"] = None

    hours = fields.get("hours") or ""
    if hours:
        tokens = [t for t in re.split(r"[,~/·]|부터|까지|와|과", hours) if _digits(t) or "시" in t]

        def _time_ok(t):
            """'14:00'·'오후 2시' 같은 표기가 기사 본문에 있는지 (24시간 ↔ 오후 N시 변환 포함)."""
            t = t.strip()
            if not t:
                return True
            if _flat(t) in flat_body:
                return True
            cands = set()
            mm = re.match(r"^\s*(\d{1,2})\s*:\s*(\d{2})", t)
            if mm:
                h = int(mm.group(1))
                mins = mm.group(2)
                cands |= {h, h % 12 or 12}
                if mins != "00" and (h % 12 or 12) == h:
                    cands.add(h)
            else:
                nd = _digits(t)
                if nd:
                    cands.add(int(nd))
            for c in cands:
                if c <= 0:
                    continue
                if re.search(r"(?:%d)\s*시" % c, body):
                    return True
            nd = _digits(t)
            return bool(nd) and nd in _digits(body)

        ok = all(_time_ok(t) for t in tokens) if tokens else False
        if not ok and tokens:
            notes.append("시간 '%s' 본문에 없음" % hours)
            fields["hours"] = ""

    cast = fields.get("cast") or ""
    if cast:
        names = [n.strip() for n in re.split(r"[,·/、]", cast) if len(n.strip()) >= 2]
        kept = [n for n in names if _flat(n) in flat_body]
        dropped = [n for n in names if n not in kept]
        if dropped:
            notes.append("출연 '%s' 본문에 없음" % ", ".join(dropped))
        fields["cast"] = ", ".join(kept)
    return notes


# ------------------------------------------------------------------ 5) 좌표 보강
def match_venue_dict(venue, region=""):
    """내장 장소 사전 매칭. 지역이 다르면 다른 동명 매장으로 오인하지 않는다
    (예: '더현대 대구' 를 '더현대 서울' 좌표로 잡지 않는다)."""
    n = norm_key(venue)
    if not n:
        return None
    best = None
    for keys, name, lat, lng, addr in VENUE_DICT:
        dict_region = _norm_region("", "", addr)
        if region in REGIONS and dict_region in REGIONS and dict_region != region:
            continue
        for k in keys:
            nk = norm_key(k)
            if nk and nk in n:
                if best is None or len(nk) > best[0]:
                    best = (len(nk), {"lat": lat, "lng": lng, "address": addr, "geoSource": "사전(%s)" % name})
    return best[1] if best else None


def _addr_from_display(dn, venue):
    parts = [p.strip() for p in str(dn or "").split(",") if p.strip()]
    parts = [p for p in parts if p != "대한민국" and not re.fullmatch(r"\d{5}", p)]
    vk = norm_key(venue)
    if parts and vk and (vk[:5] in norm_key(parts[0]) or norm_key(parts[0])[:5] in vk):
        parts = parts[1:]
    out = []
    for p in parts:
        if out and (norm_key(p) in norm_key(out[-1]) or norm_key(out[-1]) in norm_key(p)):
            continue
        out.append(p)
    return clean_ws(" ".join(reversed(out)))


def geocode(venue, region, cache, state):
    """venue+region → {lat, lng, address, geoSource}. 내장 사전 → Nominatim(캐시·1초 간격) → 지역 중심."""
    hit = match_venue_dict(venue, region)
    if hit:
        return hit
    # 장소가 도시·지역 이름뿐이면(스타 다지역 일정의 대표 도시 등) Nominatim 검색이 엉뚱한 주소를 돌려준다
    # (예: '부산 부산' → '부산광역시 동구 초량3동 초량동 중앙대로214번길 1187-21'). 검색하지 않고 지역 중심으로.
    vn = norm_key(venue)
    if not vn or vn == norm_key(region) or vn in {norm_key(w) for w in VAGUE_VENUE_WORDS}:
        center = REGION_CENTER.get(region)
        if center:
            return {"lat": center[0], "lng": center[1], "address": "", "geoSource": "지역중심(%s)" % region}
        return {"lat": None, "lng": None, "address": "", "geoSource": "없음"}
    geo = cache.setdefault("geo", {})
    q = clean_ws("%s %s" % (venue, region if region in REGIONS else ""))
    now_ts = time.time()
    ent = geo.get(q)
    if isinstance(ent, dict):
        if ent.get("lat") is not None and ent.get("lng") is not None:
            return {"lat": ent["lat"], "lng": ent["lng"], "address": ent.get("address") or "", "geoSource": "Nominatim(캐시)"}
        if ent.get("missAt") and now_ts - ent["missAt"] < 7 * 86400:
            hit = None  # 최근 실패 캐시 → 재시도하지 않음
            ent = "skip"
    if ent != "skip":
        # Nominatim 예절: 호출 간 최소 간격
        last = state.get("last_geo_ts") or 0.0
        wait = NOMINATIM_INTERVAL - (now_ts - last)
        if wait > 0:
            time.sleep(wait)
        state["last_geo_ts"] = time.time()
        url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode({
            "q": "%s, 대한민국" % q, "format": "jsonv2", "limit": 1, "countrycodes": "kr", "accept-language": "ko",
        })
        try:
            req = urllib.request.Request(url, headers={"User-Agent": GEO_UA, "Accept-Language": "ko"})
            with urllib.request.urlopen(req, timeout=TIMEOUT_GEO) as r:
                res = json.loads(r.read().decode("utf-8", "replace"))
            if res:
                it = res[0]
                lat, lng = round(float(it["lat"]), 6), round(float(it["lon"]), 6)
                addr = _addr_from_display(it.get("display_name", ""), venue)
                geo[q] = {"lat": lat, "lng": lng, "address": addr, "t": int(now_ts)}
                return {"lat": lat, "lng": lng, "address": addr, "geoSource": "Nominatim"}
            geo[q] = {"lat": None, "lng": None, "missAt": now_ts}
        except Exception as e:  # noqa: BLE001
            print("    [warn] Nominatim 실패: %s" % e)
    center = REGION_CENTER.get(region)
    if center:
        return {"lat": center[0], "lng": center[1], "address": "", "geoSource": "지역중심(%s)" % region}
    return {"lat": None, "lng": None, "address": "", "geoSource": "없음"}


# ------------------------------------------------------------------ auto_rss_events.json
def event_from_cache_item(it):
    url = it.get("articleUrl") or it.get("link") or ""
    price = it.get("price") or ""
    is_free = it.get("isFree")
    if is_free is None and price:
        is_free = True if ("무료" in price and not re.search(r"\d", price)) else False
    ev = {
        "id": it["id"],
        "title": it["title"],
        "category": it["category"],
        "region": it["region"],
        "venue": it["venue"],
        "startDate": it["startDate"],
        "endDate": it["endDate"],
        "priceText": price or "요금 정보 없음",
        "isFree": is_free,
        "imageUrl": it.get("imageUrl") or "",
        "officialUrl": url,
        "link": url,
        "source": AUTO_SOURCE,
        "lat": it.get("lat"),
        "lng": it.get("lng"),
        "address": it.get("address") or it.get("geoAddress") or "",
    }
    if it.get("genre"):
        ev["genre"] = it["genre"]
    if it.get("hours"):
        ev["timeText"] = it["hours"]
    if it.get("cast"):
        ev["cast"] = it["cast"]
    if it.get("description"):
        ev["description"] = it["description"]
    return ev


def write_auto_events(cache, model, today):
    raw_items = []
    for key, it in cache.get("items", {}).items():
        if not isinstance(it, dict) or it.get("status") != "accepted":
            continue
        if not valid_date(it.get("endDate")) or it["endDate"] < today:
            continue
        ev = event_from_cache_item(it)
        ev["_articleCount"] = int(it.get("articleCount") or 1)
        raw_items.append(ev)
    items, dropped = dedupe_auto_events(raw_items)
    # 이미 popup_curated.json · 공식 API 등 다른 출처로 events.json 에 있는 행사는
    # auto_rss_events.json 에도 넣지 않는다(다음 날 collect.py 가 같은 행사를 두 번 넣지 않도록).
    d = load_json(EVENTS_PATH, None)
    base_idx = _existing_base_index(_non_auto_events(d)) if isinstance(d, dict) else []
    filtered = []
    for ev in items:
        why = _existing_dup_reason(ev, base_idx)
        if why:
            dropped.append((ev.get("title"), "이미 다른 출처에 있는 행사 — " + why))
            continue
        filtered.append(ev)
    items = filtered
    for ev in items:
        ev.pop("_articleCount", None)
    if dropped:
        print("  같은 행사 중복 정리: %d건" % len(dropped))
        for t, keep in dropped:
            print("    - '%s' → %s" % (t, keep))
    items.sort(key=lambda e: (e["startDate"], e["endDate"], e["title"]))
    payload = {
        "updatedAt": iso_now(),
        "model": model,
        "source": AUTO_SOURCE,
        "count": len(items),
        "items": items,
    }
    save_json_atomic(AUTO_EVENTS_PATH, payload, indent=2)
    return items


# ------------------------------------------------------------------ collect.py 와 같은 규칙의 events.json 병합
def _norm_title_for_merge(t):
    t = re.sub(r"\[[^\]]*\]|\([^)]*\)|〈[^〉]*〉|<[^>]*>", "", t or "")
    t = re.sub(r"[^0-9A-Za-z가-힣]", "", t)
    return t.lower()


# 중복 판정에서 변별력이 없는 일반 낱말(행사 종류·지역·기사체)
_GENERIC_TITLE_TOKENS = frozenset("""
팝업 팝업스토어 팝스토어 스토어 오픈 개최 운영 진행 행사 기간 기념 콜라보 팝업전
무대인사 팬미팅 팬콘 하이터치 팬사인회 쇼케이스 포토월 제작발표회 시사회 gv 북토크 토크쇼
극장판 영화 개봉 상영
서울 경기 인천 부산 대구 대전 광주 울산 세종 강원 충북 충남 전북 전남 경북 경남 제주
서울시 서울특별시 특별시 광역시
""".split())


def _title_tokens(t):
    return {w for w in re.split(r"[^0-9a-z가-힣]+", nfc(t).lower())
            if len(w) >= 2 and w not in _GENERIC_TITLE_TOKENS}


def _overlap(a_s, a_e, b_s, b_e):
    return bool(a_s and a_e and b_s and b_e) and a_s <= b_e and b_s <= a_e


def _venue_overlap(va, vb):
    """장소 이름이 서로를 품거나 어순만 다르면 같은 곳으로 본다.
    ('용산 아이파크몰' ↔ '아이파크몰 용산점', '롯데백화점 잠실점' ↔ '롯데백화점 잠실')"""
    ta = [x for x in re.split(r"[^0-9a-z가-힣]+", nfc(va).lower()) if x]
    tb = [x for x in re.split(r"[^0-9a-z가-힣]+", nfc(vb).lower()) if x]
    ka, kb = "".join(ta), "".join(tb)
    if not ka or not kb or len(ka) < 3 or len(kb) < 3:
        return False
    if ka == kb or ka in kb or kb in ka:
        return True
    hit = sum(1 for x in ta if any(x in y or y in x for y in tb))
    return min(len(ta), len(tb)) >= 2 and hit >= min(len(ta), len(tb))


def _is_auto_dup(a, b):
    """두 자동 검증 행사가 같은 행사인지. (제목 정규화·근접 제목·같은 장소+고유 낱말)"""
    na = _norm_title_for_merge(a.get("title", ""))
    nb = _norm_title_for_merge(b.get("title", ""))
    if not na or not nb:
        return False
    if na == nb:
        return True
    if not _overlap(a.get("startDate", ""), a.get("endDate", ""), b.get("startDate", ""), b.get("endDate", "")):
        return False
    if (na in nb or nb in na) and min(len(na), len(nb)) >= 4:
        return True
    if _venue_overlap(a.get("venue", ""), b.get("venue", "")):
        if _title_tokens(a.get("title", "")) & _title_tokens(b.get("title", "")):
            return True
    return False


def dedupe_auto_events(items):
    """자동 검증 통과분끼리의 같은 행사(언론사별 중복 기사)를 합쳐 대표 1건만 남긴다.
    articleCount 높은 순 → 제목이 정보량 많은 순으로 대표를 고른다."""
    ordered = sorted(items, key=lambda e: (int(e.get("_articleCount") or 1), len(e.get("title", "")), e.get("title", "")),
                     reverse=True)
    kept = []
    dropped = []
    for ev in ordered:
        dup = next((k for k in kept if _is_auto_dup(ev, k)), None)
        if dup is not None:
            dropped.append((ev.get("title"), dup.get("title")))
            continue
        kept.append(ev)
    return kept, dropped


def _non_auto_events(d):
    """events.json 에서 '뉴스 검증(자동)' 이 아닌 기존 출처 행사만."""
    return [e for e in (d.get("events") or [])
            if isinstance(e, dict) and e.get("source") != AUTO_SOURCE and not str(e.get("id", "")).startswith("rss-")]


def _existing_base_index(base):
    return [{
        "nt": _norm_title_for_merge(e.get("title", "")),
        "v": e.get("venue", ""),
        "s": e.get("startDate", ""), "e2": e.get("endDate", ""),
        "reg": e.get("region", ""),
        "tok": _title_tokens(e.get("title", "")),
    } for e in base]


def _existing_dup_reason(ev, base_norm):
    """기존 다른 출처 행사와 같은 행사면 그 이유 문자열, 아니면 None."""
    nt = _norm_title_for_merge(ev.get("title", ""))
    if not nt:
        return "제목 정규화 불가"
    venue = ev.get("venue", "")
    toks = _title_tokens(ev.get("title", ""))
    s, e2, reg = ev.get("startDate", ""), ev.get("endDate", ""), ev.get("region", "")
    for b in base_norm:
        if nt == b["nt"]:
            return "같은 제목(%s)" % b["nt"][:24]
        if not _overlap(s, e2, b["s"], b["e2"]):
            continue
        if (nt in b["nt"] or b["nt"] in nt) and min(len(nt), len(b["nt"])) >= 4:
            return "근접 제목(%s)" % b["nt"][:24]
        if _venue_overlap(venue, b["v"]) and (toks & b["tok"]):
            return "같은 장소·기간·낱말(%s)" % " ".join(sorted(toks & b["tok"]))[:24]
        if (b["s"] == s and b["reg"] == reg and b["nt"] and (nt in b["nt"] or b["nt"] in nt)):
            return "같은 기간·지역 근접 제목(%s)" % b["nt"][:24]
        if (b["s"] == s and b["e2"] == e2 and b["reg"] == reg and _venue_overlap(venue, b["v"])):
            return "같은 기간·지역·장소(%s)" % b["nt"][:24]
    return None


def merge_into_events(today, verbose=True):
    """docs/auto_rss_events.json 의 검증 통과분(endDate >= 오늘)을 docs/events.json 에 병합한다.

    - 기존 events.json 의 '뉴스 검증(자동)' 항목은 새 결과로 교체(멱등).
    - 다른 출처(popup_curated·공식 API 등)와 제목 정규화·근접 중복이면 기존 항목을 남긴다.
    - totalCount·sources·categories·updatedAt 를 다시 계산한다.
    """
    auto = load_json(AUTO_EVENTS_PATH, {"items": []})
    auto_items = [e for e in (auto.get("items") or []) if isinstance(e, dict)
                  and valid_date(e.get("endDate")) and e["endDate"] >= today]
    d = load_json(EVENTS_PATH, None)
    if not isinstance(d, dict) or not isinstance(d.get("events"), list):
        print("[warn] docs/events.json 을 읽지 못해 병합을 건너뜁니다.")
        return None
    prev = d["events"]
    prev_first = {e.get("id"): e.get("firstSeen") for e in prev if e.get("id")}
    prev_ids = {e.get("id") for e in prev if e.get("id")}
    # sponsored 상단 고정 스위치(collect.py apply_sponsored 와 같은 규칙) — 뉴스 검증(자동) 항목도 병합 때 잃지 않게.
    prev_sponsored = {}
    for e in prev:
        pid = e.get("id")
        if not pid:
            continue
        sp = {}
        if e.get("sponsored") is True:
            sp["sponsored"] = True
        su = e.get("sponsoredUntil")
        if isinstance(su, str) and re.match(r"^\d{4}-\d{2}-\d{2}$", su):
            sp["sponsoredUntil"] = su
        if sp:
            prev_sponsored[pid] = sp
    base = _non_auto_events(d)

    # 기존(다른 출처) 행사와 중복 판정용 인덱스
    base_norm = _existing_base_index(base)

    kept_auto = []
    skipped = []
    seen_nt = set()
    seen_ids = set()
    for it in auto_items:
        ev = dict(it)
        ev["source"] = AUTO_SOURCE
        ev.setdefault("priceText", "요금 정보 없음")
        ev.setdefault("isFree", None)
        ev.setdefault("imageUrl", "")
        if not ev.get("officialUrl"):
            ev["officialUrl"] = ev.get("link", "")
        nt = _norm_title_for_merge(ev.get("title", ""))
        if nt in seen_nt or ev.get("id") in seen_ids:
            skipped.append((ev.get("title"), "자동 검증분 내부 중복"))
            continue
        why = _existing_dup_reason(ev, base_norm)
        if why:
            skipped.append((ev.get("title"), why))
            continue
        # id 중복 방지(다른 기존 항목과 id 가 겹치는 경우)
        if ev.get("id") in {b.get("id") for b in base}:
            ev["id"] = "rss-" + sha1_10(ev.get("id", "") + nt)
        seen_nt.add(nt)
        seen_ids.add(ev.get("id"))
        eid = ev["id"]
        if eid in prev_first and prev_first.get(eid):
            ev["firstSeen"] = prev_first[eid]
        elif eid not in prev_ids:
            ev["firstSeen"] = today
        if eid in prev_sponsored:
            for k, v in prev_sponsored[eid].items():
                ev.setdefault(k, v)
        kept_auto.append(ev)

    events = base + kept_auto
    # id 유일성 보정
    ids = set()
    for e in events:
        base_id = e.get("id") or ("evt-" + sha1_10(e.get("title", "")))
        e["id"] = base_id
        n = 1
        while e["id"] in ids:
            n += 1
            e["id"] = "%s-%d" % (base_id, n)
        ids.add(e["id"])
    events.sort(key=lambda r: (r.get("startDate", ""), r.get("endDate", ""), r.get("title", "")))
    d["events"] = events
    d["totalCount"] = len(events)
    src_counts = {}
    cat_counts = {}
    for e in events:
        src_counts[e.get("source", "")] = src_counts.get(e.get("source", ""), 0) + 1
        cat_counts[e.get("category", "")] = cat_counts.get(e.get("category", ""), 0) + 1
    d["sources"] = src_counts
    d["categories"] = cat_counts
    sc = d.get("sourceCollected")
    if isinstance(sc, dict):
        sc[AUTO_SOURCE] = len(kept_auto)
    d["updatedAt"] = iso_now()
    save_json_atomic(EVENTS_PATH, d, indent=1)
    if verbose:
        print("events.json 병합: 자동 검증 통과 %d건 중 %d건 반영(중복·제외 %d건) → 총 %d건" % (
            len(auto_items), len(kept_auto), len(skipped), len(events)))
        for t, why in skipped:
            print("  - 제외: %s (%s)" % (t, why))
        print("  categories:", cat_counts)
    return d


# ------------------------------------------------------------------ 후보 선택
def pick_candidates(cands, cache, limit, priority_keys=None, prefer_star=False):
    items = cands.get("items") or []
    known = cache.get("items", {})
    fresh = []
    seen_links = set()
    for it in items:
        if not isinstance(it, dict):
            continue
        if it.get("kind") not in CANDIDATE_KINDS:
            continue
        link = it.get("link") or ""
        if not link or not it.get("title"):
            continue
        lk = link_key(link)
        if lk in known or lk in seen_links:
            continue
        seen_links.add(lk)
        fresh.append(it)
    if prefer_star:
        # 스타 확장 실행용 — 스타(팬미팅·공식 홍보 일정) 후보를 먼저, 최신 기사 순으로.
        star = [it for it in fresh if it.get("kind") in ("fanmeeting", "star_event")]
        rest = [it for it in fresh if it.get("kind") not in ("fanmeeting", "star_event")]
        star.sort(key=lambda it: (str(it.get("publishedAt") or ""), int(it.get("articleCount") or 1)), reverse=True)
        rest.sort(key=lambda it: (int(it.get("articleCount") or 1), str(it.get("publishedAt") or "")), reverse=True)
        fresh = star + rest
    else:
        # articleCount 높은 순 → 최신순
        fresh.sort(key=lambda it: (int(it.get("articleCount") or 1), str(it.get("publishedAt") or "")), reverse=True)
    if priority_keys:
        # --reverify · --requeue-rejected: 먼저 처리할 항목을 앞에 두고, 남는 자리는 새 후보로 채운다
        first = [it for it in fresh if link_key(it.get("link")) in priority_keys]
        rest = [it for it in fresh if link_key(it.get("link")) not in priority_keys]
        fresh = first + rest
    return fresh[:max(0, limit)]


def prune_cache(cache, today):
    items = cache.get("items", {})
    now = now_kst()
    for k in list(items.keys()):
        it = items[k]
        if not isinstance(it, dict):
            items.pop(k, None)
            continue
        if it.get("status") == "accepted":
            ed = it.get("endDate", "")
            # 만료 후 14일이 지나면 정리(후보 창 14일과 맞물려 재검증 낭비 없음)
            if valid_date(ed) and (datetime.strptime(today, "%Y-%m-%d") - datetime.strptime(ed, "%Y-%m-%d")).days > 14:
                items.pop(k, None)
        else:
            try:
                checked = datetime.fromisoformat(it.get("checkedAt", ""))
                if checked.tzinfo is None:
                    checked = checked.replace(tzinfo=KST)
                if (now - checked).days > 45:
                    items.pop(k, None)
            except Exception:  # noqa: BLE001
                pass
    geo = cache.get("geo", {})
    if len(geo) > 400:
        for k in list(geo.keys())[: len(geo) - 400]:
            geo.pop(k, None)


# ------------------------------------------------------------------ main
def main(argv=None):
    ap = argparse.ArgumentParser(description="지금 행사 — RSS 후보 기사 Gemini 무인 자동 검증")
    ap.add_argument("--limit", type=int, default=MAX_NEW_PER_RUN, help="이번 실행에서 새로 검증할 최대 후보 수 (기본 20)")
    ap.add_argument("--merge-events", action="store_true", help="검증 결과를 docs/events.json 에 바로 병합")
    ap.add_argument("--reverify", action="store_true",
                    help="기존 통과(accepted) 항목을 새 프롬프트·새 스키마로 다시 검증한다(--limit 안에서 우선 처리)")
    ap.add_argument("--requeue-rejected", nargs="*", metavar="KIND", default=None,
                    help="탈락(rejected) 캐시 항목을 후보로 되살려 다시 검증한다(종류 생략 시 star_event·fanmeeting)")
    ap.add_argument("--prefer-star", action="store_true",
                    help="스타(팬미팅·공식 홍보 일정) 후보를 먼저, 최신 기사 순으로 고른다")
    ap.add_argument("--verbose", action="store_true", help="후보별 상세 로그")
    args = ap.parse_args(argv)

    key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not key:
        print("[warn] GEMINI_API_KEY 환경변수가 없어 자동 검증을 건너뜁니다. (exit 0 — events.json 갱신에 영향 없음)")
        return 0

    today = today_kst()
    cands = load_json(CANDIDATES_PATH, {"items": []})
    cache = load_cache()
    mstate = ModelState(order=([os.environ.get("GEMINI_MODEL")] if os.environ.get("GEMINI_MODEL") else []) + MODEL_FALLBACKS,
                        current=cache.get("model"))
    geo_state = {}

    priority_keys = set()
    prev_accepted = {}
    if args.reverify:
        # 기존 통과 항목은 지금 후보함에 남아 있지 않을 수 있으므로(후보 창이 갱신됨) 캐시에 적힌
        # 후보 정보로 가상 후보를 만들어 확실히 다시 검증한다.
        reverify_cands = []
        for k, v in list(cache.get("items", {}).items()):
            if isinstance(v, dict) and v.get("status") == "accepted":
                priority_keys.add(k)
                prev_accepted[k] = v
                cache["items"].pop(k, None)
                reverify_cands.append({
                    "kind": v.get("kind"),
                    "title": v.get("candidateTitle") or v.get("title"),
                    "source": v.get("sourceName"),
                    "publishedAt": v.get("publishedAt"),
                    "link": v.get("link"),
                    "articleCount": v.get("articleCount") or 1,
                })
        cands = {"items": reverify_cands + list(cands.get("items") or [])}
        print("재검증: 기존 통과 %d건을 새 프롬프트·새 스키마로 다시 검증합니다." % len(priority_keys))

    if args.requeue_rejected is not None:
        # 탈락 캐시 항목(예: 다중 극장 무대인사가 '장소 모호'로 탈락)을 후보로 되살려 다시 검증한다.
        rk = set(args.requeue_rejected) or {"star_event", "fanmeeting"}
        requeued = []
        for k, v in list(cache.get("items", {}).items()):
            if isinstance(v, dict) and v.get("status") == "rejected" and v.get("kind") in rk:
                priority_keys.add(k)
                cache["items"].pop(k, None)
                requeued.append({
                    "kind": v.get("kind"),
                    "title": v.get("candidateTitle") or v.get("title"),
                    "source": v.get("sourceName"),
                    "publishedAt": v.get("publishedAt"),
                    "link": v.get("link"),
                    "articleCount": v.get("articleCount") or 1,
                })
        cands = {"items": requeued + list(cands.get("items") or [])}
        print("재검증 대상 재개: 탈락 %d건(%s)을 다시 검증합니다." % (len(requeued), ", ".join(sorted(rk))))

    picks = pick_candidates(cands, cache, min(args.limit, MAX_NEW_PER_RUN), priority_keys=priority_keys,
                            prefer_star=args.prefer_star)
    total_new = sum(1 for it in (cands.get("items") or []) if it.get("kind") in CANDIDATE_KINDS
                    and it.get("link") and link_key(it.get("link")) not in cache.get("items", {}))
    print("RSS 자동 검증: 후보 %d건(신규 %d건) · 이번 처리 %d건 · 오늘(KST) %s · 캐시 %d건" % (
        len(cands.get("items") or []), total_new, len(picks), today, len(cache.get("items", {}))))

    new_ok = 0
    new_rej = 0
    new_err = 0
    aborted = None

    for idx, cand in enumerate(picks, 1):
        link = cand.get("link", "")
        lk = link_key(link)
        kind = cand.get("kind", "")
        cand_title = clean_ws(cand.get("title", ""))
        print("[%d/%d] %-10s ac=%-2s %s" % (idx, len(picks), kind, cand.get("articleCount") or 1, cand_title[:64]))

        if idx > 1:
            time.sleep(SLEEP_BETWEEN_CALLS)

        # 1) 원문 URL 해석 → 2) 본문 발췌 (실패해도 제목·발행일만으로 계속)
        art = None
        article_url = link
        try:
            resolved = resolve_article_url(link)
            if resolved:
                article_url = resolved
                art = fetch_article(resolved)
        except Exception as e:  # noqa: BLE001
            print("    [warn] 기사 수집 단계 오류: %s" % e)
        body_len = len((art or {}).get("text") or "")
        og_img = (art or {}).get("image") or ""
        print("    원문: %s (본문 %d자%s · og:image %s)" % (
            article_url[:90], body_len, "" if body_len else " — 제목만 사용", (og_img[:70] if og_img else "없음")))

        # 3) Gemini 판정
        prompt = build_prompt(cand, art, today)
        res = call_gemini(prompt, key, mstate, verbose=True)
        if not res.get("ok"):
            err = res.get("err") or ("unknown", "", "")
            kind_err = err[0]
            print("    [fail] Gemini 호출 실패: %s — %s %s" % (kind_err, err[1], err[2][:120]))
            new_err += 1
            if kind_err in ("rate_limited", "server_error"):
                aborted = kind_err
                break
            continue

        verdict = res["result"]
        article_text = ((art or {}).get("text") or "") + " " + ((art or {}).get("description") or "") + " " + cand_title
        ok, fail_reason, fields = check_gate(verdict, cand, today, article_text)
        base_item = {
            "id": "rss-" + sha1_10(lk),
            "kind": kind,
            "link": link,
            "articleUrl": article_url,
            "candidateTitle": cand_title[:140],
            "sourceName": cand.get("source"),
            "publishedAt": cand.get("publishedAt"),
            "articleCount": cand.get("articleCount") or 1,
            "checkedAt": iso_now(),
            "model": res.get("model"),
            "imageUrl": og_img,
            "verdict": {
                "isRealEvent": verdict.get("isRealEvent"),
                "isDomesticKorea": verdict.get("isDomesticKorea"),
                "category": verdict.get("category"),
                "title": verdict.get("title"),
                "startDate": verdict.get("startDate"),
                "endDate": verdict.get("endDate"),
                "venue": verdict.get("venue"),
                "region": verdict.get("region"),
                "confidence": verdict.get("confidence"),
                "genre": verdict.get("genre"),
                "reason": clean_ws(verdict.get("reason", ""))[:160],
                "cast": clean_ws(verdict.get("cast", ""))[:120],
                "price": clean_ws(verdict.get("price", ""))[:60],
                "hours": clean_ws(verdict.get("hours", ""))[:60],
            },
        }
        if not ok:
            base_item.update({"status": "rejected", "fail": fail_reason})
            cache["items"][lk] = base_item
            new_rej += 1
            print("    ✗ 탈락: %s | %s" % (fail_reason, base_item["verdict"]["reason"][:80]))
            continue

        # 4) 좌표 보강
        prev = prev_accepted.get(lk)
        if prev:
            # 재검증에서 더 좁은 날짜가 나오면, 기사가 밝힌 넓은 기간(이전 판정)을 유지한다
            if valid_date(prev.get("startDate")) and valid_date(prev.get("endDate")) \
                    and prev["startDate"] <= fields["startDate"] and prev["endDate"] >= fields["endDate"] \
                    and (prev["startDate"], prev["endDate"]) != (fields["startDate"], fields["endDate"]):
                print("      기간 유지: %s~%s (재검증 %s~%s)" % (prev["startDate"], prev["endDate"],
                                                       fields["startDate"], fields["endDate"]))
                fields["startDate"], fields["endDate"] = prev["startDate"], prev["endDate"]
            if not fields.get("cast") and prev.get("cast"):
                fields["cast"] = prev["cast"]
            if not fields.get("description") and prev.get("description"):
                fields["description"] = prev["description"]
            if not fields.get("price") and prev.get("price"):
                fields["price"] = prev["price"]
                fields["isFree"] = prev.get("isFree")
            if not fields.get("hours") and prev.get("hours"):
                fields["hours"] = prev["hours"]
            if not og_img and prev.get("imageUrl"):
                og_img = prev["imageUrl"]
                base_item["imageUrl"] = og_img
        # 새로 뽑은 가격·시간·출연자가 기사 본문에 실제로 있는지 대조(없으면 버림)
        for note in sanitize_extras(fields, (art or {}).get("text") or ""):
            print("      정리: %s → 버림" % note)
        geo = geocode(fields["venue"], fields["region"], cache, geo_state)
        base_item.update(fields)
        base_item.update({
            "status": "accepted",
            "lat": geo.get("lat"),
            "lng": geo.get("lng"),
            "geoAddress": geo.get("address") or "",
            "geoSource": geo.get("geoSource"),
        })
        if not base_item.get("address") and geo.get("address"):
            base_item["address"] = geo["address"]
        cache["items"][lk] = base_item
        new_ok += 1
        print("    ✓ 통과 [%s] %s | %s~%s | %s(%s) | %.5f,%.5f (%s)" % (
            fields["category"], fields["title"], fields["startDate"], fields["endDate"],
            fields["venue"], fields["region"], base_item["lat"] or 0, base_item["lng"] or 0,
            base_item["geoSource"]))
        print("      근거: %s" % fields["reason"])
        print("      상세: 출연=%s | 가격=%s | 시간=%s | 사진=%s" % (
            fields.get("cast") or "-", fields.get("price") or "-", fields.get("hours") or "-",
            "있음" if og_img else "없음"))

    # 모델 상태 저장
    if mstate.current:
        cache["model"] = mstate.current
    prune_cache(cache, today)
    cache["updatedAt"] = iso_now()
    save_json_atomic(CACHE_PATH, cache, indent=2)

    items = write_auto_events(cache, mstate.current or cache.get("model"), today)
    print("자동 검증 요약: 신규 통과 %d · 탈락 %d · 오류 %d%s · 모델 %s · API 호출 %d회" % (
        new_ok, new_rej, new_err, (" (%s 로 중단)" % aborted) if aborted else "",
        mstate.current or cache.get("model") or "-", mstate.calls))
    print("auto_rss_events.json: 유효 %d건 → %s" % (len(items), AUTO_EVENTS_PATH))
    for e in items:
        print("  - [%s] %s | %s~%s | %s" % (e["category"], e["title"], e["startDate"], e["endDate"], e["venue"]))

    if args.merge_events:
        merge_into_events(today)
    return 0


if __name__ == "__main__":
    sys.exit(main())

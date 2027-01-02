#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""지금 행사 — Google News RSS 기반 단기 행사 '후보' 수집기

무료 · API 키 0개. Google News RSS에서 최근 14일 기사를 모아 사람이 검수할
후보함(docs/popup_candidates.json)만 갱신한다. 수집 대상(kind)은 네 가지다.

- kind="popup"      팝업스토어 (제목·요약에 '팝업' 필수)
- kind="fanmeeting" 팬미팅·팬콘·하이터치 (제목·요약에 '팬미팅'·'팬콘'·'하이터치' 중 하나 필수)
- kind="expo"       aT센터 박람회 (제목·요약에 'aT센터' 필수, 맨몸 'aT'는 양재·서초·서울 맥락일 때만)
- kind="star_event" 공식 홍보 일정 — 영화 무대인사·GV·시사회·팬사인회·쇼케이스·포토월·제작발표회·북토크·토크쇼
  (제목·요약에 해당 낱말 중 하나 필수. 'GV'는 단어 경계(\bGV\b, 'CGV' 오탐 방지). 비공식 목격담·사생활·열애설 제외)

- docs/events.json 은 절대 건드리지 않는다. (후보가 바로 서비스에 섞이지 않도록)
- 기존 popup_curated.json · docs/events.json 에 이미 있는 행사명과 겹치는 기사는 제외.
- 기간/장소 힌트는 제목·요약에 실제로 적힌 경우에만 저장하고, 없으면 null.
- 이미 끝난 행사 후기(성료·폐막·종료·마무리·마감 등)와 취소·불참된 일정은 제외.
- 같은 행사를 다룬 여러 언론사 기사는 하나로 묶어 대표 1건만 남기고 articleCount 로 건수를 기록.
"""

import html
import json
import os
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
BASE = os.path.dirname(os.path.abspath(__file__))
OUT_PATH = os.environ.get("POPUP_CANDIDATES_OUT", os.path.join(BASE, "docs", "popup_candidates.json"))
CURATED_PATH = os.path.join(BASE, "popup_curated.json")
EVENTS_PATH = os.path.join(BASE, "docs", "events.json")

USER_AGENT = "EventPopupRSS/1.0 (news reader; contact: yongun24@gmail.com)"
TIMEOUT = 25
SLEEP_BETWEEN_QUERIES = 1.2

KINDS = ("popup", "fanmeeting", "expo", "star_event")
KIND_LABEL = {"popup": "팝업", "fanmeeting": "팬미팅", "expo": "aT센터 박람회", "star_event": "공식 홍보 일정"}

# (kind, Google News 검색어) — kind 별로 필터·클러스터링을 따로 적용한다.
QUERIES = [
    ("popup", "성수 팝업스토어 when:14d"),
    ("popup", "더현대 서울 팝업 when:14d"),
    ("popup", "잠실 롯데 팝업스토어 when:14d"),
    ("popup", "서울 팝업스토어 오픈 when:14d"),
    ("popup", "코엑스 팝업스토어 when:14d"),
    ("fanmeeting", "팬미팅 개최 when:14d"),
    ("fanmeeting", "K팝 팬미팅 서울 when:14d"),
    ("fanmeeting", "아이돌 팬미팅 예매 when:14d"),
    # 2027-01-02 스타 확장 — 앞으로 열릴 팬미팅·팬콘·하이터치 예고
    ("fanmeeting", "팬콘 개최 when:14d"),
    ("fanmeeting", "팬미팅 티켓 오픈 when:14d"),
    ("fanmeeting", "팬미팅 예매 when:14d"),
    ("fanmeeting", "하이터치회 when:14d"),
    ("expo", "aT센터 박람회 when:14d"),
    ("expo", "양재 aT센터 전시 when:14d"),
    ("star_event", "영화 무대인사 일정 when:14d"),
    ("star_event", "팬사인회 개최 서울 when:14d"),
    ("star_event", "쇼케이스 포토월 행사 when:14d"),
    # 2027-01-02 스타 확장 — 무대인사 확정·GV·시사회·북토크·토크쇼·제작발표회·쇼케이스 예고
    ("star_event", "무대인사 확정 when:14d"),
    ("star_event", "관객과의 대화 GV when:14d"),
    ("star_event", "GV 시사회 when:14d"),
    ("star_event", "쇼케이스 개최 when:14d"),
    ("star_event", "팬사인회 개최 when:14d"),
    ("star_event", "북토크 개최 when:14d"),
    ("star_event", "토크쇼 개최 when:14d"),
    ("star_event", "제작발표회 개최 when:14d"),
]

# ---------------------------------------------------------------- 장소 힌트
# (표준 라벨, [표현들...]) — 글에 실제로 등장한 표현만 그대로 매핑한다.
PLACE_RULES = [
    ("성수", ["성수", "성수동"]),
    ("더현대", ["더현대", "더 현대"]),
    ("잠실", ["잠실", "롯데월드몰", "롯데월드타워", "롯데백화점 잠실"]),
    ("코엑스", ["코엑스", "COEX", "코엑스몰"]),
    ("강남", ["강남", "강남역", "신사", "압구정", "청담", "가로수길"]),
    ("명동", ["명동"]),
    ("홍대", ["홍대", "연남", "합정", "상수"]),
    ("용산", ["용산", "아이파크몰", "용리단길"]),
    ("여의도", ["여의도", "IFC몰"]),
    ("건대", ["건대", "커먼그라운드"]),
    ("한남", ["한남", "이태원"]),
    ("동대문", ["DDP", "동대문"]),
    ("마곡", ["마곡"]),
    ("왕십리", ["왕십리"]),
    ("신촌", ["신촌"]),
    ("종로", ["종로", "광화문"]),
    ("판교", ["판교"]),
    ("분당", ["분당", "정자"]),
    ("수원", ["수원"]),
    ("일산", ["일산", "킨텍스"]),
    ("인천", ["인천", "송도"]),
    ("부산", ["부산", "해운대", "서면", "광안리"]),
    ("대구", ["대구"]),
    ("광주", ["광주"]),
    ("대전", ["대전"]),
]


def _compile_place_rules():
    rules = []
    for label, variants in PLACE_RULES:
        pats = []
        for v in variants:
            esc = re.escape(v)
            if re.fullmatch(r"[A-Za-z0-9]+", v):
                pats.append(re.compile(r"(?<![A-Za-z])" + esc + r"(?![A-Za-z])", re.IGNORECASE))
            else:
                pats.append(re.compile(esc))
        rules.append((label, pats))
    return rules


PLACE_COMPILED = _compile_place_rules()


def extract_place_hint(text):
    """글에 실제로 등장한 장소 표현 중 가장 먼저 나오는 것을 표준 라벨로 반환. 없으면 None."""
    if not text:
        return None
    best = None  # (pos, order, label)
    for order, (label, pats) in enumerate(PLACE_COMPILED):
        for p in pats:
            m = p.search(text)
            if m:
                cand = (m.start(), order, label)
                if best is None or cand < best:
                    best = cand
    return best[2] if best else None


# ---------------------------------------------------------------- 기간 힌트
_MONTH_RANGE = re.compile(
    r"(?:20\d{2}년\s*)?\d{1,2}\s*월\s*\d{1,2}\s*일"
    r"(?:\s*\([^)]{1,8}\))?"
    r"\s*(?:부터)?\s*[~∼～–—\-]\s*"
    r"(?:(?:20\d{2}년\s*)?\d{1,2}\s*월\s*)?\d{1,2}\s*일(?:\s*\([^)]{1,8}\))?(?:\s*까지)?"
)
_MONTH_SINGLE = re.compile(
    r"(?:20\d{2}년\s*)?\d{1,2}\s*월\s*\d{1,2}\s*일(?:\s*\([^)]{1,8}\))?\s*(?:까지|부터)"
)
# "12월 25~29일" 처럼 월을 한 번만 쓰고 일 범위를 이어 붙인 표기
_MONTH_RANGE_SHORT = re.compile(
    r"(?:20\d{2}년\s*)?\d{1,2}\s*월\s*\d{1,2}\s*일?"
    r"(?:\s*\([^)]{1,8}\))?\s*[~∼～–—\-]\s*\d{1,2}\s*일(?:\s*\([^)]{1,8}\))?(?:\s*까지)?"
)
_DOT_RANGE = re.compile(
    r"(?<![\d.])(?:20\d{2}\.\s*)?\d{1,2}\.\s*\d{1,2}\.?(?:\s*\([^)]{1,8}\))?"
    r"\s*[~∼～–—\-]\s*(?:20\d{2}\.\s*)?\d{1,2}\.\s*\d{1,2}\.?"
)
_SLASH_RANGE = re.compile(
    r"(?<![\d/])\d{1,2}/\s*\d{1,2}\s*[~∼～–—\-]\s*\d{1,2}/\s*\d{1,2}(?![\d/])"
)


def _valid_month_day(m):
    """정규식 매치 안의 월·일 숫자가 실제 달력 범위(월 1~12, 일 1~31)인지 대략 확인."""
    nums = [int(x) for x in re.findall(r"\d+", m)]
    # 앞의 4자리 연도는 제외
    nums = [n for n in nums if not (2000 <= n <= 2099)]
    if not nums:
        return False
    # '2027.1.5' 처럼 연도가 점 표기로 붙은 경우 연도를 떼고 본다
    m = re.sub(r"(?<!\d)20\d{2}\.\s*", "", m)
    months = []
    days = []
    # '월'/'일' 표기가 있으면 그 앞 숫자를 각각 월/일로 본다.
    for mm in re.finditer(r"(\d{1,2})\s*월\s*(\d{1,2})\s*일?", m):
        months.append(int(mm.group(1)))
        days.append(int(mm.group(2)))
    # "12월 25~29일" → 끝 일자도 확인
    for mm in re.finditer(r"[~∼～–—\-]\s*(\d{1,2})\s*일", m):
        days.append(int(mm.group(1)))
    if not months and "." in m:
        for mm in re.finditer(r"(\d{1,2})\.\s*(\d{1,2})", m):
            months.append(int(mm.group(1)))
            days.append(int(mm.group(2)))
    if not months and "/" in m:
        for mm in re.finditer(r"(\d{1,2})/\s*(\d{1,2})", m):
            months.append(int(mm.group(1)))
            days.append(int(mm.group(2)))
    if not months:
        # "1월 5일~19일" 처럼 두 번째에 월이 생략된 경우: 첫 숫자만 월
        m2 = re.search(r"(\d{1,2})\s*월", m)
        if m2:
            months.append(int(m2.group(1)))
    if any(not (1 <= x <= 12) for x in months):
        return False
    if any(not (1 <= x <= 31) for x in days):
        return False
    return bool(months)


def extract_date_hint(text):
    """글에 실제로 적힌 기간 표현만 뽑는다. 없으면 None."""
    if not text:
        return None
    candidates = []
    for rx in (_MONTH_RANGE, _MONTH_RANGE_SHORT, _DOT_RANGE, _SLASH_RANGE, _MONTH_SINGLE):
        m = rx.search(text)
        if m:
            candidates.append((m.start(), m.group(0)))
    for _, raw in sorted(candidates):
        snippet = re.sub(r"\s+", " ", raw).strip()
        if _valid_month_day(snippet):
            return snippet
    return None


# ---------------------------------------------------------------- 중복 제거
_TAG_RE = re.compile(r"<[^>]+>")


def strip_html(s):
    return re.sub(r"\s+", " ", html.unescape(_TAG_RE.sub(" ", s or ""))).strip()


def norm_name(s):
    """행사명 정규화 — 유니코드 NFC, 소문자, 공백·문장부호·기호 제거."""
    s = unicodedata.normalize("NFC", s or "").lower()
    return re.sub(r"[^0-9a-z가-힣]+", "", s)


_GENERIC_WORDS = ("팝업스토어", "팝업스토어", "팝스토어", "팝업", "스토어")


def core_name(norm):
    """'…팝업스토어' 같은 일반 단어를 뺀 고유 행사명(정규화). 너무 짧으면 빈 문자열."""
    s = norm
    for g in _GENERIC_WORDS:
        s = s.replace(g, "")
    return s if len(s) >= 4 else ""


def _common_prefix_len(a, b):
    n = min(len(a), len(b))
    i = 0
    while i < n and a[i] == b[i]:
        i += 1
    return i


def load_existing_names():
    names = []
    try:
        with open(CURATED_PATH, encoding="utf-8") as f:
            cur = json.load(f)
        for it in cur.get("items", []):
            t = it.get("title")
            if t:
                names.append(t)
    except Exception as e:
        print("  [warn] popup_curated.json 읽기 실패:", e)
    try:
        with open(EVENTS_PATH, encoding="utf-8") as f:
            ev = json.load(f)
        for it in ev.get("events", []):
            t = it.get("title")
            if t:
                names.append(t)
    except Exception as e:
        print("  [warn] docs/events.json 읽기 실패:", e)
    out = []
    seen = set()
    for t in names:
        n = norm_name(t)
        if len(n) >= 4 and n not in seen:
            seen.add(n)
            out.append(n)
        c = core_name(n)
        if c and c not in seen:
            seen.add(c)
            out.append(c)
    return out


# ---------------------------------------------------------------- kind 필터
_AT_TOKEN = re.compile(r"(?<![A-Za-z])aT(?![A-Za-z])")
_AT_CENTER = re.compile(r"[aA][tT]\s*센터")
_AT_PLACE = re.compile(r"양재|서초|서울")
FANMEETING_TERMS = ("팬미팅", "팬콘", "하이터치")
STAR_EVENT_TERMS = ("무대인사", "팬사인회", "쇼케이스", "포토월", "제작발표회", "관객과의 대화",
                    "북토크", "토크쇼", "하이터치", "시사회")
# 'GV'는 단어 경계로만 — 'CGV' 같은 영화관 브랜드에 걸리지 않게 한다.
STAR_GV_RE = re.compile(r"(?<![A-Za-z])GV(?![A-Za-z])")


def matches_kind(kind, text):
    """검색어와 무관하게 섞여 들어온 기사 중 이 kind 의 행사가 맞는지 본다."""
    if kind == "popup":
        return "팝업" in text
    if kind == "fanmeeting":
        flat = text.replace(" ", "")  # '팬 미팅' 표기도 잡는다
        return any(k in flat for k in FANMEETING_TERMS)  # 팬미팅·팬콘·하이터치
    if kind == "expo":
        if _AT_CENTER.search(text):
            return True
        # 'aT'만 있는 기사는 양재·서초·서울 같은 위치 맥락이 함께 있을 때만 aT센터 행사로 본다.
        # (농수산식품유통공사 aT의 해외 박람회 참가·인사 기사 같은 노이즈 제외)
        return bool(_AT_TOKEN.search(text)) and bool(_AT_PLACE.search(text))
    if kind == "star_event":
        # 연예인의 공식 홍보 일정만 — 무대인사·GV·시사회·팬사인회·쇼케이스·포토월·제작발표회·북토크·토크쇼.
        return any(k in text for k in STAR_EVENT_TERMS) or bool(STAR_GV_RE.search(text))
    return False


# ---------------------------------------------------------------- 해외 일정 제외 (fanmeeting · star_event)
# 국내 팬미팅·무대인사만 후보함에 남기도록 일본·중화권·동남아·북미·중남미·유럽 등
# 해외 일정은 kind 가 fanmeeting / star_event 일 때만 걸러낸다.
OVERSEAS_KINDS = ("fanmeeting", "star_event")
OVERSEAS_WORDS = (
    "일본", "도쿄", "동경", "오사카", "교토", "나고야", "후쿠오카", "삿포로", "요코하마",
    "대만", "타이베이", "가오슝", "마카오", "홍콩", "베이징", "상하이", "광저우", "칭다오", "중국",
    "동남아", "북미", "중남미", "남미", "유럽", "미국", "캐나다", "멕시코", "브라질",
    "영국", "프랑스", "독일", "스페인", "이탈리아", "호주", "뉴질랜드",
    "태국", "방콕", "베트남", "하노이", "호치민", "필리핀", "마닐라",
    "인도네시아", "자카르타", "말레이시아", "쿠알라룸푸르", "싱가포르", "두바이", "사우디",
    "월드투어", "월드 투어", "아시아 투어", "글로벌 투어", "열도",
)
OVERSEAS_RE = re.compile(
    r"(?:월드|글로벌|아시아)\s*(?:단독\s*)?(?:팬미팅|팬콘|콘서트|공연)?\s*(?:투어|순회)"
    r"|(?<![0-9A-Za-z])日\s*(?:단독|팬|투어|오사카|도쿄|콘서트)"
    # 단어로 쓴 日(일본) — '日 첫 쇼케이스', '日 3개 도시' 같은 표현
    r"|(?<![0-9A-Za-z가-힣])日(?![0-9A-Za-z가-힣])"
)


def overseas_reason(text):
    """해외 일정이면 그 근거 낱말(예: '도쿄', '아시아 단독 팬미팅 투어')을, 국내 일정이면 None."""
    t = text or ""
    for w in OVERSEAS_WORDS:
        if w in t:
            return w
    m = OVERSEAS_RE.search(t)
    return m.group(0) if m else None


# ---------------------------------------------------------------- 끝난 행사 제외
# 이미 끝난 행사 후기(성료·폐막·종료·마무리…), 취소·불참된 일정, 다녀온 뒤의 동원 후기 표현.
_ENDED_WORDS = (
    "성료", "성황리", "폐막", "막을 내렸", "막을 내린", "막 내렸", "막 내려",
    "종료", "마무리", "끝났", "끝을 냈다", "끝냈다",
    "다녀갔다", "다녀간", "찾았다", "몰렸다", "몰리며", "방문했다",
    # 공식 홍보 일정이라도 비공식 사생활·목격담·열애설, 사건·사고 기사는 넣지 않는다.
    "목격", "열애", "사생활", "난투극", "몸싸움",
)
# '예매 마감'·'선착순 마감'·'마감 임박'은 행사가 끝난 게 아니라 접수·판매가 닫힌 것.
_MAGAM_OK_PREV = ("예매", "예약", "신청", "접수", "판매", "선착순", "조기", "사전")
_MAGAM_OK_NEXT = ("임박",)


def ended_reason(text):
    """이미 끝났거나 열리지 않는 행사 기사면 그 근거 낱말을, 아니면 None."""
    t = text or ""
    for w in _ENDED_WORDS:
        if w in t:
            return w
    for w in ("취소", "불참"):
        if w in t and not any(k in t for k in ("다시 연", "다시 열", "재개", "재오픈")):
            return w
    for m in re.finditer("마감", t):
        prev = t[max(0, m.start() - 4):m.start()]
        nxt = t[m.end():m.end() + 2]
        if any(p in prev for p in _MAGAM_OK_PREV) or any(x in nxt for x in _MAGAM_OK_NEXT):
            continue
        return "마감"
    return None


# ---------------------------------------------------------------- 같은 행사 기사 묶기
# 언론사마다 제목만 바꿔 쓴 같은 행사 기사를 하나로 묶어 대표 1건만 남긴다.
# (관련 기사 수 articleCount 는 화제성 지표로 쓴다 — 예: 젠틀몬스터 10건 → 대표 1건, articleCount 10)
_TOKEN_RE = re.compile(r"[^0-9a-z가-힣]+")
_NUMBER_TOKEN = re.compile(r"\d+(?:월|일|년|분기|회|주년|번째|명|곳|개|시|차|만원|억|조)?")

# 행사·기사 어디에나 붙는 말 — 같은 행사를 다루는지 판단할 때 변별력이 없어 뺀다.
_GENERIC_TOKENS = frozenset("""
팝업 팝업스토어 팝스토어 스토어 개최 오픈 개점 개장 열어 열었다 연다 열린다 열리고 진행 운영 체험
예고 출격 선보여 선봬 공개 확정 예정 출시 협업 컬렉션 출점 채비 공략 접점 확대 마케팅 행사 방문
포토 르포 단독 국내 국내외 최초 첫 새로운 새 신규 새해 신년 연말 크리스마스 겨울 올해 내년 오늘
이번 내달 만에 번째 앞두고 이어 돌연 공식 글로벌 최대 역대 연속 데뷔 기념 기념일 무료 판매 인기
팬덤 팬 팬들 공연 도시 국가 한국 코리아 아시아 월드투어 투어 해외 중남미 북미 유럽 미국 일본
도쿄 오사카 마카오 타이베이 베이징 홍콩 방콕 마닐라 자카르타 이벤트 기간 동안 관련 소식 전망
리스트 목록 총정리 추천 정리 모음 개막 세일 할인 행사장 소비자 고객 브랜드 제품 신제품 출시 기념
한정 판매량 돌파 기록 돌풍 신드롬 인파 풍성 이색 특별 특수 발표 공고 참가
팬미팅 팬미팅도 팬미팅서 팬미팅에 무대인사 팬사인회 쇼케이스 포토월 제작발표회
일정 영화 개봉 시사회 배우 가수 현장 참석 전국 순회 감독 주연 출연 기자 종합 영상 인터뷰
극장판 백화점 본점 지점 매장
""".split())

# 동네 이름 — 같은 동네에서 다른 팝업이 흔해 '같은 행사'의 근거로 쓰지 않는다.
_DISTRICT_TOKENS = frozenset("""
서울 서울에 서울서 서울의 성수 성수에 성수동 성수서 잠실 잠실서 용산 명동 홍대 연남 합정 상수 강남
강남역 신사 압구정 청담 가로수길 건대 한남 이태원 동대문 마곡 왕십리 신촌 종로 광화문 판교 분당
정자 수원 일산 킨텍스 인천 송도 부산 해운대 서면 광안리 대구 광주 대전 양재 서초
""".split())

# 특정 건물·몰·백화점 이름 — 같은 브랜드 기사끼리 한 번 더 묶어 주는 보조 근거로만 쓴다.
# 표기가 조금씩 다른 이름은 하나로 모은다(롯데백화점·롯데百·롯데월드몰·롯데 에비뉴엘 → '롯데').
_VENUE_ALIASES = {
    "롯데": "롯데", "롯데백화점": "롯데", "롯데百": "롯데", "롯데에비뉴엘": "롯데", "에비뉴엘": "롯데",
    "롯데월드몰": "롯데", "롯데월드타워": "롯데", "롯데잠실점": "롯데", "롯데몰": "롯데", "잠실점": "롯데",
    "더현대": "더현대", "더현대서울": "더현대",
    "현대백화점": "현대백화점", "아이파크몰": "아이파크몰", "신세계": "신세계",
    "스타필드": "스타필드", "스타필드하남": "스타필드",
    "코엑스": "코엑스", "코엑스몰": "코엑스", "타임스퀘어": "타임스퀘어", "파미에스테이션": "파미에스테이션",
}
_VENUE_TOKENS = frozenset(_VENUE_ALIASES.values())
_FILLER_TOKENS = _GENERIC_TOKENS | _DISTRICT_TOKENS

# 제목에 붙는 조사 꾼리 — '잠실에'·'팝업까지'·'더현대서울서' 같은 표기를 기본형으로 돌려 본다.
_PARTICLE_SUFFIXES = (
    "에서는", "에서도", "으로는", "에서", "으로", "까지", "부터", "에는", "에도",
    "에", "서", "의", "은", "는", "을", "를", "과", "와", "도", "만", "로",
)


def _base_forms(t):
    forms = [t]
    for suf in _PARTICLE_SUFFIXES:
        if len(t) > len(suf) + 1 and t.endswith(suf):
            forms.append(t[:-len(suf)])
    return forms


def title_tokens(title):
    """제목 → 비교용 정규화 토큰 목록(일반어·동네·숫자 제외, 장소 이름은 하나로 통일)."""
    s = unicodedata.normalize("NFC", title or "").lower()
    out = []
    for t in _TOKEN_RE.sub(" ", s).split():
        if len(t) < 2 or _NUMBER_TOKEN.fullmatch(t):
            continue
        forms = _base_forms(t)
        if any(f in _FILLER_TOKENS for f in forms):
            continue
        venue = next((_VENUE_ALIASES[f] for f in forms if f in _VENUE_ALIASES), None)
        out.append(venue or t)
    return out


def _jaccard(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _containment(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


def same_event(a, b):
    """두 제목이 같은 행사를 다룬 기사로 보이는지.

    - 정규화 토큰 자카드 0.4 이상, 또는 토큰 2개 이상 겹치며 포함도 0.6 이상
    - 고유 낱말(브랜드·인물·행사명) 2개 이상 공유
    - 고유 낱말 1개 + 같은 장소(몰·백화점) 공유
    - 두 제목 모두 같은 고유 낱말로 시작 (예: '젠틀몬스터, …')
    """
    ta, tb = a["_tokens"], b["_tokens"]
    inter = ta & tb
    if not inter:
        return False
    anchors = inter - _VENUE_TOKENS
    venues = inter & _VENUE_TOKENS
    if _jaccard(ta, tb) >= 0.4 or (len(inter) >= 2 and _containment(ta, tb) >= 0.6):
        return True
    if len(anchors) >= 2 or (anchors and venues):
        return True
    if a["_lead"] and a["_lead"] == b["_lead"] and a["_lead"] in anchors:
        return True
    return False


def cluster_articles(items):
    """같은 kind 안에서 같은 행사 기사를 하나로 묶는다(전이 포함 union-find)."""
    for it in items:
        toks = title_tokens(it["title"])
        it["_tokens"] = set(toks)
        it["_lead"] = toks[0] if toks else None
    parent = list(range(len(items)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if items[i]["kind"] != items[j]["kind"]:
                continue
            if same_event(items[i], items[j]):
                ri, rj = find(i), find(j)
                if ri != rj:
                    parent[rj] = ri
    groups = {}
    for i, it in enumerate(items):
        groups.setdefault(find(i), []).append(it)
    return list(groups.values())


def _info_score(it):
    """대표 기사 고르기 — 제목이 담은 정보량(길이·숫자·기간·장소 힌트)."""
    t = it["title"]
    score = min(len(t), 90)
    score += 8 * len(re.findall(r"\d+", t))
    if it.get("dateHint"):
        score += 12
    if it.get("placeHint"):
        score += 6
    return score


def pick_representative(group):
    """묶인 기사 중 가장 최신이면서 정보가 많은 1건."""
    times = []
    for it in group:
        try:
            times.append(datetime.fromisoformat(it["publishedAt"]))
        except Exception:
            pass
    newest = max(times) if times else None

    def key(it):
        bonus = 0.0
        if newest is not None:
            try:
                age_h = max(0.0, (newest - datetime.fromisoformat(it["publishedAt"])).total_seconds() / 3600.0)
                bonus = 30.0 * max(0.0, 1.0 - age_h / 336.0)  # 14일 창 안에서 0~30점
            except Exception:
                bonus = 0.0
        return (_info_score(it) + bonus, it.get("publishedAt") or "")

    return max(group, key=key)


def matches_existing(cand_norm, existing_norms):
    """정규화 4자+ 부분 매칭(양방향) 또는 접두 매칭이면 True."""
    if len(cand_norm) < 4:
        return False
    for ex in existing_norms:
        # 부분 매칭: 기존 행사명이 기사 제목 안에, 또는 그 반대
        if ex in cand_norm or cand_norm in ex:
            return True
        # 접두 매칭: 앞부분이 충분히 겹치면 같은 행사로 본다
        cp = _common_prefix_len(cand_norm, ex)
        if cp >= 4 and cp >= 0.6 * min(len(cand_norm), len(ex)):
            return True
    return False


# ---------------------------------------------------------------- RSS
def fetch_rss(query):
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": query, "hl": "ko", "gl": "KR", "ceid": "KR:ko"}
    )
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/xml;q=0.9, */*;q=0.8"})
    last_err = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                data = resp.read()
            if resp.status != 200:
                raise RuntimeError("HTTP %s" % resp.status)
            return ET.fromstring(data)
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(1.5 * (attempt + 1))
    raise last_err


def parse_pub_date(s):
    try:
        dt = datetime.strptime((s or "").strip(), "%a, %d %b %Y %H:%M:%S %Z")
        return dt.replace(tzinfo=timezone.utc).astimezone(KST)
    except Exception:
        try:
            dt = datetime.fromisoformat((s or "").strip())
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(KST)
        except Exception:
            return None


def clean_source(source):
    """Google News 가 source 이름 대신 도메인을 줄 때가 있어 보기 좋게 다듬는다."""
    s = strip_html(source)
    if not s or " " in s:
        return s
    if re.match(r"^(https?://|www\.)", s, re.IGNORECASE):
        s = re.sub(r"^https?://", "", s, flags=re.IGNORECASE)
        s = re.sub(r"^www\.", "", s, flags=re.IGNORECASE)
        s = s.strip("/")
    return s


def clean_title(title, source):
    t = strip_html(title)
    if source:
        for sep in (" - ", " – ", " — ", " | "):
            suffix = sep + source
            if t.endswith(suffix):
                t = t[: -len(suffix)].strip()
                break
    # source 가 도메인일 때 ' - https://www.ooo.co.kr/' 처럼 남는 언론사 주소 꼬리 제거
    t = re.sub(
        r"\s[-–—|]\s*(?:https?://\S+|www\.\S+|[\w-]+(?:\.[\w-]+)*\.(?:com|net|org|kr)|[\w-]+\.co\.kr)/?\s*$",
        "",
        t,
        flags=re.IGNORECASE,
    ).strip()
    return t


def collect():
    existing = load_existing_names()
    print("기존 행사명 %d개 로드 (popup_curated.json + docs/events.json)" % len(existing))

    seen_links = set()
    seen_titles = set()
    items = []
    ok_queries = 0
    failed_queries = []
    dropped_ended = 0
    dropped_overseas = 0

    for qi, (kind, query) in enumerate(QUERIES):
        if qi:
            time.sleep(SLEEP_BETWEEN_QUERIES)
        try:
            root = fetch_rss(query)
        except Exception as e:  # noqa: BLE001
            failed_queries.append((query, str(e)))
            print("  [fail] %s → %s" % (query, e))
            continue
        ok_queries += 1
        raw_items = root.findall(".//item")
        kept = 0
        for it in raw_items:
            title_raw = it.findtext("title") or ""
            link = (it.findtext("link") or "").strip()
            desc_raw = it.findtext("description") or ""
            src_el = it.find("source")
            source = clean_source(src_el.text if src_el is not None else "")
            title = clean_title(title_raw, source)
            summary = strip_html(desc_raw)

            if not link or not title:
                continue
            text = title + " " + summary
            if not matches_kind(kind, text):
                continue
            # 이미 끝난 행사 후기·취소된 일정은 후보에서 뺀다.
            if ended_reason(text):
                dropped_ended += 1
                continue
            # 팬미팅·공식 홍보 일정은 국내 일정만 남긴다(일본·중화권·북미·중남미·유럽·아시아 투어 등 제외).
            if kind in OVERSEAS_KINDS and overseas_reason(text):
                dropped_overseas += 1
                continue
            link_key = link.split("?oc=")[0].rstrip("/")
            title_key = norm_name(title)
            if link_key in seen_links or title_key in seen_titles:
                continue
            if matches_existing(title_key, existing):
                continue

            pub = parse_pub_date(it.findtext("pubDate") or "")
            place_hint = extract_place_hint(text)
            date_hint = extract_date_hint(text)

            seen_links.add(link_key)
            seen_titles.add(title_key)
            kept += 1
            items.append(
                {
                    "kind": kind,
                    "title": title,
                    "source": source or None,
                    "publishedAt": pub.isoformat(timespec="seconds") if pub else None,
                    "link": link,
                    "query": query,
                    "placeHint": place_hint,
                    "dateHint": date_hint,
                }
            )
        print("  [%-10s] %-30s → 기사 %d건 중 신규 후보 %d건" % (kind, query, len(raw_items), kept))

    if ok_queries == 0:
        print("모든 Google News RSS 쿼리 실패 — 기존 후보 파일을 유지합니다.", file=sys.stderr)
        for q, e in failed_queries:
            print("  - %s: %s" % (q, e), file=sys.stderr)
        return 1

    # 최신 기사 우선
    items.sort(key=lambda x: (x.get("publishedAt") or ""), reverse=True)

    # 같은 행사를 다룬 여러 언론사 기사 → 대표 1건 + articleCount
    final = []
    for group in cluster_articles(items):
        rep = pick_representative(group)
        rep["articleCount"] = len(group)
        for k in ("_tokens", "_lead"):
            rep.pop(k, None)
        final.append(rep)
    final.sort(key=lambda x: (x.get("publishedAt") or ""), reverse=True)
    counts = {k: sum(1 for it in final if it["kind"] == k) for k in KINDS}

    payload = {
        "updatedAt": datetime.now(KST).isoformat(timespec="seconds"),
        "count": len(final),
        "counts": counts,
        "items": final,
    }
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    tmp_path = OUT_PATH + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp_path, OUT_PATH)
    print(
        "필터: 끝난 행사·취소 기사 %d건 · 해외 일정 %d건 제외 / 중복 묶기: 기사 %d건 → 대표 %d건 %s"
        % (dropped_ended, dropped_overseas, len(items), len(final), counts)
    )
    print("저장: %s (%d건, 성공 쿼리 %d/%d)" % (OUT_PATH, len(final), ok_queries, len(QUERIES)))
    if failed_queries:
        print("실패 쿼리 %d개: %s" % (len(failed_queries), ", ".join(q for q, _ in failed_queries)))
    return 0


if __name__ == "__main__":
    sys.exit(collect())

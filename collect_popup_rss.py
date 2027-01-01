#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""지금 행사 — Google News RSS 기반 팝업스토어 '후보' 수집기

무료 · API 키 0개. Google News RSS에서 최근 14일 팝업스토어 관련 기사를 모아
사람이 검수할 후보함(docs/popup_candidates.json)만 갱신한다.

- docs/events.json 은 절대 건드리지 않는다. (후보가 바로 서비스에 섞이지 않도록)
- 기존 popup_curated.json · docs/events.json 에 이미 있는 행사명과 겹치는 기사는 제외.
- 기간/장소 힌트는 제목·요약에 실제로 적힌 경우에만 저장하고, 없으면 null.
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

QUERIES = [
    "성수 팝업스토어 when:14d",
    "더현대 서울 팝업 when:14d",
    "잠실 롯데 팝업스토어 when:14d",
    "서울 팝업스토어 오픈 when:14d",
    "코엑스 팝업스토어 when:14d",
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
    return t


def collect():
    existing = load_existing_names()
    print("기존 행사명 %d개 로드 (popup_curated.json + docs/events.json)" % len(existing))

    seen_links = set()
    seen_titles = set()
    items = []
    ok_queries = 0
    failed_queries = []

    for qi, query in enumerate(QUERIES):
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

            text = title + " " + summary
            if "팝업" not in text:
                continue
            if not link or not title:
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
                    "title": title,
                    "source": source or None,
                    "publishedAt": pub.isoformat(timespec="seconds") if pub else None,
                    "link": link,
                    "query": query,
                    "placeHint": place_hint,
                    "dateHint": date_hint,
                }
            )
        print("  %-32s → 기사 %d건 중 신규 후보 %d건" % (query, len(raw_items), kept))

    if ok_queries == 0:
        print("모든 Google News RSS 쿼리 실패 — 기존 후보 파일을 유지합니다.", file=sys.stderr)
        for q, e in failed_queries:
            print("  - %s: %s" % (q, e), file=sys.stderr)
        return 1

    # 최신 기사 우선
    items.sort(key=lambda x: (x.get("publishedAt") or ""), reverse=True)

    payload = {
        "updatedAt": datetime.now(KST).isoformat(timespec="seconds"),
        "count": len(items),
        "items": items,
    }
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    tmp_path = OUT_PATH + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp_path, OUT_PATH)
    print("저장: %s (%d건, 성공 쿼리 %d/%d)" % (OUT_PATH, len(items), ok_queries, len(QUERIES)))
    if failed_queries:
        print("실패 쿼리 %d개: %s" % (len(failed_queries), ", ".join(q for q, _ in failed_queries)))
    return 0


if __name__ == "__main__":
    sys.exit(collect())

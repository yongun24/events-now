#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""3호 앱(지금 행사) 프로토타입용 events.json 수집 스크립트.

수집원
  1) 한국관광공사 TourAPI (KorService2/searchFestival2 + detailIntro2)   -- DATA_GO_KR_API_KEY
  2) KOPIS 공연예술통합전산망 (pblprfr 목록 + 상세)                        -- KOPIS_API_KEY
  3) 서울문화포털 문화행사 목록(서울 열린데이터광장 culturalEventInfo의 원천 시스템) -- 키 없이 HTTPS
       * 서울 열린데이터광장 OpenAPI는 http://openapi.seoul.go.kr:8088 전용(https 미지원)이고
         이 작업 셸은 8088 포트가 막혀 있어, 같은 원천 데이터를 제공하는 서울문화포털 목록/상세를 사용.
  4) KINTEX 공식 일정(엑셀 다운로드 + 캘린더 JSON)
  5) COEX 공식 행사 일정(HTML 목록)
  6) 팝업스토어 수동 큐레이션(popup_curated.json) -- 언론 보도·공식 안내로 기간·장소를
     확인한 건만 담은 파일. 공식 API가 없어 자동 수집되지 않는다.
  7) 뉴스 검증(자동) — Gemini 무인 검증을 통과한 RSS 후보(docs/auto_rss_events.json).
     enrich_rss_gemini.py 가 만들며, 오늘(KST) 이후에 끝나는 항목만 events.json 에 병합한다.

API 키 값은 어떤 파일에도 쓰지 않는다(환경변수로만 읽는다).
"""
import os, re, sys, json, time, html, hashlib, urllib.request, urllib.parse, urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta

import enrich_details as ED

BASE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(BASE, "raw")
os.makedirs(RAW, exist_ok=True)
OUT = os.environ.get("EVENTS_OUT") or os.path.join(BASE, "docs", "events.json")

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
KOPIS_UA = "Mozilla/5.0 (compatible; EventCollector/1.0)"

KST = timezone(timedelta(hours=9))
_NOW_KST = datetime.now(KST)
TODAY = _NOW_KST.strftime("%Y-%m-%d")
# 수집 창: 실행일(KST) 오늘부터 90일 뒤까지 — 날짜를 코드에 박아 두면 그 기간이 지난 뒤 무인 갱신이 멈춘다.
WINDOW_DAYS = 90
WINDOW_START = TODAY
WINDOW_END = (_NOW_KST.date() + timedelta(days=WINDOW_DAYS)).strftime("%Y-%m-%d")
WINDOW_START_C = WINDOW_START.replace("-", "")          # 20270102 (TourAPI·KOPIS YYYYMMDD)
WINDOW_END_C = WINDOW_END.replace("-", "")
WINDOW_START_DOT = WINDOW_START.replace("-", ".")       # 2027.01.02 (COEX)
WINDOW_END_NEXT_DOT = (_NOW_KST.date() + timedelta(days=WINDOW_DAYS + 1)).strftime("%Y.%m.%d")
WINDOW_START_YM = WINDOW_START[:7].replace("-", "")     # 202701 (KINTEX)
WINDOW_END_YM = WINDOW_END[:7].replace("-", "")


def window_months():
    """수집 창이 걸치는 연월(YYYYMM) 목록 — KINTEX 캘린더 조회용."""
    y, m = int(WINDOW_START[:4]), int(WINDOW_START[5:7])
    ey, em = int(WINDOW_END[:4]), int(WINDOW_END[5:7])
    out = []
    while (y, m) <= (ey, em):
        out.append("%04d%02d" % (y, m))
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return out


def kintex_list_cache_name(st):
    """KINTEX 공식 행사 목록(list.do) 캐시 파일 이름 — enrich_images.py 와 같은 규칙을 쓴다."""
    return "kintex_list_%s_%s_%s.html" % (WINDOW_START.replace("-", ""), WINDOW_END.replace("-", ""), st)

# Gemini 무인 검증을 통과한 RSS 행사(뉴스 검증 자동) — docs/auto_rss_events.json
AUTO_RSS_EVENTS = os.path.join(BASE, "docs", "auto_rss_events.json")
AUTO_RSS_SOURCE = "뉴스 검증(자동)"


def cache_get(name, url, headers=None, data=None, timeout=30):
    path = os.path.join(RAW, name)
    if os.path.exists(path) and os.path.getsize(path) > 0:
        with open(path, "rb") as f:
            return f.read()
    req = urllib.request.Request(url, headers=headers or {"User-Agent": UA}, data=data)
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read()
            with open(path, "wb") as f:
                f.write(body)
            time.sleep(0.12)
            return body
        except Exception as e:  # noqa
            last = e
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"fetch failed {name}: {last}")


def ymd(d):
    return d.replace(".", "-").replace("/", "-")


def norm_date(s):
    s = (s or "").strip()
    if re.fullmatch(r"\d{8}", s):
        return f"{s[:4]}-{s[4:6]}-{s[6:]}"
    s = ymd(s)
    m = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if not m:
        return ""
    return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"


def clean_text(s):
    if s is None:
        return ""
    s = html.unescape(str(s))
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def norm_title_key(t):
    """제목 맞춤용 키: 공백·따옴표 제거, 소문자."""
    t = html.unescape(t or "")
    t = t.replace("\u2018", "'").replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')
    return re.sub(r"[\s'\"`]+", "", t).lower()


REGION_MAP = {
    "서울특별시": "서울", "서울": "서울",
    "부산광역시": "부산", "부산": "부산",
    "대구광역시": "대구", "대구": "대구",
    "인천광역시": "인천", "인천": "인천",
    "광주광역시": "광주", "광주": "광주",
    "대전광역시": "대전", "대전": "대전",
    "울산광역시": "울산", "울산": "울산",
    "세종특별자치시": "세종", "세종": "세종",
    "경기도": "경기", "경기": "경기",
    "강원특별자치도": "강원", "강원도": "강원", "강원": "강원",
    "충청북도": "충북", "충북": "충북",
    "충청남도": "충남", "충남": "충남",
    "전북특별자치도": "전북", "전라북도": "전북", "전북": "전북",
    "전라남도": "전남", "전남": "전남",
    "전남광주통합특별시": "전남광주",
    "경상북도": "경북", "경북": "경북",
    "경상남도": "경남", "경남": "경남",
    "제주특별자치도": "제주", "제주도": "제주", "제주": "제주",
}
ADDR_PREFIX = [
    ("서울", "서울"), ("부산", "부산"), ("대구", "대구"), ("인천", "인천"),
    ("광주", "광주"), ("대전", "대전"), ("울산", "울산"), ("세종", "세종"),
    ("경기도", "경기"), ("강원", "강원"), ("충청북도", "충북"), ("충북", "충북"),
    ("충청남도", "충남"), ("충남", "충남"), ("전북", "전북"), ("전라북도", "전북"),
    ("전라남도", "전남"), ("전남", "전남"), ("경상북도", "경북"), ("경북", "경북"),
    ("경상남도", "경남"), ("경남", "경남"), ("제주", "제주"),
]


def region_from_addr(addr):
    a = (addr or "").strip()
    for k, v in REGION_MAP.items():
        if a.startswith(k):
            return v
    for k, v in ADDR_PREFIX:
        if a.startswith(k):
            return v
    return "기타"


def tight(s):
    """비교용: 공백·구두점 제거."""
    return re.sub(r"[\s\(\)\[\]·,~\-–—/]+", "", s or "").lower()


def tour_address(addr1, addr2, venue):
    """TourAPI addr1 + addr2. addr2가 장소명을 그대로 반복하면 붙이지 않는다."""
    a1 = clean_text(addr1)
    a2 = clean_text(addr2)
    if not a1:
        return a2
    if not a2:
        return a1
    t1, t2, tv = tight(a1), tight(a2), tight(venue)
    if t2 and (t2 == tv or (tv and (tv in t2 or t2 in tv))):
        return a1
    if t2 and t2 in t1:
        return a1
    return a1 + " " + a2


def price_free(price_text):
    """가격 문구에서 무료 여부 추정: True/False/None(모름)."""
    t = (price_text or "").replace(" ", "")
    if not t:
        return None
    # 유료 가격(1원 이상)이 하나라도 있으면 무료가 아니다 ('어린이 무료' 같은 일부 무료 문구 포함)
    if re.search(r"(?<![0-9,])[1-9][0-9,]*원", t):
        return False
    if "무료" in t or re.search(r"(?<![0-9,])0원", t):
        return True
    return None


def overlap_window(start, end):
    if not start:
        return False
    if not end or end < start:
        end = start
    return end >= WINDOW_START and start <= WINDOW_END


def fix_end_year_typo(start, end):
    """원천 종료일 연도 오타 보정. 연도가 시작일보다 100년 이상 크거나 2100년을 넘으면(예: 2026-08-08 → 2626-08-08)
    시작일과 같은 연도로 고친다. 고칠 수 없으면 "" 를 돌려 제외한다."""
    if not start or not end or len(start) < 10 or len(end) < 10:
        return end
    try:
        sy, ey = int(start[:4]), int(end[:4])
    except ValueError:
        return end
    if ey > 2100 or ey - sy > 100:
        cand = "%04d" % sy + end[4:]
        try:
            datetime.strptime(cand, "%Y-%m-%d")
        except ValueError:
            return ""
        if cand < start:
            return ""
        return cand
    return end


def filter_active_rows(rows, today=None):
    """저장 직전 최종 정리: 종료일 연도 오타를 보정하고, 이미 끝난 행사(endDate < 오늘 KST)는 버린다.
    반환: (남은 행 목록, {'ended': 버린 종료 행사 수, 'typo': 연도 오타 보정 수})."""
    today = today or TODAY
    kept = []
    ended = typo = 0
    for r in rows:
        start = r.get("startDate") or ""
        end = r.get("endDate") or start
        fixed = fix_end_year_typo(start, end)
        if not fixed:
            typo += 1
            continue
        if fixed != end:
            typo += 1
            r["endDate"] = fixed
        if start and r["endDate"] < start:
            r["endDate"] = start
        if r["endDate"] < today:
            ended += 1
            continue
        kept.append(r)
    return kept, {"ended": ended, "typo": typo}


# ------------------------------------------------------------------ TourAPI
def collect_tourapi():
    key = os.environ["DATA_GO_KR_API_KEY"]
    rows = []
    for page in (1, 2):
        p = {"serviceKey": key, "MobileOS": "ETC", "MobileApp": "events-now", "_type": "json",
             "pageNo": str(page), "numOfRows": "100",
             "eventStartDate": WINDOW_START_C, "eventEndDate": WINDOW_END_C}
        url = "https://apis.data.go.kr/B551011/KorService2/searchFestival2?" + urllib.parse.urlencode(p, safe="")
        d = json.loads(cache_get(f"tour_list_{page}.json", url).decode("utf-8"))
        body = d["response"]["body"]
        items = (body.get("items") or {}).get("item") or []
        if isinstance(items, dict):
            items = [items]
        rows += items
        if len(rows) >= int(body.get("totalCount", 0)):
            break
    out = []
    for it in rows:
        cid = it["contentid"]
        title = clean_text(it.get("title"))
        start = norm_date(it.get("eventstartdate"))
        end = norm_date(it.get("eventenddate"))
        if not overlap_window(start, end):
            continue
        p = {"serviceKey": key, "MobileOS": "ETC", "MobileApp": "events-now", "_type": "json",
             "contentId": cid, "contentTypeId": "15"}
        url = "https://apis.data.go.kr/B551011/KorService2/detailIntro2?" + urllib.parse.urlencode(p, safe="")
        try:
            det = json.loads(cache_get(f"tour_det_{cid}.json", url).decode("utf-8"))
            ditem = det["response"]["body"]["items"]["item"]
            if isinstance(ditem, list):
                ditem = ditem[0]
        except Exception as e:  # noqa
            print("  tour detail fail", cid, e)
            ditem = {}
        # 개요(overview)·대표 문의(tel) — detailCommon2 는 contentTypeId 없이 호출한다
        try:
            p2 = {"serviceKey": key, "MobileOS": "ETC", "MobileApp": "events-now", "_type": "json", "contentId": cid}
            url2 = "https://apis.data.go.kr/B551011/KorService2/detailCommon2?" + urllib.parse.urlencode(p2, safe="")
            det2 = json.loads(cache_get(f"tour_common_{cid}.json", url2).decode("utf-8"))
            citem = det2["response"]["body"]["items"]["item"]
            if isinstance(citem, list):
                citem = citem[0]
        except Exception as e:  # noqa
            print("  tour common fail", cid, e)
            citem = {}
        price_text = clean_text(ditem.get("usetimefestival", ""))
        price_text = re.sub(r"\s*-\s*", " / ", price_text).strip(" /")
        price_text = re.sub(r"(?<=[0-9,원])\s*/", " /", price_text)
        homepage = ditem.get("eventhomepage", "") or ""
        m = re.search(r'href=["\']?([^"\' >]+)', homepage)
        official = html.unescape(m.group(1)).strip() if m else ""
        if not official:
            official = f"https://korean.visitkorea.or.kr/detail/ms_detail.do?cotid={cid}"
        venue = clean_text(ditem.get("eventplace", "")) or clean_text(it.get("addr2", "")) or clean_text(it.get("addr1", ""))
        addr = clean_text(it.get("addr1", ""))
        address = tour_address(it.get("addr1", ""), it.get("addr2", ""), venue)
        region = region_from_addr(addr)
        if region == "기타" and it.get("lDongRegnCd"):
            pass
        # 카테고리 추정
        t = title
        if any(k in t for k in ("전시", "展", "기획전")):
            cat = "전시"
        elif any(k in t for k in ("콘서트", "공연", "음악회", "뮤지컬", "연극")):
            cat = "공연"
        elif any(k in t for k in ("박람회", "엑스포", "페어", "코믹", "박람")):
            cat = "박람회"
        else:
            cat = "축제"
        lat = lng = None
        try:
            lat = round(float(it.get("mapy")), 6)
            lng = round(float(it.get("mapx")), 6)
        except Exception:
            pass
        out.append({
            "id": f"tour-{cid}",
            "title": title,
            "category": cat,
            "region": region,
            "venue": venue,
            "startDate": start,
            "endDate": max(start, end) if end else start,
            "priceText": price_text or "요금 정보 없음",
            "isFree": price_free(price_text),
            "imageUrl": it.get("firstimage", "") or "",
            "officialUrl": official,
            "source": "TourAPI",
            "lat": lat, "lng": lng,
            "address": address,
            **ED.tour_fields(ditem, citem),
        })
    return out


# ------------------------------------------------------------------ KOPIS
KOPIS_QUOTA = [
    ("대중음악", 100), ("뮤지컬", 30), ("클래식", 25), ("연극", 20),
    ("서커스/마술", 12), ("한국음악(국악)", 10), ("무용(서양/한국무용)", 6), ("복합", 4),
]
AREA_PREF = {"서울": 0, "경기": 1, "인천": 2}


def collect_kopis():
    key = os.environ["KOPIS_API_KEY"]
    allrows = []
    for page in range(1, 30):
        p = {"service": key, "stdate": WINDOW_START_C, "eddate": WINDOW_END_C, "cpage": str(page), "rows": "100"}
        url = "https://kopis.or.kr/openApi/restful/pblprfr?" + urllib.parse.urlencode(p, safe="")
        raw = cache_get(f"kopis_list_{page}.xml", url, headers={"User-Agent": KOPIS_UA})
        root = ET.fromstring(raw.decode("utf-8", "replace"))
        dbs = root.findall("db")
        if not dbs:
            break
        for db in dbs:
            allrows.append({c.tag: (c.text or "").strip() for c in db})
        if len(dbs) < 100:
            break
    print("  KOPIS listed:", len(allrows))
    # 장르별 균등 샘플
    picked = []
    for genre, quota in KOPIS_QUOTA:
        pool = [r for r in allrows if r.get("genrenm") == genre and r.get("area")]
        pool.sort(key=lambda r: (AREA_PREF.get(REGION_MAP.get(r.get("area", ""), "기타"), 9),
                                 norm_date(r.get("prfpdfrom", ""))))
        # 우선권(서울/경기/인천) 안에서 기간 순으로 균등 추출
        pref = [r for r in pool if AREA_PREF.get(REGION_MAP.get(r.get("area", ""), "기타"), 9) < 9]
        rest = [r for r in pool if r not in pref]
        seq = pref if len(pref) >= quota else pref + rest
        # 최근 시작(2026-12 이후) 작품을 우선하고, 장기 공연은 부족할 때만 채운다
        fresh = [r for r in seq if norm_date(r.get("prfpdfrom", "")) >= "2026-12-01"]
        old = [r for r in seq if r not in fresh]
        seq = fresh if len(fresh) >= quota else fresh + old
        n = min(quota, len(seq))
        if n == 0:
            continue
        if n == len(seq):
            chosen = seq
        else:
            chosen = [seq[round(i * (len(seq) - 1) / (n - 1))] for i in range(n)]
        seen = set()
        for c in chosen:
            if c["mt20id"] not in seen:
                seen.add(c["mt20id"])
                picked.append(c)
    print("  KOPIS picked:", len(picked))
    out = []
    prfplc_cache = {}
    for r in picked:
        mid = r["mt20id"]
        url = f"https://kopis.or.kr/openApi/restful/pblprfr/{mid}?" + urllib.parse.urlencode({"service": key}, safe="")
        try:
            raw = cache_get(f"kopis_det_{mid}.xml", url, headers={"User-Agent": KOPIS_UA})
            root = ET.fromstring(raw.decode("utf-8", "replace"))
            db = root.find("db")
            det = {c.tag: (c.text or "").strip() for c in db} if db is not None else {}
            rel = [(x.findtext("relatenm") or "", x.findtext("relateurl") or "") for x in db.findall("relates/relate")] if db is not None else []
        except Exception as e:  # noqa
            print("  kopis detail fail", mid, e)
            det, rel = {}, []
        # 공연장 상세(주소·좌표): mt10id(공연장 ID)별 캐시로 중복 호출 방지
        fid = (det.get("mt10id") or "").strip()
        pinfo = None
        if fid:
            if fid not in prfplc_cache:
                try:
                    purl = f"https://kopis.or.kr/openApi/restful/prfplc/{fid}?" + urllib.parse.urlencode({"service": key}, safe="")
                    praw = cache_get(f"kopis_prfplc_{fid}.xml", purl, headers={"User-Agent": KOPIS_UA})
                    proot = ET.fromstring(praw.decode("utf-8", "replace"))
                    pdb = proot.find("db")
                    prfplc_cache[fid] = {c.tag: (c.text or "").strip() for c in pdb} if pdb is not None else {}
                except Exception as e:  # noqa
                    print("  kopis prfplc fail", fid, e)
                    prfplc_cache[fid] = {}
            pinfo = prfplc_cache[fid]
        p_la, p_lo = (pinfo or {}).get("la", ""), (pinfo or {}).get("lo", "")
        try:
            p_lat = round(float(p_la), 6) if p_la else None
            p_lng = round(float(p_lo), 6) if p_lo else None
        except Exception:
            p_lat = p_lng = None
        title = clean_text(r.get("prfnm"))
        start = norm_date(r.get("prfpdfrom"))
        end = norm_date(r.get("prfpdto"))
        if not overlap_window(start, end):
            continue
        price_text = clean_text(det.get("pcseguidance", ""))
        official = ""
        for nm, u in rel:
            if "kopis.or.kr" in u:
                continue
            if any(k in (nm + u).lower() for k in ("ticket", "interpark", "yes24", "melon", "티켓", "예매", "인터파크")):
                official = u
                break
            if not official:
                official = u
        if not official:
            official = f"https://www.kopis.or.kr/por/db/pblprfr/pblprfrinfo.do?mt20id={mid}"
        out.append({
            "id": f"kopis-{mid}",
            "title": title,
            "category": "공연",
            "region": REGION_MAP.get(r.get("area", ""), "기타"),
            "venue": clean_text(r.get("fcltynm")),
            "startDate": start,
            "endDate": max(start, end) if end else start,
            "priceText": price_text or "요금 정보 없음",
            "isFree": price_free(price_text),
            "imageUrl": (r.get("poster") or "").replace("http://", "https://"),
            "officialUrl": official,
            "source": "KOPIS",
            "lat": p_lat, "lng": p_lng,
            "address": clean_text((pinfo or {}).get("adres", "")),
            "genre": r.get("genrenm", ""),
            **ED.kopis_fields(det),
        })
    return out


# ------------------------------------------------------------------ 서울시 (서울문화포털)
SEOUL_LIST_URL = "https://culture.seoul.go.kr/culture/culture/cultureEvent/list.do?menuNo=200110&sdate=%s&edate=%s" % (WINDOW_START, WINDOW_END)
SEOUL_JSON_URL = "https://culture.seoul.go.kr/culture/culture/cultureEvent/jsonList.json"
SEOUL_DETAIL = "https://culture.seoul.go.kr/culture/culture/cultureEvent/view.do?cultcode={code}&menuNo=200110"

SEOUL_CAT = {
    "SHOW": "공연", "EXHIBITION": "전시", "FESTIVAL": "축제",
    "EDUEXP": "문화행사", "ETC": "문화행사", "MOVIE": "문화행사",
}


def collect_seoul():
    rows = []
    for page in range(1, 30):
        body = urllib.parse.urlencode({
            "pageIndex": str(page), "menuNo": "200110", "isSearched": "", "searchDist": "",
            "searchCost": "", "searchField": "", "searchAge": "",
            "sdate": WINDOW_START, "edate": WINDOW_END, "searchStr": "",
        }).encode()
        raw = cache_get(f"seoul_list_{page}.json", SEOUL_JSON_URL,
                        headers={"User-Agent": UA, "Referer": SEOUL_LIST_URL,
                                 "Content-Type": "application/x-www-form-urlencoded"}, data=body)
        d = json.loads(raw.decode("utf-8"))
        rl = d.get("resultList") or []
        if not rl:
            break
        rows += rl
        if len(rl) < 10:
            break
    print("  Seoul listed:", len(rows))
    out = []
    for r in rows:
        code = r.get("cultcode")
        start = norm_date(r.get("strtdate"))
        end = norm_date(r.get("endDate"))
        if end and start and end < start:
            end = start  # 원천 데이터 기간 오류 보정
        if not overlap_window(start, end):
            continue
        url = SEOUL_DETAIL.format(code=code)
        try:
            raw = cache_get(f"seoul_det_{code}.html", url, headers={"User-Agent": UA, "Referer": SEOUL_LIST_URL})
            hs = raw.decode("utf-8", "replace")
        except Exception as e:  # noqa
            print("  seoul detail fail", code, e)
            hs = ""
        fields = {}
        for k, v in re.findall(r'<div class="type-th">\s*<span>([^<]+)</span>\s*</div>\s*<div class="type-td">\s*<span>(.*?)</span>', hs, re.S):
            fields[clean_text(k)] = clean_text(v)
        m = re.search(r'<a href="(https?://[^"]+)"[^>]*title="홈페이지 바로가기', hs)
        official = html.unescape(m.group(1)) if m else url
        if "culture.seoul.go.kr" in official and official != url and "view.do" not in official:
            pass
        price_text = fields.get("요금", "")
        venue = fields.get("장소", "") or r.get("facName", "")
        # 상세 HTML의 지도 스크립트에 들어 있는 도로명 주소
        ma = re.search(r"var\s+address\s*=\s*'([^']*)'", hs) or re.search(r'var\s+address\s*=\s*"([^"]*)"', hs)
        seoul_addr = clean_text(ma.group(1)) if ma else ""
        if not seoul_addr:
            mm = re.search(r'markerLocations\s*=\s*\[\s*\{\s*title:\s*"[^"]*"\s*,\s*addr:\s*"([^"]*)"', hs)
            seoul_addr = clean_text(mm.group(1)) if mm else ""
        subj = r.get("subjcodeGroup", "")
        cat = SEOUL_CAT.get(subj, "문화행사")
        # 대표 이미지: 상세 페이지의 /cmmn/file/imageSrc.do?... (목록의 mainImg는 비어 있음)
        mi = re.search(r'<img[^>]+src="(/cmmn/file/imageSrc\.do\?[^"]+)"', hs)
        image_url = ("https://culture.seoul.go.kr" + html.unescape(mi.group(1))) if mi else ""
        lat = lng = None
        try:
            lat = round(float(r.get("xCoord")), 6)
            lng = round(float(r.get("yCoord")), 6)
        except Exception:
            pass
        out.append({
            "id": f"seoul-{code}",
            "title": clean_text(r.get("title")),
            "category": cat,
            "region": "서울",
            "venue": venue,
            "startDate": start,
            "endDate": end or start,
            "priceText": price_text or "요금 정보 없음",
            "isFree": price_free(price_text) if price_text else None,
            "imageUrl": image_url,
            "officialUrl": official,
            "source": "서울시",
            "lat": lat, "lng": lng,
            "address": seoul_addr,
            "district": r.get("gcodeCdNm") or "",
            "timeText": fields.get("시간", ""),
            "targetText": fields.get("대상", ""),
            **{k: v for k, v in ED.seoul_fields(fields, hs).items() if k not in ("timeText", "targetText")},
        })
    return out


# ------------------------------------------------------------------ KINTEX
KINTEX_ADDR = "경기도 고양시 일선서구 킨텍스로 217-60".replace("일선", "일산")
KINTEX_LAT, KINTEX_LNG = 37.668814, 126.748115


def collect_kintex():
    q = urllib.parse.urlencode({
        "searchType": "11,23,12,D", "searchStartMon": WINDOW_START_YM, "searchEndMon": WINDOW_END_YM,
        "searchStartDt": "", "searchEndDt": "",
    })
    xls_url = "https://www.kintex.com/web/ko/event/downExcel.do?" + q
    raw = cache_get("kintex_schedule.xls", xls_url,
                    headers={"User-Agent": UA, "Referer": "https://www.kintex.com/web/ko/event/clist.do?searchType=23"})
    import xlrd
    wb = xlrd.open_workbook(file_contents=raw)
    sh = wb.sheet_by_index(0)
    rows = []
    header = None
    for i in range(sh.nrows):
        vals = [clean_text(c.value) for c in sh.row(i)]
        if "행사명" in vals:
            header = vals
            continue
        if header and any(vals) and re.match(r"^\d+(\.0)?$", vals[0] or ""):
            rows.append(dict(zip(header, vals)))
    out = []
    idx = 0
    for r in rows:
        name = r.get("행사명", "")
        per = r.get("행사기간", "")
        m = re.match(r"(\d{4}\.\d{2}\.\d{2})\s*~\s*(\d{4}\.\d{2}\.\d{2})", per)
        if not m:
            continue
        start, end = norm_date(m.group(1)), norm_date(m.group(2))
        if not overlap_window(start, end):
            continue
        idx += 1
        kind = r.get("카테고리", "")
        if "콘서트" in name or "공연" in name:
            cat = "공연"
        elif kind == "전시회":
            cat = "박람회"
        elif any(k in name for k in ("박람회", "엑스포", "페어", "쇼")):
            cat = "박람회"
        else:
            cat = "문화행사"
        site = r.get("홈페이지", "")
        if site:
            if not site.startswith("http"):
                site = "https://" + site
        else:
            site = "https://www.kintex.com/web/ko/event/clist.do?searchType=23"
        hall = r.get("임대장소", "")
        out.append({
            "id": f"kintex-{start.replace('-','')}-{idx}",
            "title": name,
            "category": cat,
            "region": "경기",
            "venue": "킨텍스 " + hall if hall else "킨텍스",
            "startDate": start,
            "endDate": end,
            "priceText": "요금 정보 없음",
            "isFree": None,
            "imageUrl": "",
            "officialUrl": site,
            "source": "KINTEX",
            "lat": KINTEX_LAT, "lng": KINTEX_LNG,
            "address": KINTEX_ADDR,
            "organizer": r.get("주최기관", "") or r.get("주관기관", ""),
            "parking": True, "parkingText": ED.PARKING_FACILITY_PAID,   # 킨텍스 주차장
        })
    print("  KINTEX excel rows:", len(out))
    # 캘린더 JSON에서 엑셀에 없는 행사 보강
    cal_names = {}
    for ym in window_months():
        for st in ("11", "12", "23", "D"):
            url = f"https://www.kintex.com/web/ko/event/calendarEventList.do?yearMonth={ym}&searchType={st}"
            try:
                raw = cache_get(f"kintex_cal_{ym}_{st}.json", url,
                                headers={"User-Agent": UA, "Referer": "https://www.kintex.com/web/ko/event/clist.do?searchType=" + st})
                arr = json.loads(raw.decode("utf-8") or "[]")
            except Exception:
                arr = []
            for ev in arr:
                desc = html.unescape(re.sub(r"<br\s*/?>", "\n", ev.get("description", "")))
                for nm in [x.strip() for x in desc.split("\n") if x.strip()]:
                    nm = clean_text(nm)
                    d = ev.get("start", "")[:10]
                    if nm not in cal_names:
                        cal_names[nm] = {"dates": set(), "id": ev.get("id", "")}
                    cal_names[nm]["dates"].add(d)
    have = {re.sub(r"\s+", "", o["title"]) for o in out}
    extra = 0
    for nm, info in cal_names.items():
        key = re.sub(r"\s+", "", nm)
        if key in have or not info["dates"]:
            continue
        if any(key in h or h in key for h in have):
            continue
        ds = sorted(info["dates"])
        start, end = ds[0], ds[-1]
        if not overlap_window(start, end):
            continue
        extra += 1
        kind = info["id"]
        cat = "박람회" if kind == "전시회" else ("공연" if "콘서트" in nm else "문화행사")
        out.append({
            "id": f"kintex-cal-{start.replace('-','')}-{extra}",
            "title": nm,
            "category": cat,
            "region": "경기",
            "venue": "킨텍스",
            "startDate": start,
            "endDate": end,
            "priceText": "요금 정보 없음",
            "isFree": None,
            "imageUrl": "",
            "officialUrl": "https://www.kintex.com/web/ko/event/clist.do?searchType=23",
            "source": "KINTEX",
            "lat": KINTEX_LAT, "lng": KINTEX_LNG,
            "address": KINTEX_ADDR,
            "parking": True, "parkingText": ED.PARKING_FACILITY_PAID,   # 킨텍스 주차장
        })
    print("  KINTEX calendar extras:", extra)
    # 공식 행사 목록(list.do)의 썸네일로 대표 이미지 보강(제목 키로 매칭)
    kmap = {}
    for st in ("12", "11", "23", "D"):
        url = ("https://www.kintex.com/web/ko/event/list.do?searchType=%s&searchStartDt=%s&searchEndDt=%s" % (st, WINDOW_START, WINDOW_END))
        try:
            raw = cache_get(kintex_list_cache_name(st), url, headers={"User-Agent": UA}, timeout=20)
            hs = raw.decode("utf-8", "replace")
        except Exception as e:  # noqa
            print("  kintex list fail", st, e)
            continue
        for b in re.findall(r'<a class="btn-square-item[^"]*"[^>]*>(.*?)</a>', hs, re.S):
            mi = re.search(r'src="(/imageView\.do\?[^"]+)"', b)
            mt = re.search(r'class="item-subject">(.*?)</div>', b, re.S)
            if not (mi and mt):
                continue
            title = clean_text(re.sub(r"<[^>]+>", "", mt.group(1)))
            kmap.setdefault(norm_title_key(title), []).append("https://www.kintex.com" + html.unescape(mi.group(1)))
    for o in out:
        if o.get("imageUrl"):
            continue
        key = norm_title_key(o["title"])
        cands = kmap.get(key, []) or [u for k, v in kmap.items() for u in v if key and (key in k or k in key)]
        if cands:
            o["imageUrl"] = cands[0]
    return out


# ------------------------------------------------------------------ COEX
COEX_URL = "https://www.coex.co.kr/event/full-schedules/"
COEX_LAT, COEX_LNG = 37.511537, 127.059026
COEX_ADDR = "서울특별시 강남구 영동대로 513 코엑스"


def collect_coex():
    items = []
    seen = set()
    for page in range(1, 8):
        q = urllib.parse.urlencode({
            "var_page": str(page), "search_start_date": WINDOW_START_DOT,
            "search_end_date": WINDOW_END_NEXT_DOT, "list_type": "LIST",
        })
        raw = cache_get(f"coex_list_{page}.html", COEX_URL + "?" + q, headers={"User-Agent": UA})
        s = raw.decode("utf-8", "replace")
        blocks = re.findall(r"<li class='BlogPost-item'>(.*?)</li>", s, re.S)
        fresh = 0
        for b in blocks:
            link = re.search(r"<a href='([^']+)'", b)
            tit = re.search(r"BlogEventItemCont-tit[^>]*>([^<]+)", b)
            cate = re.search(r"BlogEventItemCont-cate[^>]*>([^<]+)", b)
            date = re.search(r"BlogEventItemCont-date[^>]*>([^<]+)", b)
            hall = re.search(r"BlogEventItemCont-hall[^>]*>([^<]+)", b)
            img = re.search(r"<img src='([^']+)'", b)
            if not (link and tit and date):
                continue
            url = html.unescape(link.group(1)).split("?")[0]
            if url in seen:
                continue
            seen.add(url)
            fresh += 1
            dm = re.match(r"\s*(\d{4}\.\d{2}\.\d{2})\s*-\s*(\d{4}\.\d{2}\.\d{2})", date.group(1))
            if not dm:
                continue
            start, end = norm_date(dm.group(1)), norm_date(dm.group(2))
            title = clean_text(tit.group(1))
            c = (cate.group(1) if cate else "").strip()
            if "콘서트" in title or "공연" in title:
                cat = "공연"
            elif "Pop-up" in c or "팝업" in title:
                cat = "팝업"
            elif any(k in title for k in ("박람회", "페어", "엑스포", "쇼")) or c == "Convention":
                cat = "박람회"
            elif c == "Exhibition":
                cat = "전시" if any(k in title for k in ("아트", "조각", "일러스트", "전시", "사진", "미술")) else "박람회"
            else:
                cat = "문화행사"
            hallt = clean_text(hall.group(1)) if hall else ""
            items.append({
                "id": "coex-" + re.sub(r"[^a-z0-9]+", "-", urllib.parse.unquote(url.rstrip("/").split("/")[-1]).lower()).strip("-")[:50],
                "title": title,
                "category": cat,
                "region": "서울",
                "venue": "코엑스 " + hallt if hallt else "코엑스",
                "startDate": start,
                "endDate": max(start, end),
                "priceText": "요금 정보 없음",
                "isFree": None,
                "imageUrl": html.unescape(img.group(1)) if img else "",
                "officialUrl": url,
                "source": "COEX",
                "lat": COEX_LAT, "lng": COEX_LNG,
                "address": COEX_ADDR,
                "parking": True, "parkingText": ED.PARKING_FACILITY_PAID,   # 코엑스 지하주차장
            })
        if fresh == 0 or len(blocks) < 12:
            break
    out = [x for x in items if overlap_window(x["startDate"], x["endDate"])]
    print("  COEX items:", len(out))
    return out


# ------------------------------------------------------------------ 팝업 큐레이션
POPUP_CURATED = os.path.join(BASE, "popup_curated.json")


def collect_popup_curated():
    """popup_curated.json 의 검증된 팝업 항목을 events 스키마로 변환한다."""
    if not os.path.exists(POPUP_CURATED):
        return []
    with open(POPUP_CURATED, encoding="utf-8") as f:
        src = json.load(f)
    out = []
    for it in src.get("items", []):
        start = norm_date(it.get("startDate", ""))
        end = norm_date(it.get("endDate", "")) or start
        if not start or not overlap_window(start, end):
            continue
        row = {
            "id": it["id"],
            "title": it["title"],
            "category": "팝업",
            "region": it.get("region") or "서울",
            "venue": it.get("venue", ""),
            "startDate": start,
            "endDate": max(start, end),
            "priceText": it.get("priceText") or "요금 정보 없음",
            "isFree": it.get("isFree"),
            "imageUrl": it.get("imageUrl") or "",
            "officialUrl": it.get("officialUrl", ""),
            "source": "팝업큐레이션",
            "lat": it.get("lat"),
            "lng": it.get("lng"),
            "address": it.get("address", ""),
        }
        for k in ("timeText", "description", "note"):
            if it.get(k):
                row[k] = it[k]
        # 주차: 큐레이션 설명에 주차 안내가 있을 때만
        _p, _pt = ED.text_parking(row.get("description", ""))
        if _pt:
            if _p is not None:
                row["parking"] = _p
            row["parkingText"] = _pt
        out.append(row)
    print("  popup curated items:", len(out))
    return out


# ------------------------------------------------------------------ 뉴스 검증(자동) RSS
def collect_auto_rss():
    """enrich_rss_gemini.py 가 Gemini 로 검증해 저장한 docs/auto_rss_events.json 중
    endDate >= 오늘(KST) 인 항목만 events 스키마로 변환한다. (지어내기 0% 안전 게이트는 생성 단계에서 완료)"""
    if not os.path.exists(AUTO_RSS_EVENTS):
        return []
    try:
        with open(AUTO_RSS_EVENTS, encoding="utf-8") as f:
            src = json.load(f)
    except Exception as e:  # noqa: BLE001
        print("  [warn] auto_rss_events.json 읽기 실패:", e)
        return []
    out = []
    for it in src.get("items", []):
        if not isinstance(it, dict):
            continue
        start = norm_date(it.get("startDate", ""))
        end = norm_date(it.get("endDate", "")) or start
        if not start or not end:
            continue
        start, end = min(start, end), max(start, end)
        if end < TODAY:      # 이미 끝난 검증 행사는 자동 정리
            continue
        cat = it.get("category")
        if cat not in ("팝업", "스타"):
            continue
        url = it.get("officialUrl") or it.get("link") or ""
        row = {
            "id": it.get("id") or ("rss-" + hashlib.sha1((url or it.get("title", "")).encode("utf-8")).hexdigest()[:10]),
            "title": it.get("title", ""),
            "category": cat,
            "region": it.get("region") or "서울",
            "venue": it.get("venue", ""),
            "startDate": start,
            "endDate": end,
            "priceText": it.get("priceText") or "요금 정보 없음",
            "isFree": it.get("isFree"),
            "imageUrl": it.get("imageUrl") or "",
            "officialUrl": url,
            "link": url,
            "source": AUTO_RSS_SOURCE,
            "lat": it.get("lat"),
            "lng": it.get("lng"),
            "address": it.get("address") or "",
        }
        if it.get("genre"):
            row["genre"] = it["genre"]
        # 출연진·소개·운영시간 — Gemini 가 기사에서 뽑은 값(있을 때만)
        for k in ("cast", "description", "timeText"):
            v = it.get(k)
            if isinstance(v, str) and v.strip():
                row[k] = v.strip()
        if not row["title"] or not row["venue"]:
            continue
        out.append(row)
    print("  auto rss verified items:", len(out))
    return out


# ------------------------------------------------------------------ merge
def venue_key(s):
    return re.sub(r"[\s\(\)\[\]·,~\-–—/]+", "", s or "").lower()


def norm_title(t):
    """제목 비교용 키. 괄호 안 내용도 남긴다 — '연극 [꽃본듯이]' 의 [꽃본듯이] 같은 작품명을 지우면
    제목이 '연극' 처럼 2자로 붕괴해 다른 작품과 구분이 사라진다(꽃본듯이 ↔ 연극 [꽃본듯이] 중복 누락의 원인)."""
    t = re.sub(r"[^0-9A-Za-z가-힣]", "", t or "")
    return t.lower()


# 중복 판정에서 변별력이 없는 제목 낱말(행사 종류·지역·기관 일반어)
_DUP_STOPWORDS = frozenset((
    "전시", "기획전", "특별전", "기획전시", "상설전", "초대전", "개인전", "단체전", "전시회", "초대기획전",
    "공연", "콘서트", "축제", "행사", "박람회", "팝업", "팝업스토어", "프로그램", "운영", "개최", "안내",
    "서울", "서울시", "경기", "인천", "부산", "대구", "대전", "광주", "울산", "세종", "강원", "충북", "충남",
    "전북", "전남", "경북", "경남", "제주", "한국", "코리아", "korea", "국립", "시립", "문화", "예술", "센터",
    "미술관", "박물관", "국제", "세계", "글로벌", "world", "엑스포", "expo", "페어", "fair", "쇼", "show",
    "컨퍼런스", "conference", "포럼", "forum", "서밋", "summit", "위크", "week", "페스티벌", "festival", "시즌", "season",
    "특별", "기획", "초대", "상설", "개막", "폐막",
))


def dup_title_tokens(title, venue=""):
    """같은 기간·장소의 두 행사가 같은 행사인지 볼 때 쓰는 변별력 있는 제목 낱말(2자 이상, 장소명·일반어·숫자 제외)."""
    vflat = norm_title(venue)
    out = set()
    for w in re.split(r"[^0-9A-Za-z가-힣]+", (title or "").lower()):
        if len(w) < 2 or w in _DUP_STOPWORDS or re.fullmatch(r"\d+", w):
            continue
        if vflat and norm_title(w) in vflat:
            continue
        out.add(w)
    return out


SPONSORED_FIELDS = ("sponsored", "sponsoredUntil")


def apply_sponsored(dedup, prev_events):
    """기존 events.json 에서 id 가 같은 항목의 sponsored · sponsoredUntil 값을 이어 받는다.
    B2B 제휴로 상단 고정해 둔 행사가 매일 자동 갱신(collect.py) 뒤에도 스위치가 유지되도록.
    sponsored 는 True 일 때만, sponsoredUntil 은 YYYY-MM-DD 형식일 때만 보존한다."""
    prev = {}
    for pe in prev_events or []:
        pid = pe.get("id")
        if not pid:
            continue
        sp = {}
        if pe.get("sponsored") is True:
            sp["sponsored"] = True
        su = pe.get("sponsoredUntil")
        if isinstance(su, str) and re.match(r"^\d{4}-\d{2}-\d{2}$", su):
            sp["sponsoredUntil"] = su
        if sp:
            prev[pid] = sp
    kept = 0
    for r in dedup:
        if "sponsoredUntil" in r:
            su = r.get("sponsoredUntil")
            if not (isinstance(su, str) and re.match(r"^\d{4}-\d{2}-\d{2}$", su)):
                r.pop("sponsoredUntil", None)   # 형식이 틀린 만료일은 버린다
        if r.get("sponsored") is True:
            kept += 1
            continue
        sp = prev.get(r.get("id"))
        if not sp:
            continue
        r["sponsored"] = True
        if "sponsoredUntil" in sp:
            r["sponsoredUntil"] = sp["sponsoredUntil"]
        kept += 1
    return kept


def apply_first_seen(dedup, prev_events, today):
    """기존 events.json 의 id→firstSeen 맵을 유지하고, 처음 보는 신규 id 에만 today(YYYY-MM-DD)를
    firstSeen 으로 남긴다. 기존 데이터에 firstSeen 이 없는 항목은 비워 둔다 — 새로 들어오는 것부터 NEW 추적."""
    prev_first = {}
    prev_ids = set()
    for pe in prev_events or []:
        pid = pe.get("id")
        if not pid:
            continue
        prev_ids.add(pid)
        fs = pe.get("firstSeen")
        if isinstance(fs, str) and re.match(r"^\d{4}-\d{2}-\d{2}$", fs):
            prev_first[pid] = fs
    new_ids = 0
    for r in dedup:
        rid = r.get("id")
        if rid in prev_first:
            r["firstSeen"] = prev_first[rid]
        elif rid not in prev_ids:
            r["firstSeen"] = today
            new_ids += 1
    return len(prev_first), new_ids


# ------------------------------------------------------------------ 스타(연예인 공식 홍보 일정) 분류
# 제목·장르에 아래 키워드가 들어간 국내 공식 홍보 일정은 카테고리 '스타'로 분류한다.
STAR_KEYWORDS = ("팬미팅", "무대인사", "팬사인회", "쇼케이스", "포토월", "제작발표회")
# '쇼케이스'만 있는 행사 중 뮤지컬·연극·무용·클래식 같은 공연 쇼케이스는 스타가 아니다(오탐 제외).
STAR_SHOWCASE_GENRES = ("뮤지컬", "연극", "오페라", "발레", "무용", "클래식", "국악", "복합")
STAR_SHOWCASE_TITLE_WORDS = ("뮤지컬", "연극", "오페라", "발레", "무용", "클래식", "국악")
# 해외에서 열리는 일정은 국내 '스타' 카테고리에서 뺀다.
STAR_OVERSEAS_WORDS = (
    "일본", "도쿄", "오사카", "교토", "나고야", "후쿠오카", "삿포로", "요코하마",
    "대만", "타이베이", "가오슝", "마카오", "홍콩", "베이징", "상하이", "광저우", "칭다오", "중국",
    "북미", "중남미", "남미", "유럽", "미국", "캐나다", "멕시코", "브라질",
    "영국", "프랑스", "독일", "스페인", "이탈리아", "호주", "뉴질랜드",
    "태국", "방콕", "베트남", "하노이", "호치민", "필리핀", "마닐라",
    "인도네시아", "자카르타", "말레이시아", "싱가포르", "두바이", "사우디",
    "월드투어", "월드 투어", "아시아 투어", "글로벌 투어",
)
STAR_OVERSEAS_RE = re.compile(
    r"아시아\s*(?:단독\s*)?(?:팬미팅|팬콘|콘서트|공연)?\s*(?:투어|순회)|(?<![0-9A-Za-z])日\s*(?:단독|팬|투어|오사카|도쿄|콘서트)"
)


def is_overseas_star(text):
    """일본·중화권·동남아·북미·중남미·유럽 등 해외 일정이면 True."""
    t = text or ""
    return any(w in t for w in STAR_OVERSEAS_WORDS) or bool(STAR_OVERSEAS_RE.search(t))


def is_star_event(title, genre=""):
    """제목·장르에 팬미팅·무대인사·팬사인회·쇼케이스·포토월·제작발표회가 들어간 국내 공식 홍보
    일정이면 True. '뮤지컬 쇼케이스' 같은 공연 쇼케이스 오탐과 해외 일정은 False."""
    text = (title or "") + " " + (genre or "")
    flat = text.replace(" ", "")
    keys = [k for k in STAR_KEYWORDS if k in flat]
    if not keys:
        return False
    if is_overseas_star(text):
        return False
    if keys == ["쇼케이스"]:
        if (genre or "") in STAR_SHOWCASE_GENRES or any(w in text for w in STAR_SHOWCASE_TITLE_WORDS):
            return False
    return True


def apply_star_category(rows):
    """모든 수집원 결과에 스타 분류 규칙을 적용해 category 를 '스타'로 바꾼다. 바꾼 건수 반환.
    뉴스 검증(자동) 항목은 Gemini 가 이미 category 를 정했으므로 그대로 둔다."""
    changed = 0
    for r in rows:
        if r.get("category") == "스타" or r.get("source") == AUTO_RSS_SOURCE:
            continue
        if is_star_event(r.get("title", ""), r.get("genre", "")):
            r["category"] = "스타"
            changed += 1
    return changed


def finalize_rows(allrows, counts, prev_events=None, today=None):
    """수집 결과(또는 기존 events.json 행)에 저장 직전 정리를 한 번에 적용해 events.json 데이터를 만든다.
    - 종료일 연도 오타 보정·이미 끝난 행사(endDate < today) 제외
    - 중복 정리(정확 중복 + 같은 기간·장소의 근접 중복)
    - 스타 분류, firstSeen · sponsored 승계
    반환: (data dict, stats dict)"""
    today = today or TODAY
    prev_events = prev_events or []
    rows, removed = filter_active_rows([dict(r) for r in allrows], today)
    if removed["ended"] or removed["typo"]:
        print("정리: 종료 행사 제외", removed["ended"], "· 날짜 오타 보정", removed["typo"])
    # 중복 제거: 같은 제목+같은 시작일 → 우선순위 팝업큐레이션 > 뉴스 검증(자동) > TourAPI > KOPIS > 서울시 > KINTEX > COEX
    prio = {"팝업큐레이션": 0, AUTO_RSS_SOURCE: 1, "TourAPI": 2, "KOPIS": 3, "서울시": 4, "KINTEX": 5, "COEX": 6}
    rows.sort(key=lambda r: (r["startDate"], prio.get(r["source"], 9), r["title"]))
    seen = {}
    dedup = []
    dropped = 0
    merged = []
    _venue_key = venue_key

    def _near_dup_reason(r, q):
        """r 이 q 의 같은 행사인지(근접 중복) 판정해 이유 문자열 또는 None.
        기간(시작·종료)·지역이 같고 장소가 겹치며, ① 제목이 한쪽을 품거나(4자 이상)
        ② 변별력 있는 제목 낱말을 2개 이상(합 4자 이상) 나눠 쓰면 같은 행사로 본다."""
        nt = norm_title(r["title"])
        nv = _venue_key(r.get("venue", ""))
        if len(nv) < 3:
            return None
        qv = _venue_key(q.get("venue", ""))
        if len(qv) < 3:
            return None
        venue_ok = False
        if nv in qv or qv in nv:
            venue_ok = True
        else:
            # 같은 장소 권역(공통 접두 3자 이상)까지 허용: '광화문광장 북측' ↔ '광화문광장 일대'
            lcp = 0
            for ca, cb in zip(nv, qv):
                if ca != cb:
                    break
                lcp += 1
            venue_ok = lcp >= 3
        if not venue_ok:
            return None
        qt = norm_title(q["title"])
        if len(nt) >= 4 and len(qt) >= 4 and (nt in qt or qt in nt):
            return "근접 제목"
        shared = dup_title_tokens(r["title"], r.get("venue", "")) & dup_title_tokens(q["title"], q.get("venue", ""))
        if len(shared) >= 2 and sum(len(x) for x in shared) >= 4:
            return "같은 기간·장소·낱말(%s)" % " ".join(sorted(shared))[:30]
        return None

    def _near_dup(r):
        """제목이 살짝 다른 같은 행사. 예: '[서울시] 2026 서울라이트 광화문 [윤슬 : 시간의 수면]' ↔ '서울라이트 광화문',
        '[소마미술관] … 《군락: 여섯 개의 뜰》' ↔ '군락: 여섯 개의 뜰 Cluster: Six Scenes'."""
        if len(norm_title(r["title"])) < 4:
            return None, None
        if len(_venue_key(r.get("venue", ""))) < 3:
            return None, None
        for q in dedup:
            if q["startDate"] != r["startDate"] or q["endDate"] != r["endDate"] or q.get("region") != r.get("region"):
                continue
            why = _near_dup_reason(r, q)
            if why:
                return q, why
        return None, None

    def _merge_into(keep, drop):
        """버릴 중복 항목이 가진 빈 필드를 남길 항목에 보강(내용 있는 값은 안 덮음)."""
        for kk, vv in drop.items():
            if kk in ("id", "source", "title", "category"):
                continue
            if vv in (None, "", []):
                continue
            if not keep.get(kk):
                keep[kk] = vv

    for r in rows:
        k = (norm_title(r["title"]), r["startDate"])
        if k[0] and k in seen:
            dropped += 1
            continue
        near, why = _near_dup(r)
        if near is not None:
            _merge_into(near, r)
            merged.append((r["id"], near["id"], why))
            dropped += 1
            continue
        seen[k] = r["id"]
        dedup.append(r)
    if merged:
        print("근접 중복 병합", len(merged), "건")
        for did, kid, why in merged:
            print("  -", did, "→", kid, "(%s)" % why)
    # id 중복 방지
    ids = set()
    for r in dedup:
        base = r["id"]
        n = 1
        while r["id"] in ids:
            n += 1
            r["id"] = "%s-%d" % (base, n)
        ids.add(r["id"])
    dedup.sort(key=lambda r: (r["startDate"], r["endDate"], r["title"]))
    # 스타 분류: 제목·장르에 팬미팅·무대인사·팬사인회·쇼케이스·포토월·제작발표회가 든 국내 공식 홍보 일정 → '스타'
    star_n = apply_star_category(dedup)
    print("star category:", star_n)
    # firstSeen 추적: 기존 events.json 의 id→firstSeen 맵을 유지하고, 처음 보는 신규 id 에만 오늘 날짜를 기록한다.
    kept, new_ids = apply_first_seen(dedup, prev_events, today)
    print("firstSeen: 기존", kept, "유지 · 신규", new_ids)
    # sponsored 상단 고정 스위치: 기존 events.json 의 sponsored · sponsoredUntil 을 id 로 이어 받는다.
    sp_kept = apply_sponsored(dedup, prev_events)
    if sp_kept:
        print("sponsored: 기존", sp_kept, "유지")
    now = datetime.now(KST).isoformat(timespec="seconds")
    sources_counts = {}
    for r in dedup:
        sources_counts[r["source"]] = sources_counts.get(r["source"], 0) + 1
    cats = {}
    for r in dedup:
        cats[r["category"]] = cats.get(r["category"], 0) + 1
    data = {
        "updatedAt": now,
        "totalCount": len(dedup),
        "sources": sources_counts,
        "sourceCollected": counts,
        "categories": cats,
        "window": {"start": WINDOW_START, "end": WINDOW_END},
        "events": dedup,
    }
    stats = {"total": len(dedup), "dropped_dup": dropped, "merged": merged, "removed": removed,
             "star": star_n, "new_ids": new_ids}
    return data, stats


def write_events(data):
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def dump_events(data):
    print("TOTAL", data["totalCount"])
    print("sources", data["sources"])
    print("categories", data["categories"])
    print("window", data["window"])
    print("->", OUT, os.path.getsize(OUT) if os.path.exists(OUT) else 0, "bytes")


def load_prev_data():
    """기존 events.json (sourceCollected · events 등)."""
    if os.path.exists(OUT):
        try:
            with open(OUT, encoding="utf-8") as pf:
                return json.load(pf)
        except Exception as ex:  # noqa: BLE001
            print("기존 events.json 을 읽지 못했습니다:", ex)
    return {}


def load_prev_events():
    """기존 events.json 의 events 목록(firstSeen · sponsored 승계용)."""
    if os.path.exists(OUT):
        try:
            with open(OUT, encoding="utf-8") as pf:
                prev_events = json.load(pf).get("events", [])
            if isinstance(prev_events, list):
                return prev_events
        except Exception as ex:  # noqa: BLE001
            print("기존 events.json 을 읽지 못했습니다:", ex)
    return []


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    prev_events = load_prev_events()
    clean_only = "--clean-only" in argv
    failed = []
    if clean_only:
        # 수집 없이 기존 events.json 에 저장 직전 정리(종료 제외·오타 보정·중복·동적 window)만 다시 적용한다.
        print("collect clean-only:", len(prev_events), "건")
        prev_data = load_prev_data()
        counts = prev_data.get("sourceCollected") if isinstance(prev_data, dict) else {}
        allrows = [dict(e) for e in prev_events]
        counts = counts if isinstance(counts, dict) else {}
    else:
        allrows = []
        counts = {}
        sources = [("TourAPI", collect_tourapi), ("KOPIS", collect_kopis), ("서울시", collect_seoul),
                   ("KINTEX", collect_kintex), ("COEX", collect_coex),
                   ("팝업큐레이션", collect_popup_curated),
                   (AUTO_RSS_SOURCE, collect_auto_rss)]
        for name, fn in sources:
            print("collect", name)
            try:
                rows = fn()
            except Exception as ex:  # noqa: BLE001 — 한 소스가 실패해도 나머지 소스 수집은 계속한다
                # 실패한 소스는 기존 events.json 의 활성 행(endDate >= TODAY)을 그대로 보존해 병합한다.
                print("[WARN] %s failed: %s -> keeping previous rows" % (name, ex))
                failed.append(name)
                rows = [dict(e) for e in prev_events
                        if e.get("source") == name and str(e.get("endDate") or "") >= TODAY]
                counts[name] = len(rows)
                allrows += rows
                continue
            counts[name] = len(rows)
            allrows += rows
        # 모든 소스가 실패했고 보존할 이전 행도 하나도 없으면 기존 events.json 을 덮어쓰지 않는다.
        if len(failed) == len(sources) and not allrows:
            print("[WARN] all %d sources failed and no rows to keep -> not overwriting %s" % (len(sources), OUT))
            return 1
    data, stats = finalize_rows(allrows, counts, prev_events, TODAY)
    write_events(data)
    print("dropped dup", stats["dropped_dup"])
    dump_events(data)
    return 0


if __name__ == "__main__":
    sys.exit(main())

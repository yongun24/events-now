#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""events.json 상세 필드 보강 스크립트.

이미 받아 둔 원본 캐시(raw/)에서 행사 상세 정보를 꺼내 events.json 각 행사에 채운다.
  - KOPIS  : raw/kopis_det_<mt20id>.xml → 출연진(prfcast)·제작진(prfcrew)·러닝타임(prfruntime)·
             관람연령(prfage)·공연시간(dtguidance)·소개(sty)·주최/기획(entrpsnmH/P/A, entrpsnm)
  - 서울시 : raw/seoul_det_<cultcode>.html → 시간·대상·문의·지하철(구조화 필드),
             상세보기(culture-content) 본문
  - TourAPI: raw/tour_det_<cid>.json(detailIntro2) → 시간(playtime)·연령(agelimit)·
             주최(sponsor1/2)·문의(sponsor1tel)·프로그램(program)·소요시간(spendtimefestival)·예매(bookingplace)
             raw/tour_common_<cid>.json(detailCommon2) → 개요(overview)·문의(tel)
  - KINTEX·COEX: 원본에 추가 설명 필드 없음(주최기관은 collect 단계에서 이미 채움)

collect.py 도 이 모듈의 함수를 그대로 써서 수집 시점에 같은 필드를 채운다.
API 키는 환경변수로만 읽고 파일·로그에 남기지 않는다.
"""
import html
import json
import os
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

BASE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(BASE, "raw")
EVENTS = os.environ.get("EVENTS_JSON") or os.path.join(BASE, "docs", "events.json")

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
TOUR_COMMON_URL = "https://apis.data.go.kr/B551011/KorService2/detailCommon2"

# 상세 시트·events.json 에서 쓰는 상세 필드
DETAIL_FIELDS = ("cast", "crew", "runtime", "timeText", "targetText", "organizer",
                 "contact", "description", "program", "bookingText", "subway",
                 "parking", "parkingText")


def clean_text(s):
    """HTML 엔티티·태그 제거 + 공백 정리."""
    if s is None:
        return ""
    s = html.unescape(str(s))
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _put(out, key, val, min_len=1):
    v = clean_text(val)
    if len(v) >= min_len:
        out[key] = v


def _dedupe_join(vals):
    """기관명 목록을 중복 없이 'A, B' 형태로."""
    seen = []
    for v in vals:
        v = clean_text(v)
        if not v:
            continue
        for part in re.split(r"\s*[,/|]\s*", v):
            part = part.strip()
            if part and part not in seen:
                seen.append(part)
    return ", ".join(seen)


# ------------------------------------------------------------------ 주차
# KOPIS 시설정보(parkinglot Y/N)·COEX·KINTEX 는 원천에 주차 여부가 명시돼 있고,
# 서울시·TourAPI·팝업은 상세 본문에 '주차' 안내가 적혀 있을 때만 그 구절을 발췌한다(없으면 비운다).
PARKING_FACILITY_PAID = "주차 가능 (유료)"
_PARK_FALSE = ("주차 불가", "주차가 불가", "주차 불가능", "주차가 불가능", "주차 불허", "주차 금지", "주차 제한",
               "주차장이 없", "주차장은 없", "주차장 없", "주차공간이 없", "주차 공간이 없", "주차공간 없", "주차 공간 없",
               "주차를 할 수 없", "주차할 수 없", "주차가 어렵", "주차되지 않")
_PARK_TRUE = ("주차 가능", "주차가능", "주차요금", "주차 안내", "주차안내", "무료주차", "무료 주차", "유료주차", "유료 주차",
              "주차타워", "주차장 완비", "주차장 이용", "주차장을 이용", "주차장 운영", "주차장이 운영", "주차장을 운영",
              "공영주차장", "주차시설", "주차장 있", "주차장이 있")
_PARK_CAUTION = ("협소", "혼잡", "만차", "부족")
_PARK_WEEK_RE = re.compile(r"\d+\s*주차")  # '11주차 접수' 같은 주(週) 차수


def _park_norm(s):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    s = re.sub(r"^[\s※▶◀■□●○◇◆*·•\-–—]+", "", s)
    s = re.sub(r"^\d+[.)]\s*", "", s)
    return s.strip("\"'“”‘’ ")


def _park_key(line, keys):
    for k in keys:
        if k in line:
            return k
    return ""


def _park_snippet(line, key, max_len=96):
    """주차 안내 구절만 짧게 잘라 낸다. 줄이 짧으면 줄 전체, 길면 키워드 앞뒤로."""
    line = _park_norm(line)
    if len(line) <= max_len:
        return line
    i = line.find(key)
    if i < 0:
        return line[:max_len].rstrip() + "…"
    # 키워드 바로 앞이 여는 괄호·구분자('[' 등)거나 줄 맨 앞이면 키워드부터 시작한다
    prev = line[:i].rstrip()[-1:] if i > 0 else ""
    at_label = (i == 0 or prev in "[]()·,")
    start = i if at_label else max(0, i - 20)
    frag = line[start:start + max_len]
    if not at_label and start > 0:
        sp = frag.find(" ")
        if 0 <= sp <= 14:
            frag = frag[sp + 1:]
        frag = "…" + frag
    if start + max_len < len(line):
        sp = frag.rfind(" ")
        if sp >= len(frag) - 16:
            frag = frag[:sp]
        frag += "…"
    frag = re.sub(r"[\[\]]", "", frag)
    frag = re.sub(r"\s+", " ", frag).strip()
    return frag


def _park_strip_lead(body):
    """'기타 내용 - XXX' 처럼 앞의 꼬리표를 떼어 낸다."""
    return re.sub(r"^[^-]{0,12}?\s-\s+", "", body, count=1)


def text_parking(*texts):
    """상세 본문에서 주차 안내를 발췌한다 → (parking, parkingText).

    parking: True(가능) / False(불가) / None(명시 없음 또는 '협소' 같은 주의만).
    안내가 전혀 없으면 (None, "").
    """
    lines = []
    for t in texts:
        for ln in str(t or "").split("\n"):
            ln = ln.strip()
            if "주차" in ln and not _PARK_WEEK_RE.search(ln) and ln not in lines:
                lines.append(ln)
    if not lines:
        return None, ""
    f_lines, t_lines, c_lines = [], [], []
    for ln in lines:
        if "가능 여부" in ln or "가능한지" in ln:  # "주차 가능 여부 확인" → 안내 문장이 아님
            continue
        if _park_key(ln, _PARK_FALSE):
            f_lines.append(ln)
        elif _park_key(ln, _PARK_TRUE):
            if _park_key(ln, _PARK_CAUTION) and "주차 가능" not in ln and "주차가능" not in ln:
                c_lines.append(ln)
            else:
                t_lines.append(ln)
        elif _park_key(ln, _PARK_CAUTION):
            c_lines.append(ln)
    if f_lines:
        best = max(f_lines, key=lambda s: ("대중교통" in s, len(s)))
        body = _park_snippet(best, _park_key(best, _PARK_FALSE))
        return False, (body if body.startswith("주차") else "주차 불가 — " + body)
    if t_lines:
        best = max(t_lines, key=lambda s: (("주차 가능" in s or "주차가능" in s), ("무료" in s or "요금" in s), -len(s)))
        raw_key = _park_key(best, _PARK_TRUE)
        body = _park_snippet(best, raw_key)
        if body.startswith("주차"):
            return True, body
        return True, "주차 가능 — " + _park_strip_lead(body)
    if c_lines:
        best = max(c_lines, key=lambda s: ("대중교통" in s, -len(s)))
        return None, _park_snippet(best, _park_key(best, _PARK_CAUTION) or "주차")
    return None, ""


def kopis_facility_parking(plc):
    """KOPIS 공연시설(prfplc) dict 의 parkinglot(Y/N) → (parking, parkingText)."""
    pl = str((plc or {}).get("parkinglot") or "").strip().upper()
    if pl == "Y":
        return True, "주차 가능"
    if pl == "N":
        return False, "주차 불가"
    return None, ""


# ------------------------------------------------------------------ KOPIS
def kopis_fields(det):
    """KOPIS 공연 상세(dict) → 상세 필드."""
    out = {}
    det = det or {}
    _put(out, "cast", det.get("prfcast"))
    _put(out, "crew", det.get("prfcrew"))
    _put(out, "runtime", det.get("prfruntime"))
    _put(out, "timeText", det.get("dtguidance"))
    _put(out, "targetText", det.get("prfage"))
    sty = clean_text(det.get("sty"))
    if len(sty) >= 15:
        out["description"] = sty
    org = _dedupe_join([det.get("entrpsnmH"), det.get("entrpsnmP"), det.get("entrpsnmA"), det.get("entrpsnm")])
    if org:
        out["organizer"] = org
    # 주차: 공연장(시설) 상세의 parkinglot(Y/N)
    fid = (det.get("mt10id") or "").strip()
    if fid:
        raw = _cache_bytes("kopis_prfplc_%s.xml" % fid)
        if raw:
            p, pt = kopis_facility_parking(_kopis_det_dict(raw))
            if pt:
                out["parking"] = p
                out["parkingText"] = pt
    return out


def _kopis_det_dict(xml_bytes):
    try:
        root = ET.fromstring(xml_bytes.decode("utf-8", "replace"))
    except Exception:  # noqa
        return {}
    db = root.find("db")
    return {c.tag: (c.text or "").strip() for c in db} if db is not None else {}


# ------------------------------------------------------------------ 서울시
SEOUL_LABEL_RE = re.compile(r"^[■◇○●▷\-*·\s]*(주최기관|주최\s*[·/]?\s*주관|주최|주관|출연진|출연자|출연)\s*[:：]\s*(.+)$")


def seoul_fields(fields, hs):
    """서울문화포털 상세(구조화 필드 dict + 상세 HTML) → 상세 필드."""
    out = {}
    fields = fields or {}
    _put(out, "timeText", fields.get("시간"))
    _put(out, "targetText", fields.get("대상"))
    c = clean_text(fields.get("문의"))
    if c and c not in ("없음", "-", "정보 없음"):
        out["contact"] = c
    sub = clean_text(fields.get("지하철"))
    if sub and sub not in ("없음", "-"):
        out["subway"] = sub
    desc = seoul_description(hs or "")
    if desc:
        p, pt = text_parking(desc)
        if pt:
            if p is not None:
                out["parking"] = p
            out["parkingText"] = pt
        org = None
        cast = None
        for line in desc.split("\n"):
            m = SEOUL_LABEL_RE.match(line.strip())
            if not m:
                continue
            label = re.sub(r"\s+", "", m.group(1))
            val = m.group(2).strip()
            if label.startswith("주최") or label.startswith("주관"):
                org = org or val
            elif label.startswith("출연"):
                cast = cast or val
        if org:
            out["organizer"] = org
        if cast:
            out["cast"] = cast
    return out


def seoul_description(hs):
    """서울문화포털 상세 HTML 의 '상세보기'(culture-content) 본문을 줄바꿈 있는 평문으로.

    본문 안에 <div> 가 중첩돼 있어 단순 정규식으로는 잘리므로, div 깊이를 세어
    짝이 맞는 </div> 까지를 잘라낸다.
    """
    m = re.search(r'<div class="culture-content">', hs or "")
    if not m:
        return ""
    start = m.end()
    depth = 1
    end = len(hs)
    for t in re.finditer(r"<div\b|</div\s*>", hs[start:], re.I):
        if t.group(0).lower().startswith("</"):
            depth -= 1
            if depth == 0:
                end = start + t.start()
                break
        else:
            depth += 1
    body = hs[start:end]
    body = re.sub(r"<(script|style)\b.*?</\1>", " ", body, flags=re.S | re.I)
    body = re.sub(r"<br\s*/?>|</p>|</div>|</li>|</h[1-6]>", "\n", body, flags=re.I)
    body = re.sub(r"<[^>]+>", "", body)
    body = html.unescape(body).replace("\u00a0", " ")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in body.split("\n")]
    lines = [ln for ln in lines if ln]
    txt = "\n".join(lines)
    return txt.strip() if len(txt) >= 15 else ""


def parse_seoul_fields(hs):
    """서울문화포털 상세 HTML 의 type-th/type-td 구조화 필드."""
    fields = {}
    for k, v in re.findall(
            r'<div class="type-th">\s*<span>([^<]+)</span>\s*</div>\s*<div class="type-td">\s*<span>(.*?)</span>',
            hs or "", re.S):
        fields[clean_text(k)] = clean_text(v)
    return fields


# ------------------------------------------------------------------ TourAPI
def tour_fields(ditem, common):
    """TourAPI detailIntro2(ditem) + detailCommon2(common) → 상세 필드."""
    out = {}
    ditem = ditem or {}
    common = common or {}
    _put(out, "timeText", ditem.get("playtime"))
    _put(out, "targetText", ditem.get("agelimit"))
    _put(out, "runtime", ditem.get("spendtimefestival"))
    _put(out, "program", ditem.get("program"))
    _put(out, "bookingText", ditem.get("bookingplace"))
    org = _dedupe_join([ditem.get("sponsor1"), ditem.get("sponsor2")])
    if org:
        out["organizer"] = org
    tel = clean_text(ditem.get("sponsor1tel")) or clean_text(common.get("tel"))
    if tel:
        out["contact"] = tel
    desc = clean_text(common.get("overview"))
    if len(desc) >= 15:
        # overview 안의 \n 은 줄바꿈으로 살린다
        raw = html.unescape(str(common.get("overview") or ""))
        raw = re.sub(r"<[^>]+>", " ", raw).replace("\u00a0", " ")
        lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in raw.split("\n")]
        lines = [ln for ln in lines if ln]
        out["description"] = "\n".join(lines).strip()
    # 주차: 상세 소개·프로그램·행사장 위치안내에 적힌 주차 안내만 발췌
    p, pt = text_parking(out.get("description", ""), out.get("program", ""), clean_text(ditem.get("placeinfo", "")))
    if pt:
        if p is not None:
            out["parking"] = p
        out["parkingText"] = pt
    return out


# ------------------------------------------------------------------ events.json 보강
def _cache_bytes(name, url=None, timeout=30):
    p = os.path.join(RAW, name)
    if os.path.exists(p) and os.path.getsize(p) > 0:
        return open(p, "rb").read()
    if not url:
        return None
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read()
            os.makedirs(RAW, exist_ok=True)
            with open(p, "wb") as f:
                f.write(body)
            time.sleep(0.1)
            return body
        except Exception:  # noqa
            time.sleep(1.2 * (attempt + 1))
    return None


def _tour_json(name, cid, key):
    """raw/tour_* 캐시 파일 읽기. 없으면(키 있으면) 호출해 캐시."""
    p = os.path.join(RAW, name)
    if os.path.exists(p) and os.path.getsize(p) > 0:
        try:
            return json.loads(open(p, encoding="utf-8").read())
        except Exception:  # noqa
            return {}
    if not key:
        return {}
    if name.startswith("tour_common_"):
        params = {"serviceKey": key, "MobileOS": "ETC", "MobileApp": "events-now", "_type": "json", "contentId": cid}
        url = TOUR_COMMON_URL + "?" + urllib.parse.urlencode(params, safe="")
    else:
        params = {"serviceKey": key, "MobileOS": "ETC", "MobileApp": "events-now", "_type": "json",
                  "contentId": cid, "contentTypeId": "15"}
        url = "https://apis.data.go.kr/B551011/KorService2/detailIntro2?" + urllib.parse.urlencode(params, safe="")
    raw = _cache_bytes(name, url)
    if not raw:
        return {}
    try:
        return json.loads(raw.decode("utf-8"))
    except Exception:  # noqa
        return {}


def _first_item(d):
    try:
        it = d["response"]["body"]["items"]["item"]
        return it[0] if isinstance(it, list) else it
    except Exception:  # noqa
        return {}


def details_for_event(ev, key=""):
    """행사 1건의 상세 필드 dict (캐시 기준)."""
    src = ev.get("source")
    eid = str(ev.get("id", ""))
    if src == "KOPIS":
        mid = eid.split("-", 1)[-1]
        raw = _cache_bytes("kopis_det_%s.xml" % mid)
        return kopis_fields(_kopis_det_dict(raw)) if raw else {}
    if src == "서울시":
        code = eid.split("-", 1)[-1]
        raw = _cache_bytes("seoul_det_%s.html" % code)
        hs = raw.decode("utf-8", "replace") if raw else ""
        return seoul_fields(parse_seoul_fields(hs), hs)
    if src == "TourAPI":
        cid = eid.split("-", 1)[-1]
        ditem = _first_item(_tour_json("tour_det_%s.json" % cid, cid, key)) if key or os.path.exists(
            os.path.join(RAW, "tour_det_%s.json" % cid)) else {}
        common = _first_item(_tour_json("tour_common_%s.json" % cid, cid, key))
        return tour_fields(ditem, common)
    if src == "COEX":
        return {"parking": True, "parkingText": PARKING_FACILITY_PAID}   # 코엑스 지하주차장
    if src == "KINTEX":
        return {"parking": True, "parkingText": PARKING_FACILITY_PAID}   # 킨텍스 주차장
    if src == "팝업큐레이션":
        p, pt = text_parking(ev.get("description", ""))
        d = {}
        if pt:
            if p is not None:
                d["parking"] = p
            d["parkingText"] = pt
        return d
    return {}


def apply_details(ev, fields):
    """빈 필드만 채운다(이미 값이 있으면 유지). parking=False 같은 거짓 불리언도 채운다."""
    n = 0
    for k, v in (fields or {}).items():
        if v is None or v == "":
            continue
        if ev.get(k) in (None, "", []):
            ev[k] = v
            n += 1
    return n


def main():
    with open(EVENTS, encoding="utf-8") as f:
        d = json.load(f)
    key = os.environ.get("DATA_GO_KR_API_KEY", "")
    stats = {}
    for ev in d["events"]:
        src = ev.get("source", "")
        st = stats.setdefault(src, {"n": 0, "filled": 0, "fields": {}})
        st["n"] += 1
        fields = details_for_event(ev, key)
        n = apply_details(ev, fields)
        st["filled"] += n
        for k in fields:
            if ev.get(k) == fields[k]:
                st["fields"][k] = st["fields"].get(k, 0) + 1
    with open(EVENTS, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    print("상세 필드 채움 현황 (출처별)")
    for src, st in stats.items():
        fs = ", ".join(f"{k} {v}" for k, v in sorted(st["fields"].items(), key=lambda x: -x[1]))
        print(f"  {src}: {st['n']}건, 채움 {st['filled']}개 | {fs}")
    # 필드별 최종 커버리지
    cov = {k: sum(1 for e in d["events"] if e.get(k)) for k in DETAIL_FIELDS}
    print("필드별 커버리지:", {k: v for k, v in cov.items() if v})
    print("총", len(d["events"]), "건 ->", EVENTS)


if __name__ == "__main__":
    main()

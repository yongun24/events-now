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
                 "contact", "description", "program", "bookingText", "subway")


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
        out["description"] = desc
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
    return {}


def apply_details(ev, fields):
    """빈 필드만 채운다(이미 값이 있으면 유지)."""
    n = 0
    for k, v in (fields or {}).items():
        if not v:
            continue
        if not ev.get(k):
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

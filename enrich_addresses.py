#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""events.json 상세 주소(address)·좌표(lat/lng) 보강 스크립트.

출처별 보강 방법
  - TourAPI : raw/tour_list_*.json(searchFestival2 응답)의 addr1 + addr2
  - COEX    : 고정 공식 주소 (서울특별시 강남구 영동대로 513 코엑스)
  - KOPIS   : raw/kopis_det_*.xml의 mt10id → /restful/prfplc/{mt10id} 의 adres·la·lo
              (공연장별 캐시 raw/kopis_prfplc_{mt10id}.xml, 중복 제거 후 1회만 호출)
  - 서울시  : raw/seoul_det_{code}.html 안의 `var address = '...'` (또는 markerLocations.addr)
  - KINTEX  : 기존 address 유지

API 키는 환경변수(KOPIS_API_KEY, DATA_GO_KR_API_KEY)로만 읽고 출력/파일에 쓰지 않는다.
"""
import os, re, sys, json, time, html, glob, shutil, urllib.request, urllib.parse
import xml.etree.ElementTree as ET

BASE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(BASE, "raw")
TMP = os.path.join(BASE, "tmp")
EVENTS = os.environ.get("EVENTS_JSON") or os.path.join(BASE, "docs", "events.json")
BACKUP = os.path.join(TMP, "events.before-addr.json")

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
KOPIS_UA = "Mozilla/5.0 (compatible; EventCollector/1.0)"
COEX_ADDR = "서울특별시 강남구 영동대로 513 코엑스"
KOPIS_PRFPLC = "https://kopis.or.kr/openApi/restful/prfplc/{id}"


def clean_text(s):
    if s is None:
        return ""
    s = html.unescape(str(s))
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def cache_get(name, url, headers=None, timeout=30):
    path = os.path.join(RAW, name)
    if os.path.exists(path) and os.path.getsize(path) > 0:
        with open(path, "rb") as f:
            return f.read()
    req = urllib.request.Request(url, headers=headers or {"User-Agent": UA})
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


def tight(s):
    """비교용: 공백·구두점 제거."""
    return re.sub(r"[\s\(\)\[\]·,~\-–—/]+", "", s or "").lower()


def tour_address(addr1, addr2, venue):
    a1 = clean_text(addr1)
    a2 = clean_text(addr2)
    if not a1:
        return a2
    if not a2:
        return a1
    # addr2가 장소명을 그대로 반복하는 경우(예: '간절곶', '구남로, 해운대해수욕장 일원')는 붙이지 않는다
    t1, t2, tv = tight(a1), tight(a2), tight(venue)
    if t2 and (t2 == tv or (tv and (tv in t2 or t2 in tv))):
        return a1
    if t2 and t2 in t1:
        return a1
    return a1 + " " + a2


def load_tour_list():
    m = {}
    for p in sorted(glob.glob(os.path.join(RAW, "tour_list_*.json"))):
        try:
            d = json.load(open(p, encoding="utf-8"))
            items = (d["response"]["body"].get("items") or {}).get("item") or []
            if isinstance(items, dict):
                items = [items]
            for it in items:
                m[str(it.get("contentid"))] = it
        except Exception as e:  # noqa
            print("  tour_list parse fail", os.path.basename(p), e)
    return m


def parse_seoul_address(code):
    p = os.path.join(RAW, f"seoul_det_{code}.html")
    if not os.path.exists(p):
        return ""
    hs = open(p, encoding="utf-8", errors="replace").read()
    m = re.search(r"var\s+address\s*=\s*'([^']*)'", hs) or re.search(r'var\s+address\s*=\s*"([^"]*)"', hs)
    a = clean_text(m.group(1)) if m else ""
    if not a:
        m = re.search(r'markerLocations\s*=\s*\[\s*\{\s*title:\s*"[^"]*"\s*,\s*addr:\s*"([^"]*)"', hs)
        a = clean_text(m.group(1)) if m else ""
    return a


def parse_kopis_mt10id(mid):
    p = os.path.join(RAW, f"kopis_det_{mid}.xml")
    if not os.path.exists(p):
        return ""
    s = open(p, encoding="utf-8", errors="replace").read()
    m = re.search(r"<mt10id>(.*?)</mt10id>", s)
    return m.group(1).strip() if m else ""


def read_prfplc_file(fid):
    p = os.path.join(RAW, f"kopis_prfplc_{fid}.xml")
    if not os.path.exists(p) or os.path.getsize(p) == 0:
        return {}
    raw = open(p, "rb").read()
    root = ET.fromstring(raw.decode("utf-8", "replace"))
    db = root.find("db")
    return {c.tag: (c.text or "").strip() for c in db} if db is not None else {}


def fetch_kopis_prfplc(key, fid):
    url = KOPIS_PRFPLC.format(id=urllib.parse.quote(fid)) + "?" + urllib.parse.urlencode({"service": key}, safe="")
    cache_get(f"kopis_prfplc_{fid}.xml", url, headers={"User-Agent": KOPIS_UA})
    return read_prfplc_file(fid)


def enrich(d, verbose=True):
    """d(events.json dict)를 제자리 보강. 출처별 통계 dict 반환."""
    events = d["events"]
    stats = {}

    # 1) TourAPI
    tour_map = load_tour_list()
    t_ok = t_miss = 0
    for e in events:
        if e.get("source") != "TourAPI":
            continue
        cid = str(e.get("id", "")).split("-", 1)[-1]
        it = tour_map.get(cid)
        if it:
            addr = tour_address(it.get("addr1", ""), it.get("addr2", ""), e.get("venue", ""))
        else:
            addr = ""
        if addr:
            e["address"] = addr
            t_ok += 1
        else:
            t_miss += 1
    stats["TourAPI"] = {"address": t_ok, "missing": t_miss}

    # 2) COEX
    c_ok = 0
    for e in events:
        if e.get("source") == "COEX":
            e["address"] = e.get("address") or COEX_ADDR
            c_ok += 1
    stats["COEX"] = {"address": c_ok, "missing": 0}

    # 3) KOPIS (공연장 ID 중복 제거 후 1회씩만 조회)
    kopis_events = [e for e in events if e.get("source") == "KOPIS"]
    fid_cache = {}
    need = []
    for e in kopis_events:
        mid = str(e.get("id", "")).split("-", 1)[-1]
        fid = parse_kopis_mt10id(mid)
        fid_cache[e["id"]] = fid
        if fid and not os.path.exists(os.path.join(RAW, f"kopis_prfplc_{fid}.xml")):
            need.append(fid)
    need = sorted(set(need))
    k_ok = k_miss = 0
    key = os.environ.get("KOPIS_API_KEY", "")
    plc = {}
    for fid, e in [(fid_cache.get(e["id"], ""), e) for e in kopis_events]:
        if not fid:
            continue
        if fid not in plc:
            if os.path.exists(os.path.join(RAW, f"kopis_prfplc_{fid}.xml")):
                plc[fid] = read_prfplc_file(fid)
            elif key:
                try:
                    plc[fid] = fetch_kopis_prfplc(key, fid)
                    if verbose:
                        print("  kopis prfplc", fid, plc[fid].get("adres", "")[:40])
                except Exception as ex:  # noqa
                    print("  kopis prfplc fail", fid, ex)
                    plc[fid] = {}
            else:
                plc[fid] = {}
        info = plc.get(fid) or {}
        addr = clean_text(info.get("adres", ""))
        if addr:
            e["address"] = addr
            k_ok += 1
        else:
            k_miss += 1
        la, lo = info.get("la", ""), info.get("lo", "")
        try:
            if la and lo:
                e["lat"] = round(float(la), 6)
                e["lng"] = round(float(lo), 6)
        except Exception:
            pass
    stats["KOPIS"] = {"address": k_ok, "missing": k_miss, "new_fetches": len(need), "venues": len(plc)}

    # 4) 서울시
    s_ok = s_miss = 0
    for e in events:
        if e.get("source") != "서울시":
            continue
        code = str(e.get("id", "")).split("-", 1)[-1]
        addr = parse_seoul_address(code)
        if addr:
            e["address"] = addr
            s_ok += 1
        else:
            s_miss += 1
    stats["서울시"] = {"address": s_ok, "missing": s_miss}

    # 5) KINTEX: 기존 유지
    kx = [e for e in events if e.get("source") == "KINTEX"]
    stats["KINTEX"] = {"address": sum(1 for e in kx if e.get("address")), "missing": sum(1 for e in kx if not e.get("address"))}
    return stats


def main():
    os.makedirs(TMP, exist_ok=True)
    with open(EVENTS, encoding="utf-8") as f:
        d = json.load(f)
    if not os.path.exists(BACKUP):
        shutil.copyfile(EVENTS, BACKUP)
        print("backup ->", BACKUP)
    stats = enrich(d)
    with open(EVENTS, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    print(json.dumps(stats, ensure_ascii=False, indent=1))
    # 출처별 최종 커버리지
    srcs = {}
    for e in d["events"]:
        s = srcs.setdefault(e.get("source"), [0, 0, 0])
        s[0] += 1
        s[1] += 1 if e.get("address") else 0
        s[2] += 1 if e.get("lat") is not None and e.get("lng") is not None else 0
    for k, v in srcs.items():
        print(f"{k}: {v[0]}건, address {v[1]}/{v[0]}, latlng {v[2]}/{v[0]}")
    print("->", EVENTS)


if __name__ == "__main__":
    main()

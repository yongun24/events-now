#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""events.json 대표 이미지(imageUrl) 보강.

- 서울시: raw/seoul_det_<cultcode>.html 안의 대표 이미지(/cmmn/file/imageSrc.do?...)를 절대 URL로.
- KINTEX: 공식 행사 목록(list.do)의 썸네일(/imageView.do?atchmnflNo=...&fileseq=1)을 제목·기간으로 매칭.
- TourAPI·KOPIS·COEX의 기존 imageUrl은 그대로 둔다.

실행: python3 work/event-app-api-4sources/enrich_images.py
"""
import html
import json
import os
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(BASE, "raw")
EVENTS = os.environ.get("EVENTS_JSON") or os.path.join(BASE, "docs", "events.json")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
SEOUL_HOST = "https://culture.seoul.go.kr"
KINTEX_HOST = "https://www.kintex.com"

# 수집 창은 collect.py 와 같은 규칙: 실행일(KST) 오늘부터 90일 뒤까지 (collect.py 와 같은 KINTEX 목록 캐시를 재사용한다)
_NOW_KST = datetime.now(timezone(timedelta(hours=9)))
WINDOW_START = _NOW_KST.strftime("%Y-%m-%d")
WINDOW_END = (_NOW_KST.date() + timedelta(days=90)).strftime("%Y-%m-%d")


def kintex_list_cache_name(st):
    return "kintex_list_%s_%s_%s.html" % (WINDOW_START.replace("-", ""), WINDOW_END.replace("-", ""), st)


def norm_title(t):
    t = html.unescape(t or "")
    t = t.replace("\u2018", "'").replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')
    return re.sub(r"[\s'\"`]+", "", t).lower()


def seoul_image(code):
    p = os.path.join(RAW, f"seoul_det_{code}.html")
    if not os.path.exists(p):
        return ""
    hs = open(p, encoding="utf-8", errors="replace").read()
    m = re.search(r'<img[^>]+src="(/cmmn/file/imageSrc\.do\?[^"]+)"', hs)
    if not m:
        return ""
    return SEOUL_HOST + html.unescape(m.group(1))


def fetch_kintex_list(st):
    """KINTEX 공식 행사 목록(수집 창: 오늘~+90일)을 raw/에 캐시하며 읽는다."""
    path = os.path.join(RAW, kintex_list_cache_name(st))
    if not (os.path.exists(path) and os.path.getsize(path) > 0):
        q = urllib.parse.urlencode({"searchType": st, "searchStartDt": WINDOW_START, "searchEndDt": WINDOW_END})
        req = urllib.request.Request(KINTEX_HOST + "/web/ko/event/list.do?" + q, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=20) as r:
            body = r.read()
        with open(path, "wb") as f:
            f.write(body)
        time.sleep(0.3)
    return open(path, encoding="utf-8", errors="replace").read()


def kintex_items():
    items = []
    for st in ("12", "11", "23", "D"):
        try:
            t = fetch_kintex_list(st)
        except Exception as e:  # noqa
            print("  kintex list fail", st, e)
            continue
        blocks = re.findall(r'<a class="btn-square-item[^"]*"[^>]*>(.*?)</a>', t, re.S)
        for b in blocks:
            mi = re.search(r'src="(/imageView\.do\?[^"]+)"', b)
            mt = re.search(r'class="item-subject">(.*?)</div>', b, re.S)
            md = re.search(r'class="item-date">(.*?)</div>', b, re.S)
            if not (mi and mt):
                continue
            title = html.unescape(re.sub(r"<[^>]+>", "", mt.group(1))).strip()
            dates = html.unescape(re.sub(r"<[^>]+>", "", md.group(1))).strip() if md else ""
            m = re.match(r"(\d{4})\.(\d{2})\.(\d{2})\s*~\s*(\d{4})\.(\d{2})\.(\d{2})", dates)
            span = None
            if m:
                g = m.groups()
                span = (f"{g[0]}-{g[1]}-{g[2]}", f"{g[3]}-{g[4]}-{g[5]}")
            items.append({"title": title, "img": KINTEX_HOST + html.unescape(mi.group(1)), "span": span})
    return items


def main():
    d = json.load(open(EVENTS, encoding="utf-8"))
    ev = d["events"]
    added = {"서울시": 0, "KINTEX": 0}
    missing_seoul = []

    for e in ev:
        if e["source"] == "서울시" and not e.get("imageUrl"):
            code = e["id"].split("-", 1)[1]
            u = seoul_image(code)
            if u:
                e["imageUrl"] = u
                added["서울시"] += 1
            else:
                missing_seoul.append(e["id"])

    kitems = kintex_items()
    kmap = {}
    for it in kitems:
        kmap.setdefault(norm_title(it["title"]), []).append(it)
    for e in ev:
        if e["source"] == "KINTEX" and not e.get("imageUrl"):
            cands = kmap.get(norm_title(e["title"]), [])
            if not cands:
                # 제목이 살짝 다른 경우: 포함 관계 + 기간 겹침
                key = norm_title(e["title"])
                cands = [it for k, v in kmap.items() for it in v
                         if (key and (key in k or k in key)) and it["span"]
                         and it["span"][0] <= e["endDate"] and e["startDate"] <= it["span"][1]]
            if cands:
                e["imageUrl"] = cands[0]["img"]
                added["KINTEX"] += 1

    # 상대 경로·테마 배경 같은 실제 행사 이미지가 아닌 값은 비운다(프런트는 컬러 썸네일로 대체).
    cleared = []
    for e in ev:
        u = e.get("imageUrl") or ""
        if u and not re.match(r"^https://[a-z0-9.-]+/[^\s]+", u, re.I):
            cleared.append(e["id"])
            e["imageUrl"] = ""
        elif u and "bg-hoverexhibition" in u.lower():
            cleared.append(e["id"])
            e["imageUrl"] = ""

    with open(EVENTS, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)

    from collections import Counter
    c = Counter((e["source"], bool(e.get("imageUrl"))) for e in ev)
    print("added", added, "| cleared", cleared, "| seoul missing", len(missing_seoul), missing_seoul[:5])
    print("kintex list items", len(kitems))
    for s in ("TourAPI", "KOPIS", "COEX", "서울시", "KINTEX"):
        tot = sum(1 for e in ev if e["source"] == s)
        has = c[(s, True)]
        print(f"  {s}: {has}/{tot}")


if __name__ == "__main__":
    main()

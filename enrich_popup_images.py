#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""팝업큐레이션(popup_curated.json) 30건의 대표 이미지(imageUrl) 보강.

각 항목의 officialUrl 기사·공지 페이지에서 og:image / twitter:image 를 뽑아
- https 주소만 채택(혼합 콘텐츠·미니앱 image_map 은 https 만 허용)
- 실제로 내려받아 HTTP 200 + 이미지 시그니처(JPEG/PNG/GIF/WEBP/BMP/AVIF) + 크기(200B~4MB) 확인
- 인스타그램처럼 차단·로그인 벽이 있는 곳은 우회하지 않고 빈 값 유지

실행: python3 work/events-now/enrich_popup_images.py [--dry-run]
      python3 work/events-now/enrich_popup_images.py --out tmp/og/popup_og_result.json
"""
import argparse
import html as html_mod
import json
import os
import re
import sys
import time
from urllib.parse import urljoin, urlparse

import requests

BASE = os.path.dirname(os.path.abspath(__file__))
CURATED = os.path.join(BASE, "popup_curated.json")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
PAGE_TIMEOUT = 15
IMG_TIMEOUT = 12
MIN_BYTES = 200
MAX_BYTES = 4 * 1024 * 1024

_META_TAG_RE = re.compile(r"<meta\b[^>]*>", re.I)
_META_ATTR_RE = re.compile(r"([a-zA-Z:_-]+)\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))")
_IMG_BAD_WORDS = ("logo", "favicon", "noimage", "no_image", "no-img", "default", "blank", "og_default",
                  "sns_default", "common_img", "common/img", "icon_", "opengraph_default")
_BLOCKED_HOSTS = ("instagram.com", "www.instagram.com", "instagr.am", "facebook.com", "x.com", "twitter.com")


def sniffs_image(b):
    if not b:
        return ""
    if b[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if b[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "image/webp"
    if b[:2] == b"BM":
        return "image/bmp"
    if b[4:12] in (b"ftypavif", b"ftypavis"):
        return "image/avif"
    return ""


def meta_candidates(page):
    """페이지 HTML 에서 대표 이미지 후보(og:image 우선 → twitter:image)."""
    out = []
    for tag in _META_TAG_RE.findall(page or ""):
        attrs = {}
        for m in _META_ATTR_RE.finditer(tag):
            attrs[m.group(1).lower()] = html_mod.unescape(
                m.group(2) if m.group(2) is not None else (m.group(3) if m.group(3) is not None else m.group(4) or ""))
        key = (attrs.get("property") or attrs.get("name") or "").strip().lower()
        if key in ("og:image", "og:image:url", "og:image:secure_url", "twitter:image", "twitter:image:src"):
            content = re.sub(r"\s+", " ", attrs.get("content", "")).strip()
            if content:
                out.append((0 if key.startswith("og:image") else 1, content))
    out.sort(key=lambda x: x[0])
    seen = []
    for _, u in out:
        if u not in seen:
            seen.append(u)
    return seen


def normalize_url(u, page_url):
    u = (u or "").strip().strip('"').strip("'")
    if not u:
        return ""
    if u.startswith("//"):
        return "https:" + u
    if u.startswith("/"):
        return urljoin(page_url, u)
    if re.match(r"^https?://", u, re.I):
        return u
    if re.match(r"^[a-z0-9.-]+\.[a-z]{2,}/", u, re.I):
        return "https://" + u
    return urljoin(page_url, u)


def acceptable(u, page_host):
    if not u or not u.startswith("https://"):
        return False
    low = u.lower()
    if ".svg" in low or low.endswith(".ico"):
        return False
    if any(w in low for w in _IMG_BAD_WORDS):
        return False
    if len(u) > 500:
        return False
    host = urlparse(u).netloc.lower()
    if not host or host in ("localhost",) or "." not in host:
        return False
    return True


def fetch_page(url):
    r = requests.get(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.5",
    }, timeout=PAGE_TIMEOUT, allow_redirects=True)
    raw = r.content[:3_000_000]
    ct = r.headers.get("Content-Type", "")
    for enc in ("utf-8", "euc-kr"):
        try:
            page = raw.decode(enc)
            if enc == "utf-8" or "<meta" in page.lower():
                break
        except UnicodeDecodeError:
            page = raw.decode("utf-8", "replace")
    return r.status_code, r.url, page, ct


def check_image(url, referer=""):
    """이미지 URL 실제 확인 → (ok, info dict). 리다이렉트 최종 주소와 시그니처·크기까지 본다."""
    headers = {"User-Agent": UA, "Accept": "image/webp,image/*,*/*;q=0.8"}
    if referer:
        headers["Referer"] = referer
    try:
        r = requests.get(url, headers=headers, timeout=IMG_TIMEOUT, stream=True, allow_redirects=True)
    except Exception as e:  # noqa: BLE001
        return False, {"reason": "요청 실패: %s" % type(e).__name__}
    try:
        if r.status_code != 200:
            return False, {"reason": "HTTP %s" % r.status_code, "final": r.url}
        final = r.url
        if not final.startswith("https://"):
            return False, {"reason": "https 아님(최종 %s)" % final[:40], "final": final}
        chunks, total = [], 0
        for chunk in r.iter_content(64 * 1024):
            if not chunk:
                continue
            total += len(chunk)
            if total > MAX_BYTES:
                return False, {"reason": "4MB 초과", "final": final}
            chunks.append(chunk)
        data = b"".join(chunks)
    except Exception as e:  # noqa: BLE001
        return False, {"reason": "본문 오류: %s" % type(e).__name__, "final": getattr(r, "url", url)}
    finally:
        r.close()
    ct = sniffs_image(data)
    if not ct:
        return False, {"reason": "이미지 시그니처 아님(Content-Type %s)" % (r.headers.get("Content-Type", "")[:40]), "final": final}
    if len(data) < MIN_BYTES:
        return False, {"reason": "파일 %dB(200B 미만)" % len(data), "final": final}
    return True, {"final": final, "ctype": ct, "bytes": len(data), "host": urlparse(final).netloc.lower()}


def upgrade_thumb(u, base_bytes=0):
    """언론사 CMS 썸네일(…/news/thumbnail/YYYYMM/이름_v150.jpg)이면 같은 사진의 원본(…/news/photo/YYYYMM/이름.jpg|png)을 찾아본다.
    원본이 200·이미지 시그니처로 확인되고 더 크면 그 주소를 쓴다. 없으면 썸네일 주소 그대로."""
    m = re.match(r"^(https://[^/]+)/news/thumbnail/(\d{6})/([^/]+)_v\d+\.(?:jpg|jpeg|png|gif)(?:\?.*)?$", u, re.I)
    if not m:
        return "", None
    origin, ym, name = m.group(1), m.group(2), m.group(3)
    for ext in ("jpg", "png", "gif"):
        cand = "%s/news/photo/%s/%s.%s" % (origin, ym, name, ext)
        ok, info = check_image(cand)
        if ok and info.get("bytes", 0) >= max(base_bytes, 1):
            return cand, info
    return "", None


def extract_for(item):
    url = (item.get("officialUrl") or "").strip()
    if not url:
        return {"ok": False, "reason": "officialUrl 없음"}
    host = urlparse(url).netloc.lower()
    if host in _BLOCKED_HOSTS or any(host.endswith("." + h) for h in _BLOCKED_HOSTS):
        return {"ok": False, "reason": "인스타그램/소셜 로그인 벽 — 우회하지 않음"}
    try:
        status, final_url, page, ct = fetch_page(url)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "reason": "페이지 요청 실패: %s" % type(e).__name__}
    if status != 200:
        return {"ok": False, "reason": "페이지 HTTP %s" % status}
    cands = meta_candidates(page)
    if not cands:
        return {"ok": False, "reason": "og:image/twitter:image 메타 없음"}
    tried = []
    for c in cands:
        u = normalize_url(c, final_url)
        if u.startswith("http://"):
            # https 페이지의 혼합 콘텐츠·미니앱 화이트리스트(https만) 때문에 https 판을 먼저 시도
            u = "https://" + u[len("http://"):]
        if not acceptable(u, urlparse(final_url).netloc.lower()):
            tried.append((u[:120], "형식 필터(https/로고/기본이미지 등)"))
            continue
        # 실제 로딩과 같은 조건(Referer 없음 — 웹은 referrerpolicy=no-referrer, 미니앱 api/img 도 Referer 를 보내지 않는다)
        ok, info = check_image(u)
        if ok:
            chosen, cinfo = u, info
            if info["final"] != u:
                # 리다이렉트로 최종 주소가 바뀌면 최종 주소를 채택(같은 https)
                ok2, info2 = check_image(info["final"])
                if ok2:
                    chosen, cinfo = info["final"], info2
            up, uinfo = upgrade_thumb(chosen, cinfo.get("bytes", 0))
            if up:
                chosen, cinfo = up, uinfo
            return {"ok": True, "imageUrl": chosen, "info": cinfo, "source": "og:image", "page": final_url}
        tried.append((u[:120], info.get("reason", "")))
    return {"ok": False, "reason": "후보 이미지 실패: " + "; ".join("%s (%s)" % (a, b) for a, b in tried[:3]), "candidates": cands[:4]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--out", default="")
    ap.add_argument("--only", default="", help="특정 id 하나만 다시 확인")
    args = ap.parse_args()

    with open(CURATED, encoding="utf-8") as f:
        src = json.load(f)
    items = src.get("items", [])
    results = {}
    page_cache = {}
    for it in items:
        iid = it["id"]
        if args.only and iid != args.only:
            continue
        if it.get("imageUrl") and not args.only:
            results[iid] = {"ok": True, "imageUrl": it["imageUrl"], "source": "기존 값 유지"}
            continue
        url = (it.get("officialUrl") or "").strip()
        # 같은 기사 URL 을 쓰는 항목은 페이지 결과를 재사용하지 않고 항목별로 확인(캐시는 요청만 줄임)
        res = extract_for(it)
        results[iid] = res
        print(("OK  " if res.get("ok") else "FAIL"), iid, "→", res.get("imageUrl", res.get("reason"))[:140])
        time.sleep(0.4)

    ok_n = sum(1 for r in results.values() if r.get("ok"))
    print("\n== %d/%d 확보" % (ok_n, len(results)))
    if args.out:
        outp = args.out if os.path.isabs(args.out) else os.path.join(BASE, args.out)
        os.makedirs(os.path.dirname(outp), exist_ok=True)
        with open(outp, "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=1)
        print("saved", outp)
    if args.dry_run or args.only:
        return
    # 반영: popup_curated.json 의 imageUrl 갱신
    changed = 0
    for it in items:
        r = results.get(it["id"]) or {}
        if r.get("ok") and r.get("imageUrl") and not it.get("imageUrl"):
            it["imageUrl"] = r["imageUrl"]
            changed += 1
    with open(CURATED, "w", encoding="utf-8") as f:
        json.dump(src, f, ensure_ascii=False, indent=1)
    print("popup_curated.json updated:", changed)


if __name__ == "__main__":
    main()

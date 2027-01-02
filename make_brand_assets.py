#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""지금 행사 브랜드 키트 자산 생성 (확정 아이콘: downloads/events-now-balloons-1-pink.png).

만드는 것 (docs/assets/):
  icon-512.png, icon-192.png, apple-touch-icon.png(180), favicon-32.png,
  brand-mark.png(64, 상단 제목줄용 둥근 모서리), og-image.png(1200×630)
그리고 docs/manifest.webmanifest.
"""
import base64
import io
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(BASE, "..", ".."))
SRC = os.path.join(ROOT, "downloads", "events-now-balloons-1-pink.png")
OUT = os.path.join(BASE, "docs", "assets")
os.makedirs(OUT, exist_ok=True)

src = Image.open(SRC).convert("RGB")
assert src.size == (1024, 1024), src.size

# 1) 아이콘 — 원본 비율 그대로 LANCZOS 축소
for name, size in [("icon-512.png", 512), ("icon-192.png", 192), ("apple-touch-icon.png", 180), ("favicon-32.png", 32)]:
    im = src.resize((size, size), Image.LANCZOS)
    im.save(os.path.join(OUT, name), optimize=True)

# 2) 상단 제목줄용 작은 브랜드 마크(64×64, 둥근 모서리 + 투명 바깥)
mark = src.resize((256, 256), Image.LANCZOS).convert("RGBA")
mask = Image.new("L", (256, 256), 0)
ImageDraw.Draw(mask).rounded_rectangle([0, 0, 255, 255], radius=64, fill=255)
mark.putalpha(mask)
mark = mark.resize((64, 64), Image.LANCZOS)
mark.save(os.path.join(OUT, "brand-mark.png"), optimize=True)
buf = io.BytesIO()
mark.save(buf, format="PNG", optimize=True)
print("brand-mark base64 chars:", len(base64.b64encode(buf.getvalue())))

# 3) OG 이미지 1200×630
W, H = 1200, 630
BG = "#FFD6DC"
og = Image.new("RGB", (W, H), BG)
# 은은한 장식 원 (여백을 해치지 않게 아주 옅게)
deco = Image.new("RGBA", (W, H), (0, 0, 0, 0))
dd = ImageDraw.Draw(deco)
dd.ellipse([820, -190, 1420, 410], fill=(255, 255, 255, 70))
dd.ellipse([-160, 380, 320, 860], fill=(255, 236, 239, 150))
og = Image.alpha_composite(og.convert("RGBA"), deco).convert("RGB")

# 왼쪽: 흰색 둥근 카드 + 풍선 이미지
card = Image.new("RGBA", (W, H), (0, 0, 0, 0))
cd = ImageDraw.Draw(card)
# 그림자
sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
ImageDraw.Draw(sh).rounded_rectangle([86, 96, 566, 576], radius=64, fill=(150, 60, 80, 70))
sh = sh.filter(ImageFilter.GaussianBlur(22))
card = Image.alpha_composite(card, sh)
ImageDraw.Draw(card).rounded_rectangle([80, 80, 560, 560], radius=64, fill=(255, 255, 255, 255))
tile = src.resize((424, 424), Image.LANCZOS)
tmask = Image.new("L", (424, 424), 0)
ImageDraw.Draw(tmask).rounded_rectangle([0, 0, 423, 423], radius=44, fill=255)
card.paste(tile, (108, 108), tmask)
og = Image.alpha_composite(og.convert("RGBA"), card).convert("RGB")

# 오른쪽: 타이틀 · 서브 · 얇은 포인트 바 · 주소
FONT_BOLD = "/workspace/.fonts/promo/NanumGothic-ExtraBold.ttf"
FONT_SUB = "/workspace/.fonts/promo/NanumGothic-Bold.ttf"
if not os.path.exists(FONT_BOLD):
    FONT_BOLD = "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf"
if not os.path.exists(FONT_SUB):
    FONT_SUB = FONT_BOLD

d = ImageDraw.Draw(og)
TITLE = "지금 행사"
SUB = "전시 · 팝업 · 공연 · 축제 · 스타 일정"
URL = "yongun24.github.io/events-now"


def fit(text, font_path, start, max_w):
    size = start
    while size > 12:
        f = ImageFont.truetype(font_path, size)
        if f.getbbox(text)[2] - f.getbbox(text)[0] <= max_w:
            return f, size
        size -= 2
    return ImageFont.truetype(font_path, 12), 12


LEFT = 612
MAXW = W - LEFT - 72
f_title, s_title = fit(TITLE, FONT_BOLD, 126, MAXW)
f_sub, s_sub = fit(SUB, FONT_SUB, 40, MAXW)
f_url, s_url = fit(URL, FONT_SUB, 24, MAXW)
print("og font sizes:", s_title, s_sub, s_url)

INK = "#2B1A20"
SUB_COL = "#7C4753"
ACCENT = "#F0718A"
d.text((LEFT, 232), TITLE, font=f_title, fill=INK)
# 포인트 바
d.rounded_rectangle([LEFT + 4, 398, LEFT + 100, 408], radius=5, fill=ACCENT)
d.text((LEFT, 436), SUB, font=f_sub, fill=SUB_COL)
d.text((LEFT, 544), URL, font=f_url, fill="#A06C78")
# og-image.png(1200×630)는 손으로 고른 확정본이 docs/assets/ 에 있다 — 기존 파일이 있으면 덮어쓰지 않는다.
# (처음부터 다시 만들 때만: python3 make_brand_assets.py --force-og)
_OG = os.path.join(OUT, "og-image.png")
if os.path.exists(_OG) and "--force-og" not in sys.argv:
    print("og-image.png: 확정본 유지(덮어쓰지 않음)")
else:
    og.save(_OG, optimize=True)

# 4) manifest.webmanifest
manifest = {
    "name": "지금 행사",
    "short_name": "지금 행사",
    "description": "전국 전시·박람회·축제·공연·팝업 일정을 한눈에. 지금 볼 수 있는 행사를 기간·장소·지도와 함께 보여줍니다.",
    "lang": "ko",
    "start_url": "/events-now/",
    "scope": "/events-now/",
    "display": "standalone",
    "theme_color": "#FFD6DC",
    "background_color": "#FFD6DC",
    "icons": [
        {"src": "assets/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
        {"src": "assets/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
    ],
}
with open(os.path.join(BASE, "docs", "manifest.webmanifest"), "w", encoding="utf-8") as f:
    json.dump(manifest, f, ensure_ascii=False, indent=2)
    f.write("\n")

for fn in sorted(os.listdir(OUT)):
    p = os.path.join(OUT, fn)
    im = Image.open(p)
    print(fn, im.size, im.mode, os.path.getsize(p), "bytes")

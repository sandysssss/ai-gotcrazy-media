"""Render reel08 'MEETING' (1080x1920, 30 fps) from real take-B screencast frames + the Pexels hook clip.
usage: python render.py [--subs line_times.json] [--dur 34.0] [--out final/reel_v1_video.mp4] [--sheet]
"""
import argparse, bisect, json, math, subprocess, textwrap
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
RAW, FIN = ROOT / "raw", ROOT / "final"
ap = argparse.ArgumentParser()
ap.add_argument("--subs"); ap.add_argument("--dur", type=float, default=34.0)
ap.add_argument("--out", default=str(FIN / "reel_v1_video.mp4")); ap.add_argument("--only", type=float, nargs="*")
A = ap.parse_args()

W, H, FPS = 1080, 1920, 30
S = 1.5                      # source px per CSS px (screencast came out at the window DPR 1.5)
TIM = json.loads((RAW / "timings.json").read_text())["B2"]
T0 = TIM["t_rec_start"]; ENTER = TIM["enter_s"]; DONE = TIM["done_s"]; ELAPSED = TIM["elapsed_enter_to_done"]
FR = json.loads((RAW / "takeB2/frames.json").read_text())
FT = [ts - T0 for ts, _ in FR]
SM = json.loads((RAW / "takeB2/scrollmap.json").read_text())       # [t, name, scrollTop, err]
SM_T = [r[0] for r in SM]
LAY = json.loads((RAW / "layoutB2/layout.json").read_text(encoding="utf-8"))
PROMPT = (ROOT / "prompt_v2.txt").read_text(encoding="utf-8").strip()

F = lambda name, size: ImageFont.truetype(f"C:/Windows/Fonts/{name}", size)
F_HOOK = F("seguibl.ttf", 92); F_TXT = F("seguibl.ttf", 66); F_SUB = F("segoeuib.ttf", 54)
F_CARD = F("segoeui.ttf", 40); F_CARDB = F("segoeuib.ttf", 40); F_MONO = F("consolab.ttf", 58); F_SMALL = F("segoeuib.ttf", 26)
ACCENT = (217, 119, 87)       # Claude orange
INK = (20, 20, 19)

# ---------- helpers ----------
def ease(x): x = min(max(x, 0.0), 1.0); return x * x * (3 - 2 * x)
def lerp(a, b, x): return a + (b - a) * x
_cache = {}
def src_frame(t):
    """Real screencast frame shown at recording time t (seconds from rec start); privacy patch applied."""
    i = max(0, bisect.bisect_right(FT, t) - 1)
    if i in _cache: return _cache[i]
    im = Image.open(RAW / "takeB2/frames" / FR[i][1]).convert("RGB")
    if FT[i] < ENTER + 0.3:   # home screen still visible: greeting + recent-artifact cards -> solid background patch
        bg = im.getpixel((10, 600))
        d = ImageDraw.Draw(im)
        d.rectangle([0, int(135 * S), im.width, int(232 * S)], fill=bg)         # "Good afternoon, <name>" (CSS y~165-200)
        if FT[i] < 8.0:
            d.rectangle([0, int(232 * S), im.width, int(440 * S)], fill=bg)     # recent artifacts row (CSS y~255-415)
    if len(_cache) > 40: _cache.clear()
    _cache[i] = im
    return im

def scroll_at(t):
    i = bisect.bisect_right(SM_T, t) - 1
    if i < 0: return 0
    if i + 1 >= len(SM): return SM[i][2]
    a, b = SM[i], SM[i + 1]
    return a[2] if b[0] - a[0] > 1.5 else lerp(a[2], b[2], (t - a[0]) / max(1e-6, b[0] - a[0]))

def view(t, cx, cy, z):
    """Crop around (cx, cy) in viewport CSS px at zoom z (z=1 -> 430 CSS px wide), scaled to 1080x1920."""
    im = src_frame(t)
    cw = 430 / z; ch = cw * H / W
    cx = min(max(cx, cw / 2), 430 - cw / 2); cy = min(max(cy, ch / 2), 932 - ch / 2)
    box = [max(0, (cx - cw / 2) * S), max(0, (cy - ch / 2) * S), min(im.width, (cx + cw / 2) * S), min(im.height, (cy + ch / 2) * S)]
    out = im.resize((W, H), Image.LANCZOS, box=box)
    k = W / cw   # out px per CSS px
    return out, (lambda x, y: ((x - (cx - cw / 2)) * k, (y - (cy - ch / 2)) * k)), k

def boxes(pat, text=None):
    r = []
    for b in LAY["boxes"]:
        if b["pat"] == pat and (text is None or (b.get("text") or "").startswith(text)): r += b["rects"]
    return r

def pill_text(img, txt, y, font=F_TXT, fg=(255, 255, 255), bg=(20, 20, 19, 225), pad=(34, 18), alpha=1.0):
    if alpha <= 0: return
    d = ImageDraw.Draw(img, "RGBA")
    lines = txt.split("\n")
    sizes = [d.textbbox((0, 0), l, font=font) for l in lines]
    lh = max(s[3] - s[1] for s in sizes) + 14
    tw = max(s[2] - s[0] for s in sizes)
    x0 = (W - 120 - tw) // 2 + 0     # keep clear of the right 120 px IG rail
    x0 = max(60, x0)
    bh = lh * len(lines) + 2 * pad[1] - 14
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0)); od = ImageDraw.Draw(ov)
    od.rounded_rectangle([x0 - pad[0], y, x0 + tw + pad[0], y + bh], 28, fill=bg[:3] + (int(bg[3] * alpha),))
    for i, l in enumerate(lines):
        od.text((x0, y + pad[1] + i * lh - sizes[i][1]), l, font=font, fill=fg + (int(255 * alpha),))
    img.alpha_composite(ov) if img.mode == "RGBA" else img.paste(Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB"))

ZONE = (470, 1260)
def in_zone(y0, y1): return y0 >= ZONE[0] and y1 <= ZONE[1]
def ring(d, x0, y0, x1, y1, p, color=ACCENT, w=7):
    if p <= 0 or not in_zone(y0, y1): return
    s = 1 + 0.35 * (1 - ease(p))
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2; hw, hh = (x1 - x0) / 2 * s + 14, (y1 - y0) / 2 * s + 10
    a = int(255 * min(1, p * 2))
    d.rounded_rectangle([cx - hw, cy - hh, cx + hw, cy + hh], 18, outline=color + (a,), width=w)

def timer(img, secs, stopped, alpha=1.0):
    if alpha <= 0: return
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    v = int(round(secs)) if stopped else int(secs)
    s = f"{v // 60}:{v % 60:02d}"
    d.rectangle([0, 140, W, 290], fill=(16, 16, 15, int(225 * alpha)))
    x1, y0 = W - 140, 151
    tw = d.textbbox((0, 0), "0:00", font=F_MONO)[2]
    x0 = x1 - tw - 60
    col = (46, 160, 90) if stopped else (60, 60, 58)
    d.rounded_rectangle([x0, y0, x1, y0 + 128], 26, fill=col + (int(245 * alpha),))
    d.text((60, y0 + 40), "Claude, real run", font=F_SMALL, fill=(235, 233, 228, int(230 * alpha)))
    d.text((x0 + 30, y0 + 12), s, font=F_MONO, fill=(255, 255, 255, int(255 * alpha)))
    lab = "DONE" if stopped else "REAL TIME"
    lw = d.textbbox((0, 0), lab, font=F_SMALL)[2]
    d.text(((x0 + x1 - lw) / 2, y0 + 86), lab, font=F_SMALL, fill=(255, 255, 255, int(220 * alpha)))
    img.paste(Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB"))

def card(base, alpha=1.0, save_pulse=None, end_text=None):
    """Full prompt card over a blurred real frame."""
    FC, FCB, lh = (F_CARD, F_CARDB, 52) if save_pulse is None else (F("segoeui.ttf", 34), F("segoeuib.ttf", 34), 44)
    bg = base.filter(ImageFilter.GaussianBlur(26))
    bg = Image.blend(bg, Image.new("RGB", (W, H), (0, 0, 0)), 0.35)
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    x0, x1, y0 = 54, W - 130, 150
    lines = []
    for para in PROMPT.split("\n"):
        if not para.strip(): lines.append(""); continue
        cur = ""
        for w_ in para.split(" "):
            t = (cur + " " + w_).strip()
            if d.textlength(t, font=FC) > (x1 - x0 - 64): lines.append(cur); cur = w_
            else: cur = t
        lines.append(cur)
    yb = y0 + 40 + len(lines) * lh + 34
    d.rounded_rectangle([x0, y0, x1, yb], 34, fill=(24, 24, 23, int(244 * alpha)), outline=(80, 80, 76, int(255 * alpha)), width=2)
    y = y0 + 34
    for l in lines:
        bold = l[:2] in ("1)", "2)", "3)", "4)", "5)")
        if bold:
            head, _, rest = l.partition(":")
            d.text((x0 + 32, y), head + ":", font=FCB, fill=ACCENT + (int(255 * alpha),))
            hw = d.textlength(head + ":", font=FCB)
            d.text((x0 + 32 + hw, y), rest, font=FC, fill=(240, 238, 232, int(255 * alpha)))
        else:
            d.text((x0 + 32, y), l, font=FC, fill=(240, 238, 232, int(255 * alpha)))
        y += lh
    if save_pulse is not None:   # Instagram-style save (bookmark) icon pulse + end text
        sc = 1 + 0.18 * abs(math.sin(save_pulse * math.pi * 1.6))
        cx, cy, s = W // 2 - 60, yb + 62, 36 * sc
        pts = [(cx - s * .62, cy - s), (cx + s * .62, cy - s), (cx + s * .62, cy + s), (cx, cy + s * .45), (cx - s * .62, cy + s)]
        d.polygon(pts, fill=(255, 255, 255, 255))
    img = Image.alpha_composite(bg.convert("RGBA"), ov).convert("RGB")
    if end_text:
        pill_text(img, end_text, yb + 120 if save_pulse is not None else yb + 60, font=F("seguibl.ttf", 56), bg=(217, 119, 87, 240))
    return img, yb

def subtitles(img, t, subs):
    for s in subs:
        if s["start"] - 0.05 <= t <= s["end"] + 0.15:
            txt = s["line"]
            d = ImageDraw.Draw(img)
            words = txt.split()
            for size in (54, 50, 46, 42):
                fnt = F("segoeuib.ttf", size)
                if d.textlength(txt, font=fnt) <= 880: lines = [txt]; break
                best = min(range(1, len(words)), key=lambda k: max(d.textlength(" ".join(words[:k]), font=fnt), d.textlength(" ".join(words[k:]), font=fnt)))
                lines = [" ".join(words[:best]), " ".join(words[best:])]
                if max(d.textlength(l, font=fnt) for l in lines) <= 880: break
            lh = int(size * 1.26)
            yc = 1500 if t >= 29.5 else 1450
            y = yc - (len(lines) * lh) // 2
            for l in lines:
                tw = d.textlength(l, font=fnt)
                x = max(56, (W - 120 - tw) / 2 + 20)
                ov = Image.new("RGBA", img.size, (0, 0, 0, 0)); od = ImageDraw.Draw(ov)
                bb = od.textbbox((x, y), l, font=fnt)
                od.rounded_rectangle([bb[0] - 22, bb[1] - 14, bb[2] + 22, bb[3] + 16], 20, fill=(20, 20, 19, 217))
                img.paste(Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB"))
                d = ImageDraw.Draw(img)
                d.text((x, y), l, font=fnt, fill="white", stroke_width=2, stroke_fill=(10, 10, 10))
                y += lh + 12
            return

# ---------- hook clip (Pexels 7431863, real footage) ----------
HOOK_DIR = RAW / "hook_frames"
def hook_frames():
    if not HOOK_DIR.exists():
        HOOK_DIR.mkdir()
        subprocess.run(["ffmpeg", "-v", "error", "-ss", "9.0", "-t", "3.8", "-i", str(FIN / "src/pexels_7431863.mp4"),
                        "-vf", "crop=1215:2160:1530:0,scale=1080:1920:flags=lanczos,fps=30", "-q:v", "2",
                        str(HOOK_DIR / "h%04d.jpg")], check=True)
    return sorted(HOOK_DIR.glob("h*.jpg"))
HF = hook_frames()

# ---------- shots ----------
DUR = A.dur
SUBS = json.loads(Path(A.subs).read_text()) if A.subs else []
TBL_ASK = [r for r in boxes("/^ASK/")]
ASK_CELLS = [(b["rects"][0]["x"], b["rects"][0]["y"], b["rects"][0]["x"] + b["rects"][0]["w"], b["rects"][0]["y"] + b["rects"][0]["h"])
             for b in LAY["boxes"] if b["pat"] == "/^ASK/" and b["text"].startswith("ASK") and 1000 < b["rects"][0]["y"] < 1700]
print("ASK cells", len(ASK_CELLS))
Q_8DEC = boxes("/8 Dec had already passed/") + boxes("/10 Dec \\(tomorrow\\) or 10 Jan/")
EMAIL_TO = [(r["x"], r["y"], r["x"] + r["w"], r["y"] + r["h"]) for r in boxes("/^To (Omar|Priya|Maya|Lena)/")]
print("To lines", len(EMAIL_TO), "date rects", len(Q_8DEC))
RISK = boxes("BLOCK:H3", "5) Risk") + boxes("BLOCK:STRONG", "Final prices to Priya")
CARD_BASE = None

def frame(t):
    global CARD_BASE
    img = None; overlay_txt = None; tmr = None
    if t < 2.5:                                         # 1 HOOK
        u = t / 2.5
        hi = min(len(HF) - 1, int((0.4 + t) * 30))      # src 9.4 -> 11.9 s: ends while the lid is closing
        im = Image.open(HF[hi]).convert("RGB")
        z = lerp(1.25, 1.45, ease(u))
        cw, ch = W / z, H / z
        cx = min(max(573, cw / 2), W - cw / 2); yb = 1900
        img = im.resize((W, H), Image.LANCZOS, box=(cx - cw / 2, yb - ch, cx + cw / 2, yb))
        pill_text(img, "Meeting over.\nWork not.", 330, font=F_HOOK, bg=(20, 20, 19, 230))
    elif t < 6.0:                                       # 2 TYPING x8
        u = (t - 2.5) / 3.5
        st = 3.0 + (t - 2.5) * (10.0 / 3.5)
        z = 1.15; cy = 932 - (430 / z) * H / W / 2
        img, _, _ = view(st, 215, cy, z)
        overlay_txt = ("Paste this after\nany meeting", 230)
    elif t < 8.5:                                       # 3 FULL PROMPT CARD
        if CARD_BASE is None: CARD_BASE, _, _ = view(44.0, 215, 466, 1.0)
        img, _ = card(CARD_BASE, alpha=ease((t - 6.0) / 0.25))
    elif t < 10.5:                                      # 4 PASTE + ENTER (real speed x1.8)
        u = (t - 8.5) / 2.0
        st = 43.0 + (t - 8.5) * 1.5
        img, _, _ = view(st, 215, 932 - (430 / 1.15) * H / W / 2, 1.15)
        tmr = (max(0.0, st - ENTER), False, ease(u * 4))
    elif t < 14.0:                                      # 5 STREAMING, timer runs to the true value
        u = (t - 10.5) / 3.5
        st = lerp(ENTER + 0.4, DONE, u)
        z = 1.16; cy = 380
        img, _, _ = view(st, 215, cy, z)
        tmr = (min(ELAPSED, st - ENTER), st >= DONE - 0.01, 1)
    elif t < 18.5:                                      # 6 ACTION TABLE + ASK rings
        u = (t - 14.0) / 4.5
        st = lerp(109.0, 111.8, u); sc = scroll_at(st)
        z = 430 / 283; ccy = lerp(1060, 1560, ease(u)); ccx = 34 + 283 / 2
        img, m, k = view(st, ccx, ccy - sc, z)
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
        for i, (x0, y0, x1, y1) in enumerate(sorted(ASK_CELLS, key=lambda b: (b[1], b[0]))):
            a0 = m(x0, y0 - sc); a1 = m(x1, y1 - sc)
            ring(d, a0[0], a0[1], a1[0], a1[1], 1.0 if t > 14.5 else (t - 14.1) / 0.4)
        img = Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")
        overlay_txt = ("It won't guess.", 230); tmr = (ELAPSED, True, 1)
    elif t < 22.5:                                      # 7 OPEN QUESTIONS: dates with no month
        u = (t - 18.5) / 4.0
        st = lerp(113.0, 113.9, u); sc = scroll_at(st)
        z = 1.16; ccy = 1915; ccx = 215
        img, m, k = view(st, ccx, ccy - sc, z)
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
        for i, r in enumerate(Q_8DEC):
            p = (t - 19.0 - 0.25 * i) / 0.35
            if p <= 0: continue
            a0 = m(r["x"], r["y"] - sc); a1 = m(r["x"] + r["w"], r["y"] + r["h"] - sc)
            if not in_zone(a0[1], a1[1]): continue
            ww = (a1[0] - a0[0]) * min(1, p)
            d.rectangle([a0[0], a0[1] - 2, a0[0] + ww, a1[1] + 2], fill=ACCENT + (70,))
            d.rectangle([a0[0], a1[1] + 2, a0[0] + ww, a1[1] + 9], fill=ACCENT + (255,))
        img = Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")
        overlay_txt = ("It caught dates\nwith no month.", 230); tmr = (ELAPSED, True, 1)
    elif t < 27.0:                                      # 8 EMAILS scroll (real scroll, slowed slightly)
        u = (t - 22.5) / 4.5
        st = lerp(115.4, 119.6, u); sc = scroll_at(st)
        img, m, k = view(st, 215, 470, 1.16)
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
        for (x0, y0, x1, y1) in EMAIL_TO:
            a0 = m(x0, y0 - sc); a1 = m(x1, y1 - sc)
            ring(d, a0[0], a0[1], a1[0], a1[1], 1)
        img = Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")
        overlay_txt = (f"{len(EMAIL_TO)} emails ready in 0:{int(round(ELAPSED)):02d}", 230); tmr = (ELAPSED, True, 1)
    elif t < 29.5:                                      # 9 RISK + copy click
        u = (t - 27.0) / 2.5
        st = lerp(120.3, 123.0, u); sc = scroll_at(st)
        img, m, k = view(st, 215, 420, 1.16)
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
        if RISK:
            r = RISK[0]; a0 = m(r["x"], r["y"] - sc); a1 = m(r["x"] + 120, r["y"] + r["h"] - sc)
            ring(d, a0[0], a0[1], a1[0], a1[1], min(1, (t - 27.3) / 0.4))
        img = Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")
        tmr = (ELAPSED, True, 1)
    else:                                               # 10 PROMPT CARD + SAVE pulse + CTA
        u = (t - 29.5)
        base, _, _ = view(123.0, 215, 466, 1.0)
        img, yb = card(base, alpha=ease(u / 0.25), save_pulse=u, end_text="SAVE this · Comment MEETING")
    if overlay_txt: pill_text(img, overlay_txt[0], 330)
    if tmr: timer(img, *tmr)
    if SUBS: subtitles(img, t, SUBS)
    return img

if __name__ == "__main__":
    if A.only:
        for t in A.only:
            frame(t).save(f"W:/claude-reel-push/reel08-v2/_v3_{t:05.2f}.jpg", quality=90)
        raise SystemExit
    n = int(round(DUR * FPS))
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                          "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(FPS),
                          "-movflags", "+faststart", A.out], stdin=subprocess.PIPE)
    for i in range(n):
        p.stdin.write(frame(i / FPS).tobytes())
        if i % 150 == 0: print("frame", i, "/", n, flush=True)
    p.stdin.close(); p.wait()
    print("wrote", A.out)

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
    FC, FCB, lh = (F_CARD, F_CARDB, 52) if save_pulse is None else (F("segoeui.ttf", 32), F("segoeuib.ttf", 32), 41)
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
        pill_text(img, end_text, yb + 112 if save_pulse is not None else yb + 60, font=F("seguibl.ttf", 56), bg=(217, 119, 87, 240))
    return img, yb

def sub_chunks(s):
    import re
    parts = [p.strip() for p in re.split(r"(?<=[.?!])\s+", s["line"]) if p.strip()]
    merged = []
    for p in parts:
        if merged and len(merged[-1]) + len(p) < 52: merged[-1] += " " + p
        else: merged.append(p)
    tot = sum(len(p) for p in merged); t0 = s["start"]; out = []
    for p in merged:
        d = (s["end"] - s["start"]) * len(p) / tot; out.append((t0, t0 + d, p)); t0 += d
    return out
def subtitles(img, t, subs):
    for s0 in subs:
      for (a, b, txt) in sub_chunks(s0):
        if a - 0.05 <= t <= b + (0.15 if b == s0["end"] else 0):
            d = ImageDraw.Draw(img)
            words = txt.split()
            for size in (54, 50, 46, 42):
                fnt = F("segoeuib.ttf", size)
                if d.textlength(txt, font=fnt) <= 880: lines = [txt]; break
                best = min(range(1, len(words)), key=lambda k: max(d.textlength(" ".join(words[:k]), font=fnt), d.textlength(" ".join(words[k:]), font=fnt)))
                lines = [" ".join(words[:best]), " ".join(words[best:])]
                if max(d.textlength(l, font=fnt) for l in lines) <= 880: break
            lh = int(size * 1.26)
            yc = 1522 if t >= CARD_T else 1450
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

# ---------- hook clip (Pexels 7431863) + step-1 clip (Pexels 6963831) ----------
HOOK_DIR = RAW / "hook_frames"
HF = sorted(HOOK_DIR.glob("h*.jpg"))
PH_DIR = RAW / "phone_frames"
if not PH_DIR.exists():
    PH_DIR.mkdir()
    subprocess.run(["ffmpeg", "-v", "error", "-ss", "0", "-t", "3.6", "-i", str(FIN / "src/pexels_6963831.mp4"),
                    "-vf", "crop=810:1440:1015:0,scale=1080:1920:flags=lanczos,fps=30", "-q:v", "2", str(PH_DIR / "p%04d.jpg")], check=True)
PF = sorted(PH_DIR.glob("p*.jpg"))

DUR = A.dur
SUBS = json.loads(Path(A.subs).read_text()) if A.subs else []
ASK_CELLS = [(b["rects"][0]["x"], b["rects"][0]["y"], b["rects"][0]["x"] + b["rects"][0]["w"], b["rects"][0]["y"] + b["rects"][0]["h"])
             for b in LAY["boxes"] if b["pat"] == "/^ASK/" and b["text"].startswith("ASK") and 1000 < b["rects"][0]["y"] < 1700]
Q_DATES = boxes("/8 Dec had already passed/") + boxes("/10 Dec \\(tomorrow\\) or 10 Jan/")
EMAIL_TO = [(r["x"], r["y"], r["x"] + r["w"], r["y"] + r["h"]) for r in boxes("/^To (Omar|Priya|Maya|Lena)/")]
DEC = boxes("BLOCK:H3", "1) Decisions")
RISK = boxes("BLOCK:H3", "5) Risk")
print("ASK", len(ASK_CELLS), "dates", len(Q_DATES), "To", len(EMAIL_TO), "dec", len(DEC), "risk", len(RISK))

# shot boundaries (timed to the A3 voice lines)
T_INTRO, T_S1, T_S2, T_CARD, T_PASTE, T_S3, T_DEC, T_TBL, T_Q, T_MAIL, T_RISK, T_ALL, CARD_T = \
    2.5, 5.4, 14.3, 16.7, 19.7, 22.5, 26.7, 30.5, 36.7, 41.3, 46.3, 49.7, 51.6
CARD_BASE = None
STEP2_TXT = "STEP 2 · Paste the prompt\n+ transcript"
INPUT_CY = 932 - (430 / 1.15) * H / W / 2


def overlay(img, ov_fn):
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov); ov_fn(d)
    return Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")


def badge_label(img, num, txt, y=330, alpha=1.0):
    """Section label: orange numbered badge + text on a dark pill."""
    d = ImageDraw.Draw(img); f = F_TXT
    tw = d.textlength(txt, font=f); bw = 92
    x0 = max(56, (W - 120 - (tw + bw + 24)) / 2)
    def draw(od):
        od.rounded_rectangle([x0 - 26, y, x0 + bw + tw + 30, y + 104], 28, fill=(20, 20, 19, int(230 * alpha)))
        od.ellipse([x0, y + 14, x0 + 76, y + 90], fill=ACCENT + (int(255 * alpha),))
        nb = od.textbbox((0, 0), str(num), font=F_TXT)
        od.text((x0 + 38 - (nb[2] - nb[0]) / 2 - nb[0], y + 52 - (nb[3] - nb[1]) / 2 - nb[1]), str(num), font=F_TXT, fill=(255, 255, 255, int(255 * alpha)))
        tb = od.textbbox((0, 0), txt, font=f)
        od.text((x0 + bw + 6, y + 52 - (tb[3] - tb[1]) / 2 - tb[1]), txt, font=f, fill=(255, 255, 255, int(255 * alpha)))
    return overlay(img, draw)


def step_label(img, step, txt, y=330):
    return badge_label(img, step, "STEP " + str(step) + " · " + txt, y) if False else badge_label(img, step, txt, y)


def frame(t):
    global CARD_BASE
    img = None; label = None; tmr = None
    if t < T_INTRO:                                       # HOOK (Pexels laptop close)
        u = t / T_INTRO
        hi = min(len(HF) - 1, int((0.4 + t) * 30))
        im = Image.open(HF[hi]).convert("RGB")
        z = lerp(1.25, 1.45, ease(u)); cw, ch = W / z, H / z
        cx = min(max(573, cw / 2), W - cw / 2); yb = 1900
        img = im.resize((W, H), Image.LANCZOS, box=(cx - cw / 2, yb - ch, cx + cw / 2, yb))
        pill_text(img, "Meeting over.\nWork not.", 330, font=F_HOOK, bg=(20, 20, 19, 230))
    elif t < T_S1:                                        # INTRO: real B2 input
        st = 3.0 + (t - T_INTRO) * 2.0
        img, _, _ = view(st, 215, INPUT_CY, 1.15)
        label = ("pill", "3 steps. 54 seconds.")
    elif t < T_S2:                                        # STEP 1 (Pexels phone voice recording)
        u = (t - T_S1) / (T_S2 - T_S1)
        if t < 7.0:                                       # real phone voice-recording clip, real speed
            QF = sorted((RAW / "phone_full").glob("q*.jpg"))
            fg = Image.open(QF[min(len(QF) - 1, int((t - T_S1) * 30))]).convert("RGB")
            bg = fg.resize((int(fg.width * H / fg.height), H), Image.LANCZOS)
            bg = bg.crop(((bg.width - W) // 2, 0, (bg.width - W) // 2 + W, H)).filter(ImageFilter.GaussianBlur(30))
            img = Image.blend(bg, Image.new("RGB", (W, H), (0, 0, 0)), 0.45)
            img.paste(fg.resize((W, int(fg.height * W / fg.width)), Image.LANCZOS), (0, 1010))
        else:                                             # the real demo transcript in the claude.ai input (B2 rec 45.9 s)
            v = (t - 7.0) / (T_S2 - 7.0)
            img, _, _ = view(45.9, 215, lerp(470, 600, ease(v)), 1.15)
        img = overlay(img, lambda d: d.rectangle([0, 300, W, 1010], fill=(16, 16, 15, 150)))
        label = ("step", 1, "STEP 1 · Get a transcript")
        bullets = ["Phone recorder (iPhone iOS 18+,\nGoogle Recorder)", "Zoom / Meet / Teams transcript\n(if your plan has it)", "No recording?\nRough notes work"]
        for i, bt in enumerate(bullets):
            ts = T_S1 + 1.6 + i * 2.4
            if t >= ts:
                pill_text(img, bt, 470 + i * 175, font=F("segoeuib.ttf", 46), bg=(20, 20, 19, 225), alpha=ease((t - ts) / 0.3))
    elif t < T_CARD:                                      # STEP 2a typing (sped up)
        st = 13.0 + (t - T_S2) * (27.0 / (T_CARD - T_S2))
        img, _, _ = view(st, 215, INPUT_CY, 1.15)
        label = ("step", 2, STEP2_TXT)
    elif t < T_PASTE:                                     # STEP 2b full prompt card
        if CARD_BASE is None: CARD_BASE, _, _ = view(44.0, 215, 466, 1.0)
        img, _ = card(CARD_BASE, alpha=ease((t - T_CARD) / 0.25))
    elif t < T_S3:                                        # STEP 2c real paste + Enter
        st = 43.0 + (t - T_PASTE) * (3.0 / (T_S3 - T_PASTE))
        img, _, _ = view(st, 215, INPUT_CY, 1.15)
        label = ("step", 2, STEP2_TXT)
        tmr = (max(0.0, st - ENTER), False, 1)
    elif t < T_DEC:                                       # STEP 3 streaming, real time
        u = (t - T_S3) / (T_DEC - T_S3)
        st = lerp(ENTER + 0.4, DONE, u)
        img, _, _ = view(st, 215, 380, 1.16)
        label = ("step", 3, "STEP 3 · Read what it built")
        tmr = (min(ELAPSED, st - ENTER), st >= DONE - 0.01, 1)
    elif t < T_TBL:                                       # 1) Decisions
        u = (t - T_DEC) / (T_TBL - T_DEC)
        st = lerp(100.2, 104.3, u); sc = scroll_at(st)
        img, m, k = view(st, 215, 560, 1.16)
        def dr(d):
            for r in DEC:
                a0 = m(r["x"], r["y"] - sc); a1 = m(r["x"] + 92, r["y"] + r["h"] - sc)
                ring(d, a0[0], a0[1], a1[0], a1[1], min(1, (t - T_DEC - 0.3) / 0.4))
        img = overlay(img, dr); label = ("badge", 1, "Decisions: one line each"); tmr = (ELAPSED, True, 1)
    elif t < T_Q:                                         # 2) table + ASK rings, two holds on whole rows
        kk = W / 283; ch = 283 * H / W; top_out = 478
        c1 = 1014 - 4 - top_out / kk + ch / 2; c2 = 1455 - 4 - top_out / kk + ch / 2
        mid = (T_TBL + T_Q) / 2
        if t < mid - 0.25:   u = (t - T_TBL) / (mid - 0.25 - T_TBL); st = lerp(109.1, 110.3, u); ccy = c1
        elif t < mid + 0.25: u = (t - mid + 0.25) / 0.5; st = lerp(110.3, 111.1, u); ccy = lerp(c1, c2, ease(u))
        else:                u = (t - mid - 0.25) / (T_Q - mid - 0.25); st = lerp(111.1, 112.2, u); ccy = c2
        sc = scroll_at(st)
        img, m, k = view(st, 34 + 283 / 2, ccy - sc, 430 / 283)
        def dr(d):
            for (x0, y0, x1, y1) in ASK_CELLS:
                p0 = m(x0, y0 - sc); p1 = m(x1, y1 - sc); ring(d, p0[0], p0[1], p1[0], p1[1], 1)
            d.rectangle([0, 140, W, 462], fill=(16, 16, 15, 255))
        img = overlay(img, dr); label = ("badge", 2, "Who does what, by when"); tmr = (ELAPSED, True, 1)
    elif t < T_MAIL:                                      # 3) open questions
        u = (t - T_Q) / (T_MAIL - T_Q)
        st = lerp(113.0, 113.9, u); sc = scroll_at(st)
        img, m, k = view(st, 215, 1915 - sc, 1.16)
        def dr(d):
            for i, r in enumerate(Q_DATES):
                p = (t - T_Q - 0.5 - 0.25 * i) / 0.35
                if p <= 0: continue
                a0 = m(r["x"], r["y"] - sc); a1 = m(r["x"] + r["w"], r["y"] + r["h"] - sc)
                if not in_zone(a0[1], a1[1]): continue
                ww = (a1[0] - a0[0]) * min(1, p)
                d.rectangle([a0[0], a0[1] - 2, a0[0] + ww, a1[1] + 2], fill=ACCENT + (70,))
                d.rectangle([a0[0], a1[1] + 2, a0[0] + ww, a1[1] + 9], fill=ACCENT + (255,))
        img = overlay(img, dr); label = ("badge", 3, "What's still unclear"); tmr = (ELAPSED, True, 1)
    elif t < T_RISK:                                      # 4) emails
        u = (t - T_MAIL) / (T_RISK - T_MAIL)
        st = lerp(115.4, 119.6, u); sc = scroll_at(st)
        img, m, k = view(st, 215, 470, 1.16)
        def dr(d):
            for (x0, y0, x1, y1) in EMAIL_TO:
                a0 = m(x0, y0 - sc); a1 = m(x1, y1 - sc); ring(d, a0[0], a0[1], a1[0], a1[1], 1)
        img = overlay(img, dr); label = ("badge", 4, f"{len(EMAIL_TO)} emails, ready to send"); tmr = (ELAPSED, True, 1)
    elif t < T_ALL:                                       # 5) risk + real copy click
        u = (t - T_RISK) / (T_ALL - T_RISK)
        st = lerp(120.3, 123.0, u); sc = scroll_at(st)
        img, m, k = view(st, 215, 420, 1.16)
        def dr(d):
            for r in RISK:
                a0 = m(r["x"], r["y"] - sc); a1 = m(r["x"] + 70, r["y"] + r["h"] - sc)
                ring(d, a0[0], a0[1], a1[0], a1[1], min(1, (t - T_RISK - 0.3) / 0.4))
        img = overlay(img, dr); label = ("badge", 5, "What will slip"); tmr = (ELAPSED, True, 1)
    elif t < CARD_T:                                      # whole answer, fast real scroll
        u = (t - T_ALL) / (CARD_T - T_ALL)
        st = lerp(104.6, 122.2, u)
        img, _, _ = view(st, 215, 470, 1.16)
        label = ("pill", f"All in 0:{int(round(ELAPSED)):02d}"); tmr = (ELAPSED, True, 1)
    else:                                                 # prompt card + save + CTA
        u = t - CARD_T
        base, _, _ = view(123.0, 215, 466, 1.0)
        img, yb = card(base, alpha=ease(u / 0.25), save_pulse=u, end_text="SAVE this · Comment MEETING")
        pill_text(img, "Want a full tutorial? Comment TUTORIAL", yb + 216, font=F("segoeuib.ttf", 40), bg=(20, 20, 19, 235), alpha=ease((u - 0.3) / 0.3))
    if tmr: timer(img, *tmr)
    if label:
        if label[0] == "pill": pill_text(img, label[1], 330)
        elif label[0] == "step": pill_text(img, label[2], 330, font=F("seguibl.ttf", 58), bg=(217, 119, 87, 242))
        else: img = badge_label(img, label[1], label[2])
    if SUBS: subtitles(img, t, SUBS)
    return img


if __name__ == "__main__":
    if A.only:
        for t in A.only:
            frame(t).save(f"W:/claude-reel-push/reel08-v2/_v5_{t:05.2f}.jpg", quality=90)
        raise SystemExit
    n = int(round(DUR * FPS))
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                          "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(FPS),
                          "-movflags", "+faststart", A.out], stdin=subprocess.PIPE)
    for i in range(n):
        p.stdin.write(frame(i / FPS).tobytes())
        if i % 300 == 0: print("frame", i, "/", n, flush=True)
    p.stdin.close(); p.wait()
    print("wrote", A.out)

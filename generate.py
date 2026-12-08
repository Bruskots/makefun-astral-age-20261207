#!/usr/bin/env python3
"""ASTRAL AGE: The Hooded Traveller — procedural video generator.

Renders 8 hero frames (1080x1920) with PIL + numpy, assembles a 45s
vertical video with ffmpeg (slow Ken Burns drift + crossfades), and
synthesizes a dreamy synth-pad soundtrack in numpy. No external assets.
"""
import math
import os
import random
import subprocess
import sys
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H = 1080, 1920
FPS = 24
DUR = 45.0
SHOT = DUR / 8.0          # 5.625 s per shot
FADE = 0.5
CLIP = SHOT + FADE        # clip length fed to xfade
HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, "work")


# ---------------------------------------------------------------- helpers
def vgrad(w, h, top, mid, bottom):
    """Vertical three-stop gradient as an RGB array."""
    t = np.linspace(0, 1, h)[:, None, None]
    top = np.array(top, float)
    mid = np.array(mid, float)
    bot = np.array(bottom, float)
    upper = top + (mid - top) * np.clip(t * 2, 0, 1)
    lower = mid + (bot - mid) * np.clip(t * 2 - 1, 0, 1)
    arr = np.where(t < 0.5, upper, lower)
    return np.repeat(np.repeat(arr, w, axis=1), 1, axis=2).astype(np.uint8)


def img_from(arr):
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def screen(base, layer):
    """Screen-blend a layer image onto a base image."""
    b = np.asarray(base).astype(np.float32)
    l = np.asarray(layer).astype(np.float32)
    out = 255.0 - (255.0 - b) * (255.0 - l) / 255.0
    return img_from(out)


def glow_layer(size, draw_fn, blur=18):
    """Draw shapes on black, blur, return the glow image."""
    layer = Image.new("RGB", size, (0, 0, 0))
    d = ImageDraw.Draw(layer)
    draw_fn(d)
    return layer.filter(ImageFilter.GaussianBlur(blur))


def stars(img, n, seed, y0=0, y1=1.0, bright=1.0):
    rng = random.Random(seed)
    d = ImageDraw.Draw(img)
    for _ in range(n):
        x = rng.uniform(0, W)
        y = rng.uniform(y0 * H, y1 * H)
        r = rng.choice([1, 1, 1, 2, 2, 3])
        v = int(rng.uniform(120, 255) * bright)
        tint = rng.choice([(255, 255, 255), (200, 220, 255), (255, 230, 200),
                           (230, 200, 255)])
        c = tuple(min(255, int(ch * v / 255)) for ch in tint)
        d.ellipse([x - r, y - r, x + r, y + r], fill=c)
        if r >= 3 and rng.random() < 0.5:
            d.line([x - r * 3, y, x + r * 3, y], fill=c, width=1)
            d.line([x, y - r * 3, x, y + r * 3], fill=c, width=1)
    return img


def nebula(img, seed, blobs):
    """Soft coloured clouds: blobs = (cx, cy, radius, colour, alpha)."""
    layer = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(layer)
    for (cx, cy, r, col, a) in blobs:
        d.ellipse([cx - r, cy - r, cx + r, cy + r],
                  fill=tuple(int(c * a) for c in col))
    layer = layer.filter(ImageFilter.GaussianBlur(90))
    return screen(img, layer)


def ring_glow(img, cx, cy, rx, ry, colour, width=10, blur=14, arc=None):
    """A glowing ellipse ring, optionally an arc (start, end degrees)."""
    def draw(d):
        box = [cx - rx, cy - ry, cx + rx, cy + ry]
        if arc:
            d.arc(box, arc[0], arc[1], fill=colour, width=width)
        else:
            d.ellipse(box, outline=colour, width=width)
    g = glow_layer((W, H), draw, blur=blur)
    img = screen(img, g)
    d = ImageDraw.Draw(img)
    box = [cx - rx, cy - ry, cx + rx, cy + ry]
    if arc:
        d.arc(box, arc[0], arc[1], fill=colour, width=max(2, width // 3))
    else:
        d.ellipse(box, outline=colour, width=max(2, width // 3))
    return img


def runes_on_ring(img, cx, cy, rx, ry, n, seed, colour, size=26):
    rng = random.Random(seed)
    d = ImageDraw.Draw(img)
    glyphs = ["ᚠ", "ᚱ", "ᛟ", "ᛞ", "ᛝ", "ᛜ", "ᛗ", "ᛚ", "ᚨ", "ᛋ", "ᛏ", "ᛒ"]
    for i in range(n):
        a = 2 * math.pi * i / n
        x = cx + rx * math.cos(a)
        y = cy + ry * math.sin(a)
        d.text((x - size / 2, y - size / 2), rng.choice(glyphs),
               fill=colour, font=None)
    return img


def traveller(d, x, y, s, cloak=(16, 10, 34), rim=(190, 150, 255)):
    """Hooded traveller silhouette standing at (x, y) = feet, height s."""
    w = s * 0.42
    # cloak body
    d.polygon([(x - w * 0.42, y), (x - w * 0.30, y - s * 0.62),
               (x - w * 0.16, y - s * 0.80), (x + w * 0.16, y - s * 0.80),
               (x + w * 0.30, y - s * 0.62), (x + w * 0.42, y)],
              fill=cloak)
    # shoulders / hood
    d.ellipse([x - w * 0.30, y - s * 0.98, x + w * 0.30, y - s * 0.66],
              fill=cloak)
    d.polygon([(x - w * 0.24, y - s * 0.78), (x, y - s * 1.02),
               (x + w * 0.24, y - s * 0.78)], fill=cloak)
    # face shadow with two faint glowing eyes
    d.ellipse([x - w * 0.13, y - s * 0.92, x + w * 0.13, y - s * 0.76],
              fill=(4, 2, 10))
    d.ellipse([x - w * 0.075, y - s * 0.885, x - w * 0.02, y - s * 0.845],
              fill=(220, 200, 255))
    d.ellipse([x + w * 0.02, y - s * 0.885, x + w * 0.075, y - s * 0.845],
              fill=(220, 200, 255))
    # rim light on the cloak edge
    d.line([x + w * 0.30, y - s * 0.62, x + w * 0.42, y],
           fill=rim, width=3)
    d.arc([x - w * 0.30, y - s * 0.98, x + w * 0.30, y - s * 0.66],
          -60, 60, fill=rim, width=3)
    return d


def chrome_ridge(d, y_base, peaks, fill_top, fill_bot):
    """Jagged chrome ridge polygon across the frame."""
    pts = [(0, H)] + [(x, y) for (x, y) in peaks] + [(W, H)]
    d.polygon(pts, fill=fill_bot)
    # bright crest line
    crest = [(0, peaks[0][1])] + peaks + [(W, peaks[-1][1])]
    d.line(crest, fill=fill_top, width=4)
    return d


def monolith(d, x, y_top, y_bot, wdt, edge=(200, 220, 255), face=(38, 34, 66)):
    d.polygon([(x - wdt, y_bot), (x - wdt * 0.7, y_top),
               (x + wdt * 0.5, y_top - 40), (x + wdt, y_bot)], fill=face)
    d.line([(x - wdt * 0.7, y_top), (x + wdt * 0.5, y_top - 40)],
           fill=edge, width=4)
    d.line([(x - wdt * 0.7, y_top), (x - wdt, y_bot)], fill=edge, width=3)
    return d


# ---------------------------------------------------------------- shots
def shot1():
    img = img_from(vgrad(W, H, (24, 8, 52), (74, 24, 110), (12, 6, 26)))
    img = nebula(img, 11, [(300, 380, 420, (150, 60, 200), 0.55),
                            (820, 300, 380, (60, 140, 220), 0.45),
                            (540, 620, 300, (220, 90, 160), 0.35)])
    img = stars(img, 420, 11, 0, 0.75)
    # synth-wave sun low on horizon
    d = ImageDraw.Draw(img)
    d.ellipse([430, 1080, 650, 1300], fill=(255, 120, 90))
    for i, yy in enumerate(range(1120, 1300, 26)):
        d.rectangle([430, yy, 650, yy + 8], fill=(24, 8, 52))
    img = ring_glow(img, 540, 520, 330, 120, (200, 140, 255), width=12)
    img = runes_on_ring(img, 540, 520, 330, 120, 14, 11, (230, 200, 255))
    d = ImageDraw.Draw(img)
    chrome_ridge(d, 1500, [(0, 1560), (220, 1420), (430, 1500), (650, 1380),
                            (860, 1490), (1080, 1400)],
                 (220, 200, 255), (20, 14, 40))
    traveller(d, 540, 1470, 330)
    return img


def shot2():
    img = img_from(vgrad(W, H, (10, 6, 40), (90, 20, 120), (40, 10, 70)))
    img = nebula(img, 22, [(540, 700, 620, (210, 60, 170), 0.7),
                            (200, 400, 420, (40, 180, 200), 0.55),
                            (900, 1100, 460, (150, 60, 220), 0.6),
                            (540, 1500, 500, (60, 120, 200), 0.4)])
    img = stars(img, 520, 22, 0, 1.0)
    d = ImageDraw.Draw(img)
    # drifting chrome geometry
    for (cx, cy, s, rot) in [(300, 600, 130, 20), (780, 900, 170, -15),
                             (520, 1300, 110, 35), (880, 420, 90, 10)]:
        a = math.radians(rot)
        pts = []
        for k in range(4):
            ang = a + k * math.pi / 2
            pts.append((cx + s * math.cos(ang), cy + s * 0.6 * math.sin(ang)))
        d.polygon(pts, fill=(64, 62, 110))
        d.polygon(pts, outline=(200, 220, 255), width=4)
        d.line([pts[0], pts[2]], fill=(160, 140, 255), width=2)
    img = ring_glow(img, 540, 960, 260, 260, (255, 150, 220), width=8)
    return img


def shot3():
    img = img_from(vgrad(W, H, (30, 10, 60), (80, 30, 120), (16, 8, 30)))
    img = nebula(img, 33, [(540, 500, 500, (140, 70, 200), 0.5),
                            (150, 900, 380, (50, 160, 190), 0.35)])
    img = stars(img, 380, 33, 0, 0.6)
    d = ImageDraw.Draw(img)
    # glowing sigil path: perspective dashes converging to horizon
    for i in range(14):
        t = i / 13.0
        y = 1920 - (1920 - 900) * (1 - t) ** 2
        wdt = 26 + 190 * t
        x0 = 540 - wdt
        x1 = 540 + wdt
        col = (200, 160, 255) if i % 2 == 0 else (120, 220, 255)
        d.line([(x0, y), (x1, y)], fill=col, width=max(3, int(4 + 22 * t)))
    # floating chrome monoliths
    monolith(d, 180, 700, 1750, 90)
    monolith(d, 920, 620, 1780, 110)
    monolith(d, 330, 900, 1850, 60)
    monolith(d, 760, 860, 1860, 70)
    img = ring_glow(img, 540, 830, 200, 70, (180, 220, 255), width=8)
    d = ImageDraw.Draw(img)
    traveller(d, 540, 1560, 300)
    return img


def shot4():
    img = img_from(vgrad(W, H, (12, 6, 44), (70, 26, 110), (10, 6, 24)))
    img = nebula(img, 44, [(540, 600, 520, (170, 70, 210), 0.55),
                            (900, 1400, 420, (50, 150, 200), 0.4)])
    img = stars(img, 400, 44, 0, 0.8)
    d = ImageDraw.Draw(img)
    # light spilling out of the portal (drawn first, rings glow over it)
    d.polygon([(340, 820), (740, 820), (980, 1920), (100, 1920)],
              fill=(52, 44, 100))
    # chrome torus portal: concentric glowing ellipses
    img = ring_glow(img, 540, 820, 380, 380, (150, 220, 255), width=26, blur=22)
    img = ring_glow(img, 540, 820, 300, 300, (230, 170, 255), width=14, blur=16)
    img = ring_glow(img, 540, 820, 210, 210, (255, 240, 200), width=10, blur=12)
    d = ImageDraw.Draw(img)
    chrome_ridge(d, 1500, [(0, 1620), (300, 1500), (600, 1590), (900, 1480),
                            (1080, 1560)], (210, 200, 255), (18, 12, 36))
    traveller(d, 540, 1620, 240)
    return img


def shot5():
    img = img_from(vgrad(W, H, (40, 12, 70), (120, 40, 130), (20, 8, 34)))
    img = nebula(img, 55, [(540, 400, 480, (200, 80, 180), 0.5),
                            (200, 1200, 400, (60, 140, 200), 0.35)])
    img = stars(img, 360, 55, 0, 0.55)
    # synth-wave sun on the horizon
    d = ImageDraw.Draw(img)
    d.ellipse([390, 1420, 690, 1720], fill=(255, 110, 80))
    for yy in range(1460, 1720, 30):
        d.rectangle([390, yy, 690, yy + 9], fill=(40, 12, 70))
    # sigil mandala close-up
    cx, cy = 540, 880
    img = ring_glow(img, cx, cy, 420, 420, (220, 160, 255), width=14, blur=18)
    img = ring_glow(img, cx, cy, 300, 300, (140, 220, 255), width=10, blur=14)
    img = ring_glow(img, cx, cy, 170, 170, (255, 200, 150), width=8, blur=12)
    d = ImageDraw.Draw(img)
    for k in range(12):
        a = 2 * math.pi * k / 12
        x1, y1 = cx + 170 * math.cos(a), cy + 170 * math.sin(a)
        x2, y2 = cx + 420 * math.cos(a), cy + 420 * math.sin(a)
        d.line([(x1, y1), (x2, y2)], fill=(200, 180, 255), width=3)
    img = runes_on_ring(img, cx, cy, 360, 360, 16, 55, (240, 210, 255))
    d = ImageDraw.Draw(img)
    d.ellipse([cx - 60, cy - 60, cx + 60, cy + 60], fill=(255, 230, 190))
    return img


def shot6():
    img = img_from(vgrad(W, H, (8, 6, 36), (60, 24, 110), (14, 8, 30)))
    img = nebula(img, 66, [(300, 500, 440, (160, 70, 200), 0.5),
                            (850, 1000, 460, (50, 170, 210), 0.45)])
    img = stars(img, 500, 66, 0, 1.0)
    # floating chrome orb with reflections
    cx, cy, r = 700, 760, 210
    orb = Image.new("RGB", (W, H), (0, 0, 0))
    od = ImageDraw.Draw(orb)
    od.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(220, 230, 255))
    od.ellipse([cx - r * 0.55, cy - r * 0.6, cx + r * 0.1, cy - r * 0.1],
               fill=(255, 255, 255))
    od.ellipse([cx - r * 0.3, cy + r * 0.2, cx + r * 0.6, cy + r * 0.7],
               fill=(120, 90, 200))
    orb = orb.filter(ImageFilter.GaussianBlur(6))
    img = screen(img, orb)
    img = ring_glow(img, cx, cy, r + 26, r + 26, (170, 200, 255), width=8)
    d = ImageDraw.Draw(img)
    # traveller reaching toward the orb
    traveller(d, 330, 1560, 320)
    d.line([(330 + 60, 1560 - 320 * 0.62), (560, 900)], fill=(16, 10, 34),
           width=16)
    d.line([(330 + 60, 1560 - 320 * 0.62), (560, 900)], fill=(200, 170, 255),
           width=4)
    # sparkle trail from hand to orb
    for i in range(6):
        t = i / 5.0
        x = 390 + (560 - 390) * t
        y = 1360 - (1360 - 900) * t
        d.ellipse([x - 7, y - 7, x + 7, y + 7], fill=(255, 240, 200))
    return img


def shot7():
    img = img_from(vgrad(W, H, (18, 8, 50), (90, 30, 120), (12, 6, 26)))
    img = nebula(img, 77, [(540, 500, 560, (170, 70, 210), 0.6),
                            (200, 300, 400, (50, 150, 200), 0.45),
                            (900, 800, 420, (220, 90, 160), 0.4)])
    img = stars(img, 460, 77, 0, 0.7)
    d = ImageDraw.Draw(img)
    # ringed planet — deep violet with bright bands
    d.ellipse([700, 300, 1000, 600], fill=(168, 80, 200))
    d.ellipse([740, 330, 800, 390], fill=(220, 140, 235))
    d.ellipse([850, 430, 960, 540], fill=(120, 50, 165))
    d.ellipse([720, 470, 980, 520], fill=(200, 110, 220))
    img = ring_glow(img, 850, 450, 240, 60, (230, 200, 255), width=6, blur=10)
    # chrome spires
    for (x, wdt, top) in [(120, 70, 1100), (250, 50, 1250), (950, 80, 1050),
                          (1040, 45, 1300)]:
        d.polygon([(x - wdt, 1920), (x - wdt * 0.6, top), (x + wdt * 0.6, top),
                   (x + wdt, 1920)], fill=(34, 30, 60))
        d.line([(x - wdt * 0.6, top), (x + wdt * 0.6, top)],
               fill=(210, 210, 255), width=3)
    chrome_ridge(d, 1500, [(0, 1640), (280, 1540), (560, 1620), (820, 1520),
                            (1080, 1600)], (220, 200, 255), (18, 12, 36))
    # halo behind the traveller so the dark cloak reads against the dark sky
    halo = Image.new("RGB", (W, H), (0, 0, 0))
    hd = ImageDraw.Draw(halo)
    hd.ellipse([380, 1180, 700, 1620], fill=(150, 110, 220))
    halo = halo.filter(ImageFilter.GaussianBlur(70))
    img = screen(img, halo)
    d = ImageDraw.Draw(img)
    traveller(d, 540, 1600, 300, rim=(230, 200, 255))
    return img


def shot8():
    img = img_from(vgrad(W, H, (60, 20, 80), (150, 70, 140), (30, 12, 40)))
    img = nebula(img, 88, [(540, 420, 520, (230, 120, 180), 0.55),
                            (200, 900, 400, (120, 90, 220), 0.4)])
    img = stars(img, 380, 88, 0, 0.6)
    # dawn glow behind the traveller
    dawn = Image.new("RGB", (W, H), (0, 0, 0))
    dd = ImageDraw.Draw(dawn)
    dd.ellipse([240, 900, 840, 1500], fill=(255, 170, 120))
    dawn = dawn.filter(ImageFilter.GaussianBlur(120))
    img = screen(img, dawn)
    img = ring_glow(img, 540, 560, 330, 120, (255, 200, 150), width=12)
    img = runes_on_ring(img, 540, 560, 330, 120, 14, 88, (255, 230, 200))
    d = ImageDraw.Draw(img)
    chrome_ridge(d, 1500, [(0, 1560), (220, 1420), (430, 1500), (650, 1380),
                            (860, 1490), (1080, 1400)],
                 (255, 220, 200), (26, 16, 40))
    # traveller facing camera, hood lit by dawn
    traveller(d, 540, 1470, 340, cloak=(40, 22, 60), rim=(255, 210, 170))
    return img


SHOTS = [shot1, shot2, shot3, shot4, shot5, shot6, shot7, shot8]


# ---------------------------------------------------------------- audio
def synth_audio(path):
    sr = 44100
    n = int(DUR * sr)
    t = np.arange(n) / sr
    # chord roots (Hz): Am9 -> Fmaj7 -> Cmaj7 -> G6, each ~11.25s
    chords = [
        [110.00, 164.81, 196.00, 246.94, 329.63],
        [87.31, 130.81, 174.61, 220.00, 261.63],
        [130.81, 164.81, 196.00, 246.94, 329.63],
        [98.00, 146.83, 196.00, 246.94, 293.66],
    ]
    mix = np.zeros(n)
    seg = n // 4
    for ci, chord in enumerate(chords):
        s0, s1 = ci * seg, (ci + 1) * seg if ci < 3 else n
        tt = t[s0:s1]
        env = np.minimum(1.0, np.arange(s1 - s0) / (sr * 2.0))
        env *= np.minimum(1.0, np.arange(s1 - s0)[::-1] / (sr * 2.0)) * 0.5 + 0.5
        for f in chord:
            for det in (-0.4, 0.0, 0.4):
                ff = f * (1 + det / 1200.0)
                mix[s0:s1] += (np.sin(2 * np.pi * ff * tt)
                               + 0.4 * np.sin(2 * np.pi * 2 * ff * tt)
                               + 0.15 * np.sin(2 * np.pi * 3 * ff * tt)) * env
        # soft bass pulse on the root
        pulse = 0.5 + 0.5 * np.sin(2 * np.pi * tt / 2.8125)
        mix[s0:s1] += 0.9 * np.sin(2 * np.pi * (chord[0] / 2) * tt) * pulse * env
    # gentle arpeggio sparkle
    arp_notes = [440.0, 523.25, 659.25, 783.99, 880.0, 1046.5]
    for k in range(64):
        f = arp_notes[k % len(arp_notes)] * (2 if k % 8 >= 4 else 1)
        s0 = int(k * DUR / 64 * sr)
        ln = int(0.5 * sr)
        tt = np.arange(ln) / sr
        decay = np.exp(-tt * 6)
        mix[s0:s0 + ln] += 0.25 * np.sin(2 * np.pi * f * tt) * decay
    # slow overall swell
    swell = 0.55 + 0.45 * np.sin(np.pi * t / DUR)
    mix *= swell
    mix /= np.max(np.abs(mix)) + 1e-9
    mix *= 0.85
    stereo = np.stack([mix, mix * 0.96], axis=1)
    pcm = (stereo * 32767).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return path


# ---------------------------------------------------------------- build
def run(cmd):
    print("+", " ".join(cmd))
    subprocess.run(cmd, check=True)


def main():
    os.makedirs(WORK, exist_ok=True)
    heroes = []
    for i, fn in enumerate(SHOTS):
        p = os.path.join(WORK, f"hero-{i}.png")
        fn().save(p)
        heroes.append(p)
        print("hero", i, "saved")

    # Ken Burns clips: slow zoom + drift per shot
    clips = []
    for i, p in enumerate(heroes):
        c = os.path.join(WORK, f"clip-{i}.mp4")
        zoom = "zoompan=z='min(zoom+0.00045,1.12)':d=145:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps=24"
        run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", p,
             "-vf", f"scale=1296:2304,{zoom}", "-t", f"{CLIP:.3f}",
             "-c:v", "libx264", "-pix_fmt", "yuv420p", c])
        clips.append(c)

    # xfade chain
    inputs = []
    for c in clips:
        inputs += ["-i", c]
    filt = ""
    prev = "0:v"
    for i in range(1, len(clips)):
        off = (i * CLIP - i * FADE)
        out = f"xf{i}" if i < len(clips) - 1 else "vout"
        filt += f"[{prev}][{i}:v]xfade=transition=fade:duration={FADE}:offset={off:.3f}[{out}];"
        prev = out
    filt = filt.rstrip(";")
    audio = os.path.join(WORK, "audio.wav")
    synth_audio(audio)
    video = os.path.join(HERE, "video.mp4")
    run(["ffmpeg", "-v", "error", "-y"] + inputs +
        ["-i", audio, "-filter_complex", filt,
         "-map", "[vout]", "-map", f"{len(clips)}:a",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "24",
         "-c:a", "aac", "-b:a", "128k", "-shortest", video])
    print("video.mp4 written")

    # keyframes.jpg — EXACT commands from RULES.txt
    dur = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", video], capture_output=True, text=True,
        check=True).stdout.strip()
    d = float(dur)
    print("duration:", d)
    for i in range(8):
        tt = (i + 0.5) * d / 8
        run(["ffmpeg", "-v", "error", "-y", "-ss", f"{tt:.3f}", "-i", video,
             "-frames:v", "1", "-vf",
             "scale=248:441:force_original_aspect_ratio=decrease,"
             "pad=248:441:(ow-iw)/2:(oh-ih)/2:black",
             os.path.join(WORK, f"still-{i}.png")])
    run(["ffmpeg", "-v", "error", "-y", "-i",
         os.path.join(WORK, "still-%d.png"),
         "-vf", "tile=4x2:padding=4:color=black", "-frames:v", "1",
         "-q:v", "3", os.path.join(HERE, "keyframes.jpg")])
    print("keyframes.jpg written")


if __name__ == "__main__":
    main()

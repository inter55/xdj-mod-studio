"""promo2_video.py REC_DIR AUDIO OUT.mp4 -- the v2.0 clip (1080x1350, 30 fps).
REC_DIR/fr_BAR/NNNN.png = emulator recordings, one folder per scene, named by
the bar they start on. Contains firmware-drawn pixels: the user's own posts
only, never in the public repo."""
import os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
REC, AUD, OUT = sys.argv[1:4]
W, H, FPS, BAR, T0 = 1080, 1350, 30, 1.875, 116.25
BG, INK, DIM, BLUE = (10, 10, 12), (255, 255, 255), (150, 152, 165), (76, 139, 255)


def F(sz, w=700):
    f = ImageFont.truetype("site/fonts/Outfit-VF.ttf", sz); f.set_variation_by_axes([w]); return f


BIG, MID, SUB, FOOT = F(104), F(74), F(40, 450), F(25, 450)
S = [  # start bar, bars, clip, title, line under the screen, accent
    (0, 2, "0", "A normal XDJ-700", "Pioneer stopped updating it years ago.", DIM),
    (2, 2, "2", "Same deck. New screen.", "1500X look, 3-band waveform, live and by touch", BLUE),
    (4, 2, "4", "Tap PERFORM", "Hot cues, loops, beat jump, live key shift", BLUE),
    (6, 1, "6", "3000 look", "", (70, 120, 255)), (7, 1, "7", "Club", "", (190, 255, 40)),
    (8, 1, "8", "2000s Retro", "", (90, 220, 235)), (9, 1, "9", "Minimal", "", INK),
    (10, 1, "10", "Studio", "", (30, 210, 200)), (11, 1, "11", "Big Wave", "", (255, 170, 50)),
    (12, .5, "12", "PERFORM matches", "", (70, 120, 255)), (12.5, .5, "12.5", "PERFORM matches", "", (190, 255, 40)),
    (13, .5, "13", "PERFORM matches", "", (90, 220, 235)), (13.5, .5, "13.5", "PERFORM matches", "", INK),
    (14, .5, "14", "So does every menu", "", (190, 255, 40)), (14.5, .5, "14.5", "So does every menu", "", (90, 220, 235)),
    (15, .5, "15", "So does every menu", "", INK), (15.5, .5, "15.5", "So does every menu", "", (30, 210, 200)),
    (16, 2, "app", "Or design your own", "Move anything. Pick the colours and the font.", BLUE),
    (18, 2, "end", "", "", BLUE)]
S[0] = S[0][:4] + ("The screen it came with",) + S[0][5:]


def mid(d, y, t, f, c):
    d.text(((W - d.textlength(t, font=f)) / 2, y), t, font=f, fill=c)


def frame(s, k, n):
    b, _, clip, title, sub, acc = s
    im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
    if clip == "end":
        a = min(1, k / 8); c = lambda v: tuple(int(x * a + y * (1 - a)) for x, y in zip(v, BG))
        mid(d, 400, "XDJ Mod Studio", F(118), c(INK)); mid(d, 535, "2.0", F(150), c(BLUE))
        mid(d, 755, "Free. Mac and Windows.", F(54, 500), c(INK))
        mid(d, 835, "For the XDJ-700, firmware 1.15", SUB, c(DIM))
        mid(d, 1150, "Music: Don't Come Back, DEEJMD & interlectra", F(32, 450), c(DIM))
        mid(d, 1205, "Not affiliated with Pioneer DJ / AlphaTheta", F(28, 450), c(DIM))
        return im
    if clip == "app":
        a = Image.open("site/shots/app.png").convert("RGB"); w = 1040; h = a.height * w // a.width
    else:
        a = Image.open(f"{REC}/fr_{clip}/{k:04d}.png").convert("RGB").crop((0, 0, 800, 480)); w, h = 1040, 624
    z = 1 + .035 * max(0, 1 - k / 7) if b else 1           # small push on every cut
    w2, h2 = int(w * z), int(h * z); a = a.resize((w2, h2), Image.LANCZOS)
    y0 = (395 if clip != "app" else 350) - (h2 - h) // 2; x0 = (W - w2) // 2
    d.rounded_rectangle((x0 - 14, y0 - 14, x0 + w2 + 13, y0 + h2 + 13), 24, fill=(30, 30, 36))
    im.paste(a, (x0, y0))
    f = BIG if d.textlength(title, font=BIG) < 1000 else MID
    mid(d, 190 if f is BIG else 208, title, f, INK if clip in ("0", "2", "4", "app") else acc)
    if sub: mid(d, 1075 if clip != "app" else 1085, sub, SUB, DIM)
    mid(d, 1275, "Recorded in an emulator running the deck's own firmware", FOOT, (105, 107, 120))
    return im


def main():
    if os.environ.get("STILLS"):
        for i, s in enumerate(S): frame(s, 10, 0).save(f"{os.environ['STILLS']}/st_{i:02d}.png")
        return
    tot = 20 * BAR
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", "-ss", str(T0), "-t", str(tot), "-i", AUD, "-map", "0:v", "-map", "1:a",
                          "-af", f"afade=t=in:d=0.05,afade=t=out:st={tot - 2}:d=2", "-c:v", "libx264", "-preset", "slow",
                          "-crf", "17", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", OUT],
                         stdin=subprocess.PIPE)
    for i in range(int(tot * FPS)):
        t = i / FPS / BAR
        s = [x for x in S if x[0] <= t + 1e-6][-1]
        n = int(round(s[1] * BAR * FPS)); k = i - int(np.ceil(s[0] * BAR * FPS - 1e-6))
        if s[2] not in ("app", "end"): k = min(k, len(os.listdir(f"{REC}/fr_{s[2]}")) - 1)
        p.stdin.write(frame(s, k, n).tobytes())
    p.stdin.close(); sys.exit(p.wait())


main()

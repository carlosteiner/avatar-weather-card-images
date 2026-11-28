#!/usr/bin/env python3
"""Make the preview of a set from its zip: five of its pictures side by side on a soft sky. Needs Pillow.

  python3 tools/make_preview.py --zip amanda-1.0.0.zip --out previews/amanda.webp

The five are: a mild sunny day, rain, snow, a hot sunny day and a music picture. When a set does not have one of them, the
closest one it has is used; a kind it does not have at all is left out.
"""
import argparse, io, json, os, sys, zipfile

from PIL import Image, ImageDraw

W, H = 1200, 420
SEATED = 0.76                                    # a seated picture is at most this tall next to the standing ones
SIDE, GAP, TOP, FLOOR = 20, 12, 18, 22          # margins around the row and space between the pictures, in px
SKY_TOP, SKY_BOTTOM = (173, 205, 232), (236, 232, 224)

# one entry per picture in the preview: names to try first, then any picture matching all the words of the last item
WANTED = [
    (("mild_clear_afternoon", "mild_clear_morning"), ("mild_", "_clear_")),
    (("mild_rain_afternoon", "mild_rain_morning", "cold_rain_afternoon"), ("_rain_",)),
    (("cold_snow_morning", "cold_snow_afternoon"), ("_snow_",)),
    (("hot_clear_afternoon", "hot_clear_morning", "warm_clear_afternoon"), ("hot_", "_clear_")),
    (("music_mild_evening", "music_mild_afternoon"), ("music_",)),
]


def choose(names):
    picked = []
    for first, words in WANTED:
        hit = next((n for n in first if n in names), None)
        if hit is None:
            music = "music_" in words
            hit = next((n for n in sorted(names)
                        if all(w in n for w in words) and n.startswith("music_") == music and n not in picked), None)
        if hit and hit not in picked:
            picked.append(hit)
    return picked or sorted(names)[:5]


def sky():
    column = Image.new("RGB", (1, H))
    for y in range(H):
        t = y / (H - 1)
        column.putpixel((0, y), tuple(round(a + (b - a) * t) for a, b in zip(SKY_TOP, SKY_BOTTOM)))
    return column.resize((W, H)).convert("RGBA")


def make_preview(zip_path, out_path):
    with zipfile.ZipFile(zip_path) as z:
        slots = json.loads(z.read("series.json")).get("slots", {})
        names = {n[:-5] for n in z.namelist() if n.endswith(".webp")}
        if not names:
            raise ValueError("the zip has no pictures")
        pictures = []
        for name in choose(names):
            im = Image.open(io.BytesIO(z.read(name + ".webp")))
            if max(im.size) > 3000:
                raise ValueError(f"{name}.webp is larger than 3000 px")
            im = im.convert("RGBA")
            feet = (slots.get(name) or {}).get("feetY")
            if not isinstance(feet, (int, float)) or not 0 < feet <= im.height:
                feet = im.height          # no soles line: the bottom of the picture stands on the ground
            pictures.append((name, im, feet))

    # some sets draw the music pictures much larger than the standing ones: bring those down to a natural size
    standing = sorted(im.height for name, im, _ in pictures if not name.startswith("music_"))
    for i, (name, im, feet) in enumerate(pictures):
        if standing and name.startswith("music_"):
            k = SEATED * standing[len(standing) // 2] / im.height
            if k < 1:
                im, feet = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS), feet * k
        pictures[i] = (im, feet)

    # one scale for the whole row, so the proportions inside a set are kept: feet on a common line, nothing cut off
    above = max(feet for _, feet in pictures)
    below = max(im.height - feet for im, feet in pictures)
    scale = min((W - 2 * SIDE - GAP * (len(pictures) - 1)) / sum(im.width for im, _ in pictures),
                (H - TOP - FLOOR) / (above + below))
    sized = [(im.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale))), Image.LANCZOS), feet * scale)
             for im, feet in pictures]

    canvas = sky()
    ground = H - FLOOR - round(below * scale)
    spare = W - 2 * SIDE - sum(im.width for im, _ in sized)
    gap = spare / max(1, len(sized) - 1) if len(sized) > 1 else 0
    gap = min(gap, 60)
    x = (W - sum(im.width for im, _ in sized) - gap * (len(sized) - 1)) / 2
    shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(shadow)
    places = []
    for im, feet in sized:
        left, top = round(x), round(ground - feet)
        draw.ellipse((left + im.width * 0.2, ground - 6, left + im.width * 0.8, ground + 8), fill=(60, 50, 40, 38))
        places.append((im, (left, top)))
        x += im.width + gap
    canvas.alpha_composite(shadow)
    for im, at in places:
        canvas.alpha_composite(im, at)

    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    canvas.convert("RGB").save(out_path, "WEBP", quality=82, method=6)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--zip", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    try:
        make_preview(a.zip, a.out)
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as err:
        print(f"ERROR: {err}")
        return 1
    print(f"{a.out}: {os.path.getsize(a.out) / 1024:.0f} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())

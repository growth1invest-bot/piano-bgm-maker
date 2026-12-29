"""Original vector-style scenes drawn as raster art at production resolution."""

import hashlib
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080
PALETTES = (
    ((21, 26, 52), (205, 117, 100), (247, 185, 137)),
    ((19, 40, 60), (80, 142, 138), (230, 217, 170)),
    ((41, 28, 64), (119, 88, 139), (253, 195, 166)),
    ((22, 32, 47), (121, 127, 116), (248, 180, 105)),
    ((15, 32, 79), (98, 122, 177), (241, 199, 193)),
    ((34, 27, 32), (155, 91, 83), (244, 194, 142)),
)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def scene(seed, chapter, motif, palette):
    rng = random.Random(f"{seed}/art/{chapter}")
    sky, horizon, light = PALETTES[palette]
    image = Image.new("RGB", (W, H))
    draw = ImageDraw.Draw(image)
    for y in range(H):
        weight = (y / H) ** 0.85
        draw.line((0, y, W, y), fill=tuple(round(a * (1-weight) + b * weight)
                                         for a, b in zip(sky, horizon)))
    x, y, radius = rng.randrange(1020, 1600), rng.randrange(225, 440), rng.randrange(85, 155)
    draw.ellipse((x-radius, y-radius, x+radius, y+radius), fill=light)
    for _ in range(90):
        px, py = rng.randrange(W), rng.randrange(40, 590)
        if (px-x)**2 + (py-y)**2 > (radius+12)**2:
            draw.point((px, py), fill=tuple((a+b)//2 for a, b in zip(sky, light)))
    if motif == "ridge":
        ridge(draw, rng, sky, horizon)
    elif motif == "water":
        water(draw, rng, sky, horizon, light, x)
    else:
        buildings(draw, rng, sky, horizon, light)
    return image


def ridge(draw, rng, sky, horizon):
    for row in range(5):
        color = tuple((a*(row+2) + b*(5-row))//7 for a, b in zip(sky, horizon))
        points = [(x, 580+row*108+rng.randrange(-110, 100)) for x in range(-100, W+201, 130)]
        draw.polygon([*points, (W, H), (0, H)], fill=color)
    for x in range(70, W, 27):
        y = rng.randrange(960, 1100)
        h = rng.randrange(15, 100)
        draw.polygon([(x-9, y), (x, y-h), (x+12, y)], fill=tuple(a//2 for a in sky))


def water(draw, rng, sky, horizon, light, x):
    draw.rectangle((0, 646, W, H), fill=sky)
    draw.polygon([(0, 500), (500, 612), (920, 646), (0, 646)], fill=tuple(a//2 for a in sky))
    for _ in range(550):
        y = rng.randrange(651, H)
        center = rng.randrange(W)
        width = rng.randrange(5, 100)
        reflection = max(0, 1 - abs(center-x)/(110+(y-651)*0.8))
        color = tuple(round(a + (b-a)*reflection*rng.uniform(0.12, 0.45))
                      for a, b in zip(sky, light if reflection > 0.3 else horizon))
        draw.line((center, y, center+width, y), fill=color, width=rng.randrange(1, 4))


def buildings(draw, rng, sky, horizon, light):
    for level in range(2):
        x = 0
        while x < W:
            width = rng.randrange(60, 225)
            top = rng.randrange(520, 790) + level*130
            color = tuple(round(a*(0.7-level*0.24)+b*0.16) for a, b in zip(sky, horizon))
            draw.rectangle((x, top, x+width-10, H), fill=color)
            for gx in range(x+15, x+width-17, 26):
                for gy in range(top+35, H, 35):
                    if rng.random() < 0.22:
                        draw.rectangle((gx, gy, gx+7, gy+10), fill=light)
            x += width


def thumbnail(image, label, minutes, path):
    cover = image.resize((1280, 720), Image.Resampling.LANCZOS).convert("RGBA")
    overlay = Image.new("RGBA", cover.size)
    fade = ImageDraw.Draw(overlay)
    for x in range(830):
        fade.line((x, 0, x, 720), fill=(8, 11, 21, int(166*(1-x/830)**0.7)))
    cover = Image.alpha_composite(cover, overlay).convert("RGB")
    draw = ImageDraw.Draw(cover)
    for size in range(98, 39, -2):
        font = ImageFont.truetype(FONT, size)
        if draw.textlength(label, font=font) < 960:
            break
    draw.text((77, 280), label, font=font, fill="#fff7e8", stroke_width=2, stroke_fill="#141827")
    draw.text((81, 400), f"{minutes} MIN  /  5AM STUDIO", font=ImageFont.truetype(FONT, 33),
              fill="#ffddbd")
    cover.save(path, "JPEG", quality=90, optimize=True)


def fingerprint(image):
    grid = np.asarray(image.convert("L").resize((17, 16), Image.Resampling.LANCZOS))
    return np.packbits(grid[:, 1:] > grid[:, :-1]).tobytes().hex(), hashlib.sha256(image.tobytes()).hexdigest()

def intent_thumbnail(image, theme, minutes, path):
    """High-contrast use-case cover; keep the source scene and duration unchanged."""
    from .packaging_trial import INTENT_LABELS
    accents = {"reading":"#F4C994", "morning":"#F8DF91", "focus":"#B8D6F9", "lofi":"#E5B7A1"}
    cover = image.resize((1280, 720), Image.Resampling.LANCZOS).convert("RGBA")
    overlay = Image.new("RGBA", cover.size)
    fade = ImageDraw.Draw(overlay)
    for x in range(1100):
        fade.line((x, 0, x, 720), fill=(9, 14, 25, int(235*(1-x/1100)**0.45)))
    cover = Image.alpha_composite(cover, overlay).convert("RGB")
    draw = ImageDraw.Draw(cover)
    accent = accents[theme]
    label = INTENT_LABELS[theme]
    font = ImageFont.truetype(FONT, 100)
    for size in range(100, 45, -2):
        font = ImageFont.truetype(FONT, size)
        if draw.textlength(label, font=font) <= 940:
            break
    draw.rounded_rectangle((72, 166, 170, 176), radius=5, fill=accent)
    draw.text((72, 212), label, font=font, fill="#FFFFFF", stroke_width=2, stroke_fill="#141827")
    draw.text((78, 367), f"{minutes} MIN", font=ImageFont.truetype(FONT, 45), fill=accent)
    draw.text((78, 598), "5AM STUDIO", font=ImageFont.truetype(FONT, 28), fill="#FFFFFF")
    cover.save(path, "JPEG", quality=90, optimize=True)


def planned_thumbnail(image, plan, path):
    if plan.get("intent_thumbnail_arm") == "intent-treatment":
        intent_thumbnail(image, plan["theme"], plan["minutes"], path)
    else:
        thumbnail(image, plan["thumbnail_label"], plan["minutes"], path)

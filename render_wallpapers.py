import json
import re
import os
from datetime import date
from io import BytesIO
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps

FEED_PATH = Path("wallpapers.json")
OUTPUT_DIR = Path("generated")
WIDTH, HEIGHT = 1920, 1080
CINEMETA = "https://v3-cinemeta.strem.io"
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "Monet-Poster-Feed/1.0"})
REPOSITORY = os.environ.get("GITHUB_REPOSITORY", "deam4r/teste")
RAW_BASE = f"https://raw.githubusercontent.com/{REPOSITORY}/master/generated"

def get_json(url):
    response = SESSION.get(url, timeout=(5, 25))
    response.raise_for_status()
    return response.json()

def get_image(url):
    if not url:
        return None
    try:
        response = SESSION.get(url, timeout=(8, 35))
        response.raise_for_status()
        return Image.open(BytesIO(response.content)).convert("RGB")
    except Exception as exc:
        print(f"Image unavailable ({url}): {exc}")
        return None

def date_key(value):
    match = re.search(r"(20\d{2})(?:[-/](\d{1,2}))?(?:[-/](\d{1,2}))?", str(value or ""))
    if not match:
        return (0, 0, 0)
    return tuple(int(x or 0) for x in match.groups())

def poster_id(url, fallback):
    match = re.search(r"(tt\d+)", url or "")
    return match.group(1) if match else re.sub(r"[^a-zA-Z0-9]+", "-", fallback).strip("-").lower()

def load_font(size, bold=False):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()

def wrap_text(draw, text, font, max_width):
    words = str(text or "").split()
    lines, line = [], ""
    for word in words:
        candidate = f"{line} {word}".strip()
        if draw.textbbox((0, 0), candidate, font=font)[2] <= max_width:
            line = candidate
        else:
            if line:
                lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines

def make_wallpaper(item, destination):
    poster = get_image(item.get("poster"))
    if poster is None:
        raise RuntimeError("Poster image could not be downloaded.")

    backdrop = get_image(item.get("background"))
    if backdrop is not None:
        # Use only a real cinematic backdrop as background, never enlarge the poster.
        background = ImageOps.fit(backdrop, (WIDTH, HEIGHT), method=Image.Resampling.LANCZOS)
        background = background.filter(ImageFilter.GaussianBlur(10))
        background = Image.blend(background, Image.new("RGB", (WIDTH, HEIGHT), (5, 8, 14)), 0.48)
    else:
        # No backdrop available: use a clean dark gradient rather than a blurred full-screen poster.
        background = Image.new("RGB", (WIDTH, HEIGHT), (12, 17, 27))
        grad = Image.new("L", (1, HEIGHT))
        grad.putdata([int(20 + 26 * y / HEIGHT) for y in range(HEIGHT)])
        background = Image.composite(Image.new("RGB", (WIDTH, HEIGHT), (34, 40, 54)), background,
                                     grad.resize((WIDTH, HEIGHT)))

    canvas = background.convert("RGBA")

    # Subtle dark fade behind the text, without a solid panel.
    shade = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    shade_draw = ImageDraw.Draw(shade)
    for x in range(0, 1350):
        alpha = int(125 * (1 - x / 1350))
        shade_draw.line((x, 0, x, HEIGHT), fill=(0, 0, 0, alpha))
    canvas = Image.alpha_composite(canvas, shade)

    # Place the original poster as a separate, sharp layer on the right.
    poster_box = (1370, 75, 1840, 1005)
    poster_copy = poster.copy()
    poster_copy.thumbnail((poster_box[2] - poster_box[0], poster_box[3] - poster_box[1]),
                          Image.Resampling.LANCZOS)
    px = poster_box[0] + (poster_box[2] - poster_copy.width) // 2
    py = poster_box[1] + (poster_box[3] - poster_copy.height) // 2
    poster_layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    shadow = Image.new("RGBA", (poster_copy.width + 40, poster_copy.height + 40), (0, 0, 0, 0))
    shadow_draw = ImageDraw.Draw(shadow)
    shadow_draw.rounded_rectangle((12, 12, poster_copy.width + 28, poster_copy.height + 28),
                                  radius=10, fill=(0, 0, 0, 190))
    shadow = shadow.filter(ImageFilter.GaussianBlur(14))
    poster_layer.alpha_composite(shadow, (px - 20, py - 20))
    poster_layer.paste(poster_copy.convert("RGBA"), (px, py))
    canvas = Image.alpha_composite(canvas, poster_layer)

    draw = ImageDraw.Draw(canvas)
    title_font = load_font(64, True)
    body_font = load_font(29)
    rating_font = load_font(30, True)
    left_x, text_width = 105, 1120
    title = item.get("name") or item.get("title") or "Untitled"
    y = 165
    for line in wrap_text(draw, title, title_font, text_width)[:2]:
        draw.text((left_x, y), line, font=title_font, fill=(255, 255, 255, 255),
                  stroke_width=1, stroke_fill=(0, 0, 0, 110))
        y += 78
    y += 24

    rating = item.get("imdbRating")
    if rating and str(rating).lower() not in ("0", "0.0", "n/a", "none"):
        draw.text((left_x, y), f"★  IMDb  {rating}/10", font=rating_font,
                  fill=(255, 205, 75, 255))
        y += 68

    synopsis = item.get("description") or item.get("overview") or "Synopsis not available."
    synopsis = re.sub(r"\\s+", " ", str(synopsis)).strip()
    lines = wrap_text(draw, synopsis, body_font, text_width)
    line_height = 43
    max_lines = max(5, min(14, (HEIGHT - y - 100) // line_height))
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        if lines:
            lines[-1] = lines[-1].rstrip(" .") + "…"
    for line in lines:
        draw.text((left_x, y), line, font=body_font, fill=(245, 246, 249, 255),
                  stroke_width=1, stroke_fill=(0, 0, 0, 100))
        y += line_height

    destination.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(destination, "JPEG", quality=94, optimize=True)

def discover(kind, label):
    output = []
    seen = set()
    for year in range(date.today().year, date.today().year - 5, -1):
        payload = get_json(f"{CINEMETA}/catalog/{kind}/year/genre={year}.json")
        metas = payload.get("metas", []) if isinstance(payload, dict) else []
        ranked = sorted(metas, key=lambda x: date_key(x.get("released") or x.get("releaseInfo") or x.get("year")), reverse=True)
        for item in ranked:
            title = item.get("name") or item.get("title")
            poster_url = item.get("poster")
            item_id = item.get("id")
            if not title or not poster_url or item_id in seen:
                continue
            seen.add(item_id)
            # Catalog entries are summaries; fetch full metadata for synopsis,
            # IMDb rating, and cinematic backdrop before rendering.
            full_item = dict(item)
            try:
                detail_payload = get_json(f"{CINEMETA}/meta/{kind}/{item_id}.json")
                detail = detail_payload.get("meta", {}) if isinstance(detail_payload, dict) else {}
                if detail:
                    full_item.update(detail)
            except Exception as exc:
                print(f"Full metadata unavailable for {title}: {exc}")

            filename = f"{kind}-{poster_id(poster_url, title)}.jpg"
            destination = OUTPUT_DIR / filename
            try:
                make_wallpaper(full_item, destination)
            except Exception as exc:
                print(f"Skipping {title}: {exc}")
                continue
            image_url = f"{RAW_BASE}/{filename}"
            output.append({
                "location": label,
                "title": title,
                "author": "",
                "source_img": image_url,
                "url_img": image_url
            })
            if len(output) == 10:
                return output
    raise RuntimeError(f"Cinemeta did not return 10 renderable {label} posters.")

try:
    items = discover("movie", "Novos filmes") + discover("series", "Novas séries")
except Exception as exc:
    print(f"Poster catalogue refresh failed: {exc}")
    try:
        with FEED_PATH.open(encoding="utf-8") as f:
            items = json.load(f)
    except Exception:
        raise

with FEED_PATH.open("w", encoding="utf-8") as f:
    json.dump(items, f, ensure_ascii=False, indent=2)

print(f"Updated feed with {len(items)} cinematic 16:9 poster-and-synopsis wallpapers.")

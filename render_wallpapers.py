import json
import re
import os
from datetime import date
from io import BytesIO
from pathlib import Path

import requests
from PIL import Image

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

def date_key(value):
    match = re.search(r"(20\d{2})(?:[-/](\d{1,2}))?(?:[-/](\d{1,2}))?", str(value or ""))
    if not match:
        return (0, 0, 0)
    return tuple(int(x or 0) for x in match.groups())

def poster_id(url, fallback):
    match = re.search(r"(tt\d+)", url or "")
    return match.group(1) if match else re.sub(r"[^a-zA-Z0-9]+", "-", fallback).strip("-").lower()

def make_fullscreen_poster(url, destination):
    response = SESSION.get(url, timeout=(8, 35))
    response.raise_for_status()
    poster = Image.open(BytesIO(response.content)).convert("RGB")
    # Stretch the poster directly to 16:9, filling the entire screen.
    # This intentionally changes the original poster proportions.
    full = poster.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    destination.parent.mkdir(parents=True, exist_ok=True)
    full.save(destination, "JPEG", quality=91, optimize=True)

def discover(kind, label):
    output = []
    seen = set()
    for year in range(date.today().year, date.today().year - 5, -1):
        payload = get_json(f"{CINEMETA}/catalog/{kind}/year/genre={year}.json")
        metas = payload.get("metas", []) if isinstance(payload, dict) else []
        ranked = sorted(metas, key=lambda x: date_key(x.get("released") or x.get("releaseInfo") or x.get("year")), reverse=True)
        for item in ranked:
            title = item.get("name") or item.get("title")
            poster = item.get("poster")
            item_id = item.get("id")
            if not title or not poster or item_id in seen:
                continue
            seen.add(item_id)
            filename = f"{kind}-{poster_id(poster, title)}.jpg"
            destination = OUTPUT_DIR / filename
            try:
                make_fullscreen_poster(poster, destination)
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

print(f"Updated feed with {len(items)} stretched full-screen poster images.")

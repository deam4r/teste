import json
import re
import requests
from datetime import date

FEED_PATH = "wallpapers.json"
CINEMETA = "https://v3-cinemeta.strem.io"
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "Monet-Poster-Feed/1.0"})

def get_json(url):
    response = SESSION.get(url, timeout=(5, 20))
    response.raise_for_status()
    return response.json()

def date_key(value):
    match = re.search(r"(20\\d{2})(?:[-/](\\d{1,2}))?(?:[-/](\\d{1,2}))?", str(value or ""))
    if not match:
        return (0, 0, 0)
    return tuple(int(x or 0) for x in match.groups())

def discover(kind, label):
    output = []
    seen = set()
    for year in range(date.today().year, date.today().year - 5, -1):
        payload = get_json(f"{CINEMETA}/catalog/{kind}/year/genre={year}.json")
        metas = payload.get("metas", []) if isinstance(payload, dict) else []
        ranked = sorted(
            metas,
            key=lambda x: date_key(x.get("released") or x.get("releaseInfo") or x.get("year")),
            reverse=True
        )
        for item in ranked:
            title = item.get("name") or item.get("title")
            poster = item.get("poster")
            item_id = item.get("id")
            if not title or not poster or item_id in seen:
                continue
            seen.add(item_id)
            # Use the original vertical poster URL. Do not resize, crop, stretch,
            # add text, or convert it: the title is already part of the poster art.
            output.append({
                "location": label,
                "title": title,
                "author": " ".join(str(item.get("description") or "").split()),
                "source_img": poster,
                "url_img": poster
            })
            if len(output) == 10:
                return output
    raise RuntimeError(f"Cinemeta did not return 10 {label} titles with posters.")

try:
    items = discover("movie", "Novos filmes") + discover("series", "Novas séries")
except Exception as exc:
    print(f"Poster catalogue refresh failed: {exc}")
    try:
        with open(FEED_PATH, encoding="utf-8") as f:
            items = json.load(f)
    except Exception:
        raise

with open(FEED_PATH, "w", encoding="utf-8") as f:
    json.dump(items, f, ensure_ascii=False, indent=2)

print(f"Updated feed with {len(items)} original vertical posters.")

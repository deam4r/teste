import json, os, re, requests
from datetime import date
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont

FEED_PATH = "wallpapers.json"
CINEMETA = "https://v3-cinemeta.strem.io"
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "Monet-Wallpaper-Feed/1.0"})

with open(FEED_PATH, encoding="utf-8") as f:
    old_items = json.load(f)

def get_json(url):
    response = SESSION.get(url, timeout=(5, 15))
    response.raise_for_status()
    return response.json()

def date_key(value):
    match = re.search(r"(20\d{2})(?:[-/](\d{1,2}))?(?:[-/](\d{1,2}))?", str(value or ""))
    if not match:
        return (0, 0, 0)
    return tuple(int(x or 0) for x in match.groups())

def discover(kind, label):
    # Cinemeta's "New" catalog is the year catalog. The year is passed
    # through the required genre extra property (Stremio catalog URL format).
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
            synopsis = item.get("description") or ""
            backdrop = item.get("background")
            item_id = item.get("id")
            if not title or not synopsis or not backdrop or item_id in seen:
                continue
            seen.add(item_id)
            output.append({
                "location": label,
                "title": title,
                "author": " ".join(str(synopsis).split()),
                "source_img": backdrop
            })
            if len(output) == 10:
                return output
    raise RuntimeError(f"Cinemeta New catalog did not return 10 {label} titles with a backdrop and synopsis.")

# Cinemeta is a public Stremio metadata catalogue and does not require an API key.
# If the public catalogue is unavailable/incomplete, preserve the previous feed.
try:
    items = discover("movie", "Novos filmes") + discover("series", "Novas séries")
    print(f"Discovered {len(items)} recent titles from Cinemeta without an API key.")
except Exception as exc:
    print(f"Catalogue refresh failed; retaining previous feed: {exc}")
    items = old_items

os.makedirs("generated", exist_ok=True)
font_regular_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
font_bold_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
display_font_path = "/tmp/Michroma-Regular.ttf"
try:
    font_data = requests.get("https://raw.githubusercontent.com/google/fonts/main/ofl/michroma/Michroma-Regular.ttf", timeout=20)
    font_data.raise_for_status()
    with open(display_font_path, "wb") as font_file:
        font_file.write(font_data.content)
except Exception:
    display_font_path = font_bold_path

body_font = ImageFont.truetype(font_regular_path, 19)

for i, item in enumerate(items, 1):
    source = item.get("source_img") or item.get("url_img")
    response = requests.get(source, timeout=30)
    response.raise_for_status()
    im = Image.open(BytesIO(response.content)).convert("RGB")
    im = im.resize((1280, 720), Image.Resampling.LANCZOS)

    overlay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    pix = overlay.load()
    for y in range(430):
        alpha = int(205 * (1 - y / 430))
        for x in range(1280):
            pix[x, y] = (0, 0, 0, alpha)
    im = Image.alpha_composite(im.convert("RGBA"), overlay)
    draw = ImageDraw.Draw(im)

    title = item.get("title", "").upper()
    title_color = (225, 210, 230)
    title_font = ImageFont.truetype(display_font_path, 23)
    title_width = draw.textlength(title, font=title_font) + max(0, len(title)-1) * 3.0
    if title_width > 1120:
        title_font = ImageFont.truetype(display_font_path, max(15, int(23 * 1120 / title_width)))
    x, y = 58, 40
    for char in title:
        draw.text((x, y), char, font=title_font, fill=title_color, stroke_width=1, stroke_fill=(0, 0, 0, 160))
        x += draw.textlength(char, font=title_font) + 3.0

    words = item.get("author", "").split()
    lines, line = [], ""
    for word in words:
        test = (line + " " + word).strip()
        if draw.textbbox((0, 0), test, font=body_font)[2] <= 590:
            line = test
        else:
            if line:
                lines.append(line)
            line = word
    if line:
        lines.append(line)
    lines = lines[:4]

    if lines:
        text_width = max(draw.textbbox((0, 0), row, font=body_font)[2] for row in lines)
        panel = (48, 100, min(660, 48 + text_width + 24), 100 + len(lines)*29 + 20)
        # No synopsis panel: keep the wallpaper fully visible.
        for n, row in enumerate(lines):
            draw.text((60, 112 + n*29), row, font=body_font, fill=(245, 245, 248),
                      stroke_width=1, stroke_fill=(0, 0, 0, 150))

    out = f"generated/wallpaper-v6-{i}.jpg"
    im.convert("RGB").save(out, "JPEG", quality=90, optimize=True)
    item["url_img"] = f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/master/{out}"

with open(FEED_PATH, "w", encoding="utf-8") as f:
    json.dump(items, f, ensure_ascii=False, indent=2)

print(f"Rendered {len(items)} wallpapers.")

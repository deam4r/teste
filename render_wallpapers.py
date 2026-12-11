import json, os, re, textwrap, requests
from datetime import date
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont

FEED_PATH = "wallpapers.json"
API = "https://api.streamx.qzz.io"
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "Monet-Wallpaper-Feed/1.0"})

with open(FEED_PATH, encoding="utf-8") as f:
    old_items = json.load(f)

def get_json(url):
    response = SESSION.get(url, timeout=35)
    response.raise_for_status()
    return response.json()

def date_key(value):
    match = re.search(r"(20\\d{2})(?:[-/](\\d{1,2}))?(?:[-/](\\d{1,2}))?", str(value or ""))
    if not match:
        return (0, 0, 0)
    return tuple(int(x or 0) for x in match.groups())

def image_url(value):
    if isinstance(value, dict):
        return value.get("large") or value.get("original") or value.get("medium") or value.get("url")
    return value if isinstance(value, str) and value.startswith("http") else None

def discover(kind, label, minimum_year):
    candidates = {}
    # StreamX exposes keyless Cinemeta catalogues; gather several popularity pages,
    # then sort by release date so recent titles rise to the top.
    for skip in (0, 20, 40, 60, 80, 100):
        payload = get_json(f"{API}/catalog/{kind}/top?skip={skip}")
        metas = payload.get("metas", []) if isinstance(payload, dict) else []
        if not metas:
            break
        for item in metas:
            item_id = item.get("id")
            title = item.get("name") or item.get("title")
            released = item.get("releaseInfo") or item.get("year") or ""
            if item_id and title and date_key(released)[0] >= minimum_year:
                candidates[item_id] = item
    ranked = sorted(candidates.values(), key=lambda x: date_key(x.get("releaseInfo") or x.get("year")), reverse=True)
    output = []
    for item in ranked[:35]:
        try:
            detail_payload = get_json(f"{API}/meta/{kind}/{item['id']}")
            detail = detail_payload.get("meta", detail_payload) if isinstance(detail_payload, dict) else {}
            images = detail.get("images") or {}
            backdrop = image_url(images.get("backdrop")) or image_url(detail.get("background")) or image_url(item.get("background"))
            synopsis = detail.get("description") or detail.get("overview") or item.get("description") or ""
            title = detail.get("name") or item.get("name") or item.get("title")
            if not backdrop or not synopsis or not title:
                continue
            output.append({
                "location": label,
                "title": title,
                "author": " ".join(str(synopsis).split()),
                "source_img": backdrop
            })
            if len(output) == 10:
                break
        except Exception as exc:
            print(f"Skipping {item.get('name')}: {exc}")
    if len(output) < 10:
        raise RuntimeError(f"Only found {len(output)} usable {label} titles; keeping the previous feed unchanged.")
    return output

# Refresh from a public, keyless metadata source. If either catalogue is unavailable
# or incomplete, preserve the last working feed instead of publishing a broken one.
try:
    year_floor = date.today().year - 2
    fresh_items = discover("movie", "Cinema", year_floor)
    fresh_items += discover("series", "Séries", year_floor)
    items = fresh_items
    print(f"Discovered {len(items)} recent titles without an API key.")
except Exception as exc:
    print(f"Catalog refresh failed; retaining previous feed: {exc}")
    items = old_items

os.makedirs("generated", exist_ok=True)
font_regular_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
font_bold_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
display_font_path = "/tmp/Michroma-Regular.ttf"
try:
    font_data = requests.get("https://raw.githubusercontent.com/google/fonts/main/ofl/michroma/Michroma-Regular.ttf", timeout=30)
    font_data.raise_for_status()
    with open(display_font_path, "wb") as font_file:
        font_file.write(font_data.content)
except Exception:
    display_font_path = font_bold_path

body_font = ImageFont.truetype(font_regular_path, 19)

for i, item in enumerate(items, 1):
    # Always render from the original backdrop, never from the previously rendered JPG.
    source = item.get("source_img") or item.get("url_img")
    response = requests.get(source, timeout=45)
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

    synopsis = item.get("author", "")
    words = synopsis.split()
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
        # Softer, more transparent grey panel than v6 (previous alpha 205).
        draw.rounded_rectangle(panel, radius=9, fill=(62, 64, 70, 112))
        for n, row in enumerate(lines):
            draw.text((60, 112 + n*29), row, font=body_font, fill=(235, 235, 238))

    out = f"generated/wallpaper-v6-{i}.jpg"
    im.convert("RGB").save(out, "JPEG", quality=90, optimize=True)
    item["url_img"] = f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/master/{out}"

with open(FEED_PATH, "w", encoding="utf-8") as f:
    json.dump(items, f, ensure_ascii=False, indent=2)

print(f"Rendered {len(items)} wallpapers.")

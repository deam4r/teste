import json, os, textwrap, requests
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont

with open("wallpapers.json", encoding="utf-8") as f:
    items = json.load(f)

os.makedirs("generated", exist_ok=True)
font_regular_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
font_bold_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
# Use a futuristic display font; fall back safely if the font host is unavailable.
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
    response = requests.get(item.get("source_img", item["url_img"]), timeout=45)
    if response.status_code == 404 and item.get("title") == "Dune: Part Two":
        item["url_img"] = "https://image.tmdb.org/t/p/w1280/o869RihWTdTyBcEZBjz0izvEsVf.jpg"
        response = requests.get(item["url_img"], timeout=45)
    response.raise_for_status()
    im = Image.open(BytesIO(response.content)).convert("RGB")
    im = im.resize((1280, 720), Image.Resampling.LANCZOS)
    # Dark translucent gradient at the top for legibility.
    overlay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    pix = overlay.load()
    for y in range(0, 430):
        alpha = int(205 * (1 - y / 430))
        for x in range(1280):
            pix[x, y] = (0, 0, 0, alpha)
    im = Image.alpha_composite(im.convert("RGBA"), overlay)
    draw = ImageDraw.Draw(im)
    title = item.get("title", "").upper()
    title_color = (225, 210, 230)
    # Title reduced by 50% compared with the previous version.
    title_font = ImageFont.truetype(display_font_path, 23)
    title_width = draw.textlength(title, font=title_font) + max(0, len(title)-1) * 3.0
    if title_width > 1120:
        title_font = ImageFont.truetype(display_font_path, max(15, int(23 * 1120 / title_width)))
    x, y = 58, 40
    for char in title:
        draw.text((x, y), char, font=title_font, fill=title_color, stroke_width=1, stroke_fill=(0,0,0,160))
        x += draw.textlength(char, font=title_font) + 3.0

    # Wrap synopsis to the same maximum width as before (590 px).
    synopsis = item.get("author", "")
    words = synopsis.split()
    lines, line = [], ""
    for word in words:
        test = (line + " " + word).strip()
        if draw.textbbox((0,0), test, font=body_font)[2] <= 590:
            line = test
        else:
            if line:
                lines.append(line)
            line = word
    if line:
        lines.append(line)
    lines = lines[:4]

    # Add a subtle translucent grey panel behind the synopsis.
    if lines:
        text_width = max(draw.textbbox((0,0), row, font=body_font)[2] for row in lines)
        panel = (48, 100, min(660, 48 + text_width + 24), 100 + len(lines)*29 + 20)
        draw.rounded_rectangle(panel, radius=9, fill=(62, 64, 70, 205))
        for n, row in enumerate(lines):
            draw.text((60, 112 + n*29), row, font=body_font, fill=(225, 225, 230))

    out = f"generated/wallpaper-v6-{i}.jpg"
    im.convert("RGB").save(out, "JPEG", quality=90, optimize=True)
    item["url_img"] = f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/master/{out}"

with open("wallpapers.json", "w", encoding="utf-8") as f:
    json.dump(items, f, ensure_ascii=False, indent=2)

# Version 6: title at half size and a translucent grey synopsis panel.

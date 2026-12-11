import json, os, textwrap, requests
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont

with open("wallpapers.json", encoding="utf-8") as f:
    items = json.load(f)

os.makedirs("generated", exist_ok=True)
font_regular_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
font_bold_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
title_font = ImageFont.truetype(font_bold_path, 36)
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
    for y in range(0, 360):
        alpha = int(195 * (1 - y / 360))
        for x in range(1280):
            pix[x, y] = (0, 0, 0, alpha)
    im = Image.alpha_composite(im.convert("RGBA"), overlay)
    draw = ImageDraw.Draw(im)
    title = item.get("title", "")
    synopsis = item.get("author", "")
    draw.text((58, 42), title, font=title_font, fill="white", stroke_width=1, stroke_fill=(0,0,0,150))
    # Wrap synopsis to a maximum of four lines.
    words = synopsis.split()
    lines, line = [], ""
    for word in words:
        test = (line + " " + word).strip()
        if draw.textbbox((0,0), test, font=body_font)[2] <= 1050:
            line = test
        else:
            if line: lines.append(line)
            line = word
    if line: lines.append(line)
    for n, line in enumerate(lines[:4]):
        draw.text((60, 94 + n*29), line, font=body_font, fill="white", stroke_width=1, stroke_fill=(0,0,0,160))
    out = f"generated/wallpaper-{i}.jpg"
    im.convert("RGB").save(out, "JPEG", quality=90, optimize=True)
    item["url_img"] = f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/master/{out}"

with open("wallpapers.json", "w", encoding="utf-8") as f:
    json.dump(items, f, ensure_ascii=False, indent=2)

# Updated layout: compact title and longer, smaller synopsis.

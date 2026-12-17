"""The social preview image (docs/og.png)."""
from .data import ACCENT, INK, LINE, MUTED, PAPER, REPO
from .gallery import pick

OG_PICKS = [
    "out/Archy-X/Krypton/map",
    "out/haq/mapcha/map",
    "out/LagBug/XProtect/code",
    "out_ru/LimboFilter/symbols",
    "out_ru/GalleryCaptcha/ru-web",
    "out_ru/CaptchaVerifyZ/map",
    "out/JSH32/Minecaptcha/map",
    "out_ru/GalleryCaptcha/ru-symbols",
]


def build_og(cards, facts, out_path):
    from PIL import Image, ImageDraw, ImageFont

    rows = facts["dataset"]["published"]["rows"]
    types = facts["dataset"]["published"]["types"]
    links = facts["links"]
    width, height = 1200, 630
    img = Image.new("RGB", (width, height), PAPER)
    draw = ImageDraw.Draw(img)
    try:
        title_font = ImageFont.truetype("C:/Windows/Fonts/georgia.ttf", 68)
        sub_font = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 26)
        small_font = ImageFont.truetype("C:/Windows/Fonts/consola.ttf", 20)
    except OSError:
        title_font = ImageFont.truetype("DejaVuSerif.ttf", 68)
        sub_font = ImageFont.truetype("DejaVuSans.ttf", 26)
        small_font = ImageFont.truetype("DejaVuSansMono.ttf", 20)
    draw.rectangle([0, 0, width - 1, height - 1], outline=LINE, width=2)
    draw.text((64, 56), "Minecraft Captcha OCR", font=title_font, fill=INK)
    draw.text(
        (64, 150),
        "%s labelled captchas from %d anti-bot styles. A fine-tuned %s recogniser."
        % ("{:,}".format(rows), types, facts["model"]["family"]),
        font=sub_font,
        fill=MUTED,
    )
    draw.line([(64, 204), (width - 64, 204)], fill=LINE, width=1)
    picks = pick(cards, OG_PICKS, 6)
    x0, y0, cell_w, cell_h = 64, 236, 248, 152
    for index, card in enumerate(picks):
        col, row = index % 4, index // 4
        x = x0 + col * (cell_w + 12)
        y = y0 + row * (cell_h + 14)
        pngs = sorted((REPO / "dataset" / card["type_id"]).glob("*.png"))
        if not pngs:
            continue
        shot = Image.open(pngs[0]).convert("RGB")
        scale = min((cell_w - 8) / shot.width, (cell_h - 8) / shot.height)
        shot = shot.resize((round(shot.width * scale), round(shot.height * scale)),
                            Image.NEAREST)
        cell = Image.new("RGB", (cell_w, cell_h), "#ffffff")
        cell.paste(shot, ((cell_w - shot.width) // 2, (cell_h - shot.height) // 2))
        img.paste(cell, (x, y))
        draw.rectangle([x, y, x + cell_w - 1, y + cell_h - 1], outline=LINE, width=1)
    draw.text((64, height - 54), links["hf_dataset"].replace("https://", ""),
              font=small_font, fill=MUTED)
    draw.text((760, height - 54), links["github"].replace("https://", ""),
              font=small_font, fill=ACCENT)
    img.save(out_path, optimize=True)

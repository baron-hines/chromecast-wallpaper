"""Render a wallpaper image: a background (photo or solid color) plus optional text."""
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageFont, ImageOps

WIDTH, HEIGHT = 3840, 2160
SAFE_MARGIN = 0.07          # fraction of each edge kept clear of text, in case the TV crops
FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
)
POSITIONS = ("center", "top", "bottom", "top-left", "top-right", "bottom-left", "bottom-right")
BACKDROPS = ("shadow", "band", "none")
# Google TV ambient mode draws its own overlays in three corners. A dark box goes behind
# each so it stays readable on a bright image. Positions are fractions of the frame, fitted
# to photos of the den TV; the boxes around the TV name and album name are sized from the
# number of characters.
OVERLAY_CHAR_W = 0.0068          # average width of one character of the TV name
ALBUM_CHAR_W = 0.0065            # same for the smaller album name, which starts near x 0.028
# Ambient mode shifts its overlays a little over time (seen 0.023 to 0.036 for the album
# name), so the boxes are sized for the whole range rather than one photo.
WIDGET_BOX_PAD = 0.015
WIDGET_BOX_ALPHA = 120           # 0 (clear) to 255 (solid black)


def widget_boxes(cast_name="Living Room TV", album="Living Room Wallpaper"):
    """(left, top, right, bottom) of each box, sized for one TV's labels."""
    w, pad = OVERLAY_CHAR_W, WIDGET_BOX_PAD
    return (
        (0.953 - len(cast_name) * w - pad, 0.009, 0.993, 0.13),   # top right: Cast name, Wi-Fi network
        (0.805, 0.895, 0.99, 0.99),                               # bottom right: weather, clock
        (0.0105, 0.929, 0.046 + len(album) * ALBUM_CHAR_W, 0.986),   # bottom left: album name
    )


@dataclass
class Spec:
    image: Path | None = None
    color: str = "#101820"
    text: str | None = None
    text_color: str = "#ffffff"
    text_size: float = 0.08          # fraction of image height per line
    position: str = "center"
    backdrop: str = "shadow"
    font: Path | None = None
    widget_boxes: bool = True

    def describe(self):
        bg = f"image {self.image}" if self.image else f"color {self.color}"
        if not self.widget_boxes:
            bg += ", no widget boxes"
        if not self.text:
            return f"{bg}, no text"
        return (f"{bg}, text {self.text!r} ({self.position}, {self.text_color}, "
                f"size {self.text_size:g}, backdrop {self.backdrop})")


def _font(spec, px):
    for p in ([spec.font] if spec.font else []) + [Path(c) for c in FONT_CANDIDATES]:
        if p and Path(p).is_file():
            return ImageFont.truetype(str(p), px)
    return ImageFont.load_default(px)


def _wrap(draw, text, font, max_w):
    lines = []
    for para in text.replace("\\n", "\n").split("\n"):
        words, line = para.split(), ""
        if not words:
            lines.append("")
            continue
        for w in words:
            trial = f"{line} {w}".strip()
            if draw.textlength(trial, font=font) <= max_w or not line:
                line = trial
            else:
                lines.append(line)
                line = w
        lines.append(line)
    return lines


def _background(spec):
    if spec.image:
        img = Image.open(spec.image)
        img = ImageOps.exif_transpose(img).convert("RGB")
        return ImageOps.fit(img, (WIDTH, HEIGHT), Image.LANCZOS)
    return Image.new("RGB", (WIDTH, HEIGHT), ImageColor.getrgb(spec.color))


def _widget_boxes(img, boxes):
    """Darken the corners where ambient mode draws its overlays."""
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    for left, top, right, bottom in boxes:
        draw.rounded_rectangle((int(left * WIDTH), int(top * HEIGHT), int(right * WIDTH), int(bottom * HEIGHT)),
                               radius=int(HEIGHT * 0.02), fill=(0, 0, 0, WIDGET_BOX_ALPHA))
    return Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")


def render(spec, room=None):
    """Return a WIDTH x HEIGHT RGB image. room (a rooms.yaml entry) sizes the widget boxes
    for that TV's name and album; without it they fit the longest names."""
    if spec.position not in POSITIONS:
        raise ValueError(f"position must be one of {', '.join(POSITIONS)}")
    if spec.backdrop not in BACKDROPS:
        raise ValueError(f"backdrop must be one of {', '.join(BACKDROPS)}")
    img = _background(spec)
    if spec.widget_boxes:
        labels = {k: room[k] for k in ("cast_name", "album") if room and k in room}
        img = _widget_boxes(img, widget_boxes(**labels))
    if not spec.text:
        return img

    mx, my = int(WIDTH * SAFE_MARGIN), int(HEIGHT * SAFE_MARGIN)
    box_w, box_h = WIDTH - 2 * mx, HEIGHT - 2 * my
    draw = ImageDraw.Draw(img)

    # Shrink the font until the wrapped text fits inside the safe area.
    px = max(12, int(HEIGHT * spec.text_size))
    while True:
        font = _font(spec, px)
        lines = _wrap(draw, spec.text, font, box_w)
        line_h = int(px * 1.25)
        widths = [draw.textlength(line, font=font) for line in lines]
        block_w, block_h = int(max(widths)), line_h * len(lines)
        if (block_w <= box_w and block_h <= box_h) or px <= 12:
            break
        px = int(px * 0.9)

    horiz = "left" if "left" in spec.position else "right" if "right" in spec.position else "center"
    vert = "top" if spec.position.startswith("top") else "bottom" if spec.position.startswith("bottom") else "center"
    x0 = {"left": mx, "right": WIDTH - mx - block_w, "center": (WIDTH - block_w) // 2}[horiz]
    y0 = {"top": my, "bottom": HEIGHT - my - block_h, "center": (HEIGHT - block_h) // 2}[vert]

    fill = ImageColor.getrgb(spec.text_color)
    if spec.backdrop == "band":
        pad = int(px * 0.6)
        band = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(band).rounded_rectangle(
            (x0 - pad, y0 - pad, x0 + block_w + pad, y0 + block_h + pad), radius=pad, fill=(0, 0, 0, 140))
        img = Image.alpha_composite(img.convert("RGBA"), band).convert("RGB")
        draw = ImageDraw.Draw(img)
    elif spec.backdrop == "shadow":
        shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
        sd = ImageDraw.Draw(shadow)
        off = max(2, px // 25)
        for i, line in enumerate(lines):
            lx = _line_x(x0, block_w, widths[i], horiz)
            sd.text((lx + off, y0 + i * line_h + off), line, font=font, fill=(0, 0, 0, 200))
        shadow = shadow.filter(ImageFilter.GaussianBlur(max(2, px // 18)))
        img = Image.alpha_composite(img.convert("RGBA"), shadow).convert("RGB")
        draw = ImageDraw.Draw(img)

    for i, line in enumerate(lines):
        draw.text((_line_x(x0, block_w, widths[i], horiz), y0 + i * line_h), line, font=font, fill=fill)
    return img


def _line_x(x0, block_w, line_w, horiz):
    if horiz == "left":
        return x0
    if horiz == "right":
        return x0 + block_w - line_w
    return x0 + (block_w - line_w) / 2


def save(img, png_path, jpg_path=None):
    """Save the full-quality PNG (for the album) and, optionally, a lighter JPEG (for casting)."""
    png_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(png_path, "PNG", optimize=True)
    if jpg_path:
        img.save(jpg_path, "JPEG", quality=90, optimize=True)

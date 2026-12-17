"""Regenerate the animated README GIFs in docs/assets/.

Plain Pillow drawing, no network. Run: python scripts/make_readme_gifs.py
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "assets"
W, H = 900, 540
BG = (13, 17, 23)
PANEL = (22, 27, 34)
BORDER = (48, 54, 61)
TEXT = (230, 237, 243)
MUTED = (139, 148, 158)
ACCENT = (217, 119, 87)
GREEN = (63, 185, 80)
BLUE = (88, 166, 255)

FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")


def font(size: int, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont:
    if mono:
        name = "DejaVuSansMono-Bold.ttf" if bold else "DejaVuSansMono.ttf"
    else:
        name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    return ImageFont.truetype(str(FONT_DIR / name), size)


def base(title: str, subtitle: str) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    draw.text((48, 36), title, font=font(34, bold=True), fill=TEXT)
    draw.text((48, 86), subtitle, font=font(21), fill=MUTED)
    return img, draw


def box(draw, xy, heading, lines, color):
    x0, y0, x1, y1 = xy
    draw.rounded_rectangle(xy, radius=16, fill=PANEL, outline=color, width=3)
    draw.text((x0 + 18, y0 + 18), heading, font=font(20, bold=True), fill=color)
    y = y0 + 58
    for line in lines:
        draw.text((x0 + 18, y), line, font=font(15, mono=True), fill=TEXT)
        y += 30


def arrow(draw, x, y, color=ACCENT):
    draw.line([(x, y), (x + 54, y)], fill=color, width=5)
    draw.polygon([(x + 54, y - 11), (x + 54, y + 11), (x + 78, y)], fill=color)


def how_it_works() -> list[Image.Image]:
    frames = []
    steps = [
        ("1. You ask", ["Format this SQL", "and check the CSV."]),
        ("2. Claude picks", ["format_sql", "analyze_csv"]),
        ("3. Server runs", ["Plain Python code.", "No API key needed."]),
        ("4. Result back", ["SELECT id, name", "FROM users"]),
    ]
    for shown in range(1, len(steps) + 1):
        img, draw = base(
            "How it works",
            "Claude calls local tools over MCP. The server runs over stdio.",
        )
        positions = [(48, 170), (258, 170), (468, 170), (678, 170)]
        for index in range(shown):
            heading, lines = steps[index]
            x, y = positions[index]
            color = [BLUE, ACCENT, GREEN, BLUE][index]
            box(draw, (x, y, x + 190, y + 190), heading, lines, color)
            if index < shown - 1:
                arrow(draw, x + 192, y + 95)
        draw.text(
            (48, 430),
            "7 tools in one small server: SQL, DDL, CSV, dbt, Snowflake,",
            font=font(22), fill=MUTED,
        )
        draw.text(
            (48, 464),
            "pipeline config, and ETL lineage.",
            font=font(22), fill=MUTED,
        )
        frames.append(img)
    frames.append(frames[-1].copy())
    return frames


def tools_overview() -> list[Image.Image]:
    groups = [
        ("Write SQL and DDL", ["format_sql", "json_to_ddl", "generate_snowflake_table"], BLUE),
        ("Check your data", ["analyze_csv", "validate_pipeline_config"], GREEN),
        ("Build and explain", ["generate_dbt_model", "summarize_etl_lineage"], ACCENT),
    ]
    frames = []
    for shown in range(1, len(groups) + 1):
        img, draw = base(
            "The 7 tools",
            "Small, focused tools. Each one takes text in and returns text out.",
        )
        positions = [(48, 180), (330, 180), (612, 180)]
        for index in range(shown):
            heading, lines, color = groups[index]
            x, y = positions[index]
            box(draw, (x, y, x + 250, y + 210), heading, lines, color)
        draw.text(
            (48, 450),
            "Bad input returns a clear error message instead of a crash.",
            font=font(22), fill=MUTED,
        )
        frames.append(img)
    frames.append(frames[-1].copy())
    return frames


def save(frames: list[Image.Image], name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    frames[0].save(
        OUT / name,
        save_all=True,
        append_images=frames[1:],
        duration=[1100] * (len(frames) - 1) + [2200],
        loop=0,
    )
    print(f"wrote docs/assets/{name} ({len(frames)} frames)")


if __name__ == "__main__":
    save(how_it_works(), "how-it-works.gif")
    save(tools_overview(), "tools.gif")

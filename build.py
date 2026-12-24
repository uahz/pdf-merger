"""生成本程序图标并打包为单文件 Windows EXE。"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from PyInstaller import __main__ as pyinstaller


ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"


def create_icons() -> None:
    ASSETS.mkdir(exist_ok=True)
    image = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    draw.rounded_rectangle((8, 8, 248, 248), radius=54, fill="#4F6BED")
    draw.rounded_rectangle((65, 45, 190, 215), radius=13, fill="#D9E2FF")
    draw.rounded_rectangle((48, 30, 190, 205), radius=14, fill="#FFFFFF")
    draw.polygon(((157, 30), (190, 63), (157, 63)), fill="#DCE5F5")
    draw.line((157, 30, 157, 63, 190, 63), fill="#C5D2EA", width=3)

    draw.rounded_rectangle((69, 86, 169, 92), radius=3, fill="#C7D3E8")
    draw.rounded_rectangle((69, 105, 150, 111), radius=3, fill="#D5DEED")
    draw.rounded_rectangle((36, 133, 202, 188), radius=12, fill="#243B8F")

    try:
        font = ImageFont.truetype("arialbd.ttf", 38)
    except OSError:
        font = ImageFont.load_default(size=38)
    text_box = draw.textbbox((0, 0), "PDF", font=font)
    text_width = text_box[2] - text_box[0]
    text_height = text_box[3] - text_box[1]
    draw.text(
        ((256 - text_width) / 2, 160 - text_height / 2 - text_box[1]),
        "PDF",
        font=font,
        fill="#FFFFFF",
    )

    image.save(ASSETS / "pdf_merger.png")
    image.save(
        ASSETS / "pdf_merger.ico",
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )


def build() -> None:
    create_icons()
    build_directory = ROOT / ".build"
    build_directory.mkdir(exist_ok=True)
    add_data = f"{ASSETS / 'pdf_merger.png'};assets"
    arguments = [
        str(ROOT / "app.py"),
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name",
        "PDF合并器",
        "--icon",
        str(ASSETS / "pdf_merger.ico"),
        "--add-data",
        add_data,
        # tkinterdnd2 自带 PyInstaller 钩子，显式声明 hidden import 防止 try/except 导入被漏收。
        "--hidden-import",
        "tkinterdnd2",
        "--collect-all",
        "tkinterdnd2",
        "--distpath",
        str(ROOT),
        "--workpath",
        str(build_directory / "work"),
        "--specpath",
        str(build_directory),
    ]
    pyinstaller.run(arguments)


if __name__ == "__main__":
    build()

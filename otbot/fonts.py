from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from otbot.constants import FONT_EXTENSIONS, WEIGHT_CLASS, WEIGHT_HEBREW

SOURCE_RANK = {".otf": 0, ".ttf": 1, ".woff": 2, ".woff2": 3}


@dataclass
class FontFace:
    path: Path
    family: str
    preferred_family: str
    style: str
    preferred_style: str
    weight: int
    italic: bool
    hebrew: bool

    @property
    def figma_family(self) -> str:
        return self.preferred_family or self.family

    @property
    def figma_style(self) -> str:
        return self.preferred_style or self.style

    @property
    def style_token(self) -> str:
        base = WEIGHT_CLASS.get(_nearest_weight(self.weight), "Regular")
        return base + ("Italic" if self.italic else "")

    @property
    def weight_name_en(self) -> str:
        base = WEIGHT_CLASS.get(_nearest_weight(self.weight), "Regular")
        return base + (" Italic" if self.italic else "")

    @property
    def weight_name_he(self) -> str:
        base = WEIGHT_HEBREW.get(WEIGHT_CLASS.get(_nearest_weight(self.weight), "Regular"), "רגיל")
        return base + (" נטוי" if self.italic else "")


def _nearest_weight(weight: int) -> int:
    return min(WEIGHT_CLASS, key=lambda item: abs(item - weight))


def _name(table, name_id: int) -> str:
    value = table.getDebugName(name_id)
    return value.strip() if value else ""


def english_token(family: str) -> str:
    cleaned = re.sub(r"^OH[\s_\-]*", "", family.strip(), flags=re.IGNORECASE)
    parts = re.findall(r"[A-Za-z0-9]+", cleaned)
    if not parts:
        parts = ["Font"]
    return "".join(part[:1].upper() + part[1:] for part in parts)


def read_face(path: Path) -> FontFace:
    from fontTools.ttLib import TTFont

    font = TTFont(path, fontNumber=0)
    try:
        names = font["name"]
        family = _name(names, 16) or _name(names, 1) or path.stem
        preferred = _name(names, 16) or _name(names, 1)
        style = _name(names, 17) or _name(names, 2) or "Regular"
        preferred_style = _name(names, 17) or _name(names, 2) or "Regular"
        weight = 400
        italic = False
        if "OS/2" in font:
            weight = int(getattr(font["OS/2"], "usWeightClass", 400) or 400)
            fs_selection = int(getattr(font["OS/2"], "fsSelection", 0) or 0)
            italic = bool(fs_selection & 1)
        if not italic and "Italic" in style:
            italic = True
        cmap = font.getBestCmap() or {}
        hebrew = any(0x0590 <= code <= 0x05FF for code in cmap)
        return FontFace(
            path=path,
            family=family,
            preferred_family=preferred,
            style=style,
            preferred_style=preferred_style,
            weight=weight,
            italic=italic,
            hebrew=hebrew,
        )
    finally:
        font.close()


def find_font_files(root: Path) -> list[Path]:
    found: list[Path] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if any(part.startswith("OH_") for part in path.relative_to(root).parts):
            continue
        if path.suffix.lower() in FONT_EXTENSIONS:
            found.append(path)
    return found


def group_faces(paths: list[Path]) -> list[FontFace]:
    grouped: dict[tuple[int, bool], FontFace] = {}
    for path in paths:
        face = read_face(path)
        key = (_nearest_weight(face.weight), face.italic)
        current = grouped.get(key)
        if current is None or SOURCE_RANK[path.suffix.lower()] < SOURCE_RANK[current.path.suffix.lower()]:
            grouped[key] = face
    return [grouped[key] for key in sorted(grouped)]


def convert_face(source: Path, dest: Path, flavor: str | None) -> None:
    from fontTools.ttLib import TTFont

    dest.parent.mkdir(parents=True, exist_ok=True)
    font = TTFont(source, fontNumber=0)
    try:
        font.flavor = flavor
        font.save(dest)
    finally:
        font.close()


def install_faces(files: list[Path], fonts_dir: Path | None = None) -> list[Path]:
    target = fonts_dir or (Path.home() / "Library" / "Fonts")
    target.mkdir(parents=True, exist_ok=True)
    installed: list[Path] = []
    for source in files:
        dest = target / source.name
        shutil.copy2(source, dest)
        installed.append(dest)
    return installed

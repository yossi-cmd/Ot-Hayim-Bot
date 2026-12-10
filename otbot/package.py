from __future__ import annotations

import shutil
import zipfile
from pathlib import Path

from otbot.constants import DEMO_TEXT, GALLERY_DIR_NAMES, IMAGE_EXTENSIONS
from otbot.fonts import FontFace, convert_face, english_token, find_font_files, group_faces
from otbot.names import split_person_names


def _copy_or_convert(face: FontFace, dest: Path, suffix: str) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if face.path.suffix.lower() == suffix:
        shutil.copy2(face.path, dest)
        return dest
    flavor = {".woff": "woff", ".woff2": "woff2"}.get(suffix)
    convert_face(face.path, dest, flavor)
    return dest


def find_copyright(root: Path) -> Path | None:
    pdfs = [
        path
        for path in root.rglob("*.pdf")
        if path.is_file() and not any(part.startswith("OH_") for part in path.relative_to(root).parts)
    ]
    if not pdfs:
        return None
    for path in pdfs:
        label = path.stem.lower()
        if "copyright" in label or "זכויות" in path.stem:
            return path
    return pdfs[0]


def list_choice_images(root: Path) -> list[Path]:
    images: list[Path] = []
    for path in root.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in IMAGE_EXTENSIONS:
            continue
        parts = path.relative_to(root).parts
        if any(part.startswith("OH_") for part in parts):
            continue
        if any(part.lower() in GALLERY_DIR_NAMES for part in parts):
            continue
        if "לאתר" in path.stem:
            continue
        images.append(path)
    return sorted(images)


def list_gallery_images(root: Path) -> list[Path]:
    images: list[Path] = []
    for path in root.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in IMAGE_EXTENSIONS:
            continue
        parts = path.relative_to(root).parts[:-1]
        if any(part.lower() in GALLERY_DIR_NAMES for part in parts):
            images.append(path)
    return sorted(images)


def package_folder(root: Path) -> dict:
    faces = group_faces(find_font_files(root))
    if not faces:
        raise SystemExit(f"לא נמצא קובץ גופן בתיקייה {root}")

    token = english_token(faces[0].figma_family)
    bundle_name = f"OH_{token}"
    file_base = f"OH{token}"
    bundle = root / bundle_name
    if bundle.exists():
        shutil.rmtree(bundle)
    web = bundle / "Web"
    desktop = bundle / "Desktop"
    web.mkdir(parents=True)
    desktop.mkdir(parents=True)

    weights = []
    desktop_files: list[Path] = []
    for face in faces:
        stem = f"{file_base}-{face.style_token}"
        otf = _copy_or_convert(face, desktop / f"{stem}.otf", ".otf")
        ttf = _copy_or_convert(face, desktop / f"{stem}.ttf", ".ttf")
        woff = _copy_or_convert(face, web / f"{stem}.woff", ".woff")
        woff2 = _copy_or_convert(face, web / f"{stem}.woff2", ".woff2")
        desktop_files.extend([otf, ttf])
        weights.append(
            {
                "weight_name": face.weight_name_he,
                "weight_name_en": face.weight_name_en,
                "weight": str(_css_weight(face.weight)),
                "english": "" if face.hebrew else "true",
                "demo_text": DEMO_TEXT,
                "hide_chars": "",
                "allow-chars": "",
                "files": {
                    "otf": str(otf),
                    "ttf": str(ttf),
                    "woff": str(woff),
                    "woff2": str(woff2),
                },
                "figma_family": face.figma_family,
                "figma_style": face.figma_style,
            }
        )

    copyright_src = find_copyright(root)
    copyright_name = ""
    if copyright_src:
        copyright_name = f"Copyright_{file_base}.pdf"
        shutil.copy2(copyright_src, bundle / copyright_name)

    zip_path = root / f"{bundle_name}.zip"
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(bundle.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(bundle).as_posix())

    regular = next((item for item in weights if item["weight"] == "400" and "Italic" not in item["weight_name_en"]), weights[0])
    hebrew_name, english_name = split_person_names(root.name)
    return {
        "person_name": root.name,
        "hebrew_name": hebrew_name,
        "english_name": english_name,
        "english_token": token,
        "font_name": token,
        "bundle": str(bundle),
        "zip": str(zip_path),
        "weights": weights,
        "desktop_files": [str(path) for path in desktop_files],
        "figma_family": regular["figma_family"],
        "figma_style": regular["figma_style"],
        "images": [str(path) for path in list_choice_images(root)],
        "gallery": [str(path) for path in list_gallery_images(root)],
        "copyright": copyright_name,
    }


def _css_weight(weight: int) -> int:
    return min((100, 200, 300, 400, 500, 600, 700, 800, 900), key=lambda item: abs(item - weight))

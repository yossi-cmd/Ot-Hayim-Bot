from __future__ import annotations

import io
from pathlib import Path

from PIL import Image

from otbot.constants import EXPORT_TARGETS


def compress_webp(source: Path, dest: Path, kind: str) -> Path:
    minimum, maximum, max_edge = EXPORT_TARGETS[kind]
    image = Image.open(source)
    image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
    image.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)

    best_bytes: bytes | None = None
    best_distance: int | None = None
    for _ in range(5):
        low, high = 40, 92
        for _attempt in range(7):
            quality = (low + high) // 2
            buffer = io.BytesIO()
            image.save(buffer, format="WEBP", quality=quality, method=6)
            payload = buffer.getvalue()
            distance = 0 if minimum <= len(payload) <= maximum else min(abs(len(payload) - minimum), abs(len(payload) - maximum))
            if best_distance is None or distance < best_distance:
                best_bytes = payload
                best_distance = distance
            if len(payload) > maximum:
                high = quality - 1
            elif len(payload) < minimum:
                low = quality + 1
            else:
                best_bytes = payload
                best_distance = 0
                break
        if best_distance == 0 or max(image.size) < 480:
            break
        image = image.resize((int(image.width * 0.85), int(image.height * 0.85)), Image.Resampling.LANCZOS)

    if not best_bytes:
        raise SystemExit(f"לא הצלחתי לכווץ את {source.name}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(best_bytes)
    return dest

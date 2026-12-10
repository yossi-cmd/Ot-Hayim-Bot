from __future__ import annotations

import json
from pathlib import Path

from otbot.config import library_root
from otbot.drive import download_drive_folder
from otbot.figma_bridge import export_from_figma
from otbot.fonts import install_faces
from otbot.package import package_folder
from otbot.state import read_state, write_state


def emit(payload: dict) -> None:
    print("OTBOT_RESULT=" + json.dumps(payload, ensure_ascii=False))


def prepare(url: str, library: Path | None = None) -> dict:
    root = library or library_root()
    root.mkdir(parents=True, exist_ok=True)
    folder = download_drive_folder(url, root)
    info = package_folder(folder)
    installed = install_faces([Path(item["files"]["otf"]) for item in info["weights"]])
    info.update(
        {
            "folder": str(folder),
            "drive_url": url,
            "installed_fonts": [str(path) for path in installed],
            "exports": {},
            "profile_source": "",
            "handwrite_source": "",
        }
    )
    write_state(folder, info)
    print(f"התיקייה מוכנה: {folder}")
    print(f"גופן: {info['figma_family']} / {info['figma_style']}")
    print(f"זיפ: {info['zip']}")
    if not info["images"]:
        print("לא נמצאו תמונות לבחירה.")
    else:
        print("תמונות לבחירה:")
        for index, path in enumerate(info["images"], start=1):
            print(f"  {index}. {path}")
    emit(info)
    return info


def resolve_choice(value: str, images: list[str], folder: Path) -> Path:
    candidate = Path(value).expanduser()
    if candidate.is_file():
        return candidate
    by_index = None
    if value.isdigit():
        index = int(value)
        if 1 <= index <= len(images):
            by_index = Path(images[index - 1])
    matches = []
    for image in images:
        path = Path(image)
        if path.name == value or value in path.name or str(path) == value:
            matches.append(path)
    if by_index and by_index.exists():
        return by_index
    if len(matches) == 1:
        return matches[0]
    inside = folder / value
    if inside.is_file():
        return inside
    raise SystemExit(f"לא מצאתי את התמונה {value}")


def run_figma(folder: Path, profile: str, handwriting: str, timeout: int) -> dict:
    state = read_state(folder)
    profile_path = resolve_choice(profile, state.get("images") or [], folder)
    hand_path = resolve_choice(handwriting, state.get("images") or [], folder)
    if profile_path.resolve() == hand_path.resolve():
        raise SystemExit("כתב היד ותמונת הפרופיל צריכים להיות שני קבצים שונים.")
    saved = export_from_figma(
        person_name=state["person_name"],
        font_family=state["figma_family"],
        font_style=state["figma_style"],
        profile=profile_path,
        handwriting=hand_path,
        folder=folder,
        timeout=timeout,
    )
    state["profile_source"] = str(profile_path)
    state["handwrite_source"] = str(hand_path)
    state["exports"] = {key: str(path) for key, path in saved.items()}
    write_state(folder, state)
    emit(state)
    return state


def run_upload(
    folder: Path,
    content: str,
    dry_run: bool = False,
    degree: str = "",
    degree_en: str = "",
    life_period: str = "",
    life_period_en: str = "",
    designers: list[str] | None = None,
    content_en: str = "",
    skip_translate: bool = False,
) -> dict:
    from otbot.config import wordpress_settings
    from otbot.names import split_person_names
    from otbot.ranks import translate_degree
    from otbot.wordpress import WordPress, build_payload, resolve_designers, upload_state

    state = read_state(folder)
    if not state.get("hebrew_name") or not state.get("english_name"):
        hebrew_name, english_name = split_person_names(str(state.get("person_name") or folder.name))
        state["hebrew_name"] = state.get("hebrew_name") or hebrew_name
        state["english_name"] = state.get("english_name") or english_name
    for key, value in (
        ("degree", degree),
        ("degree_en", degree_en),
        ("life_period", life_period),
        ("life_period_en", life_period_en),
    ):
        if value:
            state[key] = value
    if state.get("degree") and not state.get("degree_en"):
        state["degree_en"] = translate_degree(str(state["degree"]))
    if designers:
        state["designer_names"] = [name.strip() for name in designers if name.strip()]
        state.pop("designer_ids", None)
    if content_en.strip():
        state["content_en"] = content_en.strip()
    write_state(folder, state)
    if dry_run:
        media = {
            "cover": {"id": 0, "url": state.get("exports", {}).get("cover", "")},
            "profile": {"url": state.get("exports", {}).get("profile", "")},
            "handwriting": {"url": state.get("exports", {}).get("handwriting", "")},
            "zip": {"url": state.get("zip", "")},
            "gallery": [{"url": path} for path in state.get("gallery") or []],
            "weights": {},
        }
        for weight in state["weights"]:
            stem = Path(weight["files"]["woff2"]).stem
            media["weights"][stem] = {"woff2": weight["files"]["woff2"], "woff": weight["files"]["woff"]}
        payload = build_payload(state, content, media)
        emit(payload)
        return payload

    settings = wordpress_settings()
    wp = WordPress(settings["url"], settings["user"], settings["password"])
    if state.get("designer_names") and not state.get("designer_ids"):
        state["designer_ids"] = resolve_designers(wp, list(state["designer_names"]))
        write_state(folder, state)
    result = upload_state(wp, state, content)
    state["post_id"] = result["post_id"]
    state["edit_link"] = result["edit_link"]
    write_state(folder, state)
    print(f"נוצרה טיוטה: {result['edit_link']}")
    if result.get("title"):
        print(f"כותרת: {result['title']}")
    if result.get("slug"):
        print(f"מזהה כתובת: {result['slug']}")
    if result["missing_meta"]:
        print(
            "וורדפרס לא החזיר את שדות המטא האלה. ב-JetEngine יש להדליק הופעה ב-REST: "
            + ", ".join(result["missing_meta"])
        )
    if not skip_translate and (content_en.strip() or state.get("content_en")):
        english = create_english_translation(wp, state, content_en=content_en or state.get("content_en") or "")
        if english:
            result["post_id_en"] = english["post_id"]
            result["edit_link_en"] = english["edit_link"]
            result["slug_en"] = english.get("slug") or ""
            state.update(
                {
                    "post_id_en": english["post_id"],
                    "edit_link_en": english["edit_link"],
                    "content_en": english.get("content") or "",
                }
            )
            write_state(folder, state)
    emit(result)
    return result


def run_translate(folder: Path, content_en: str, post_id: int = 0) -> dict:
    from otbot.config import wordpress_settings
    from otbot.names import split_person_names
    from otbot.wordpress import WordPress

    state = read_state(folder)
    if not state.get("hebrew_name") or not state.get("english_name"):
        hebrew_name, english_name = split_person_names(str(state.get("person_name") or folder.name))
        state["hebrew_name"] = state.get("hebrew_name") or hebrew_name
        state["english_name"] = state.get("english_name") or english_name
    if post_id:
        state["post_id"] = post_id
    if not state.get("post_id"):
        raise SystemExit("אין post_id עברי. העבירו --post-id או הריצו upload קודם.")
    state["content_en"] = content_en.strip()
    write_state(folder, state)
    settings = wordpress_settings()
    wp = WordPress(settings["url"], settings["user"], settings["password"])
    result = create_english_translation(wp, state, content_en=content_en)
    if not result:
        raise SystemExit("יצירת התרגום לא הצליחה.")
    state["post_id_en"] = result["post_id"]
    state["edit_link_en"] = result["edit_link"]
    write_state(folder, state)
    emit(result)
    return result


def create_english_translation(wp, state: dict, content_en: str = "") -> dict | None:
    from otbot.names import english_display_name, post_slug

    post_id = int(state.get("post_id") or 0)
    if not post_id:
        print("אין פוסט עברי לתרגום.")
        return None
    title = english_display_name(state)
    if not title:
        print("אין שם באנגלית ליצירת תרגום. דלגתי.")
        return None
    english_body = (content_en or state.get("content_en") or "").strip()
    if not english_body:
        print("חסר תוכן באנגלית לתרגום. דלגתי.")
        return None

    created = wp.create_translation(post_id, "en")
    en_id = int(created["id"])
    slug = post_slug(state) + "-en"
    updated = wp.fill_english_translation(en_id, title, english_body, slug)
    edit_link = created.get("edit_link") or f"{wp.url}/wp-admin/post.php?post={en_id}&action=edit"
    print(f"טיוטה באנגלית: {edit_link}")
    print(f"כותרת EN: {(updated.get('title') or {}).get('raw') or title}")
    print(f"מזהה כתובת EN: {updated.get('slug') or slug}")
    return {
        "post_id": en_id,
        "edit_link": edit_link,
        "slug": updated.get("slug") or slug,
        "title": (updated.get("title") or {}).get("raw") or title,
        "content": english_body,
        "created": bool(created.get("created")),
    }

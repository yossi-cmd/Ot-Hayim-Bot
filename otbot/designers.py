from __future__ import annotations

import re
from pathlib import Path

from otbot.names import post_slug
from otbot.wordpress import WordPress

# אייקונים שכבר קיימים בספריית המדיה, כמו אצל גילת בן לולו.
SOCIAL_PRESETS = {
    "instagram": {
        "he": "אינסטגרם",
        "en": "Instagram",
        "icon": "https://www.ot-hayim.co.il/wp-content/uploads/2024/07/Instagram_logo_2022.svg",
    },
    "facebook": {
        "he": "פייסבוק",
        "en": "Facebook",
        "icon": "https://www.ot-hayim.co.il/wp-content/uploads/2024/07/2023_Facebook_icon.svg",
    },
    "website": {
        "he": "אתר",
        "en": "Website",
        "icon": "https://www.ot-hayim.co.il/wp-content/uploads/2024/07/web_3694300.svg",
    },
    "email": {
        "he": "מייל",
        "en": "Email",
        "icon": "https://www.ot-hayim.co.il/wp-content/uploads/2023/12/לוגו-מייל-למייל.png",
    },
    "whatsapp": {
        "he": "וואטסאפ",
        "en": "WhatsApp",
        "icon": "https://www.ot-hayim.co.il/wp-content/uploads/2023/12/לוגו-וואטסאפ-למייל.png",
    },
    "linkedin": {
        "he": "לינקדאין",
        "en": "Linkedin",
        "icon": "",
    },
    "behance": {
        "he": "ביהנס",
        "en": "behance",
        "icon": "",
    },
}

SOCIAL_ALIASES = {
    "instagram": "instagram",
    "ig": "instagram",
    "אינסטגרם": "instagram",
    "facebook": "facebook",
    "fb": "facebook",
    "פייסבוק": "facebook",
    "website": "website",
    "site": "website",
    "web": "website",
    "אתר": "website",
    "email": "email",
    "mail": "email",
    "מייל": "email",
    "whatsapp": "whatsapp",
    "וואטסאפ": "whatsapp",
    "ווטסאפ": "whatsapp",
    "linkedin": "linkedin",
    "לינקדאין": "linkedin",
    "behance": "behance",
    "ביהנס": "behance",
}

GENDERS = {
    "אישה": "אישה",
    "אשה": "אישה",
    "woman": "אישה",
    "female": "אישה",
    "גבר": "גבר",
    "man": "גבר",
    "male": "גבר",
}


def normalize_gender(value: str) -> str:
    raw = (value or "").strip()
    mapped = GENDERS.get(raw) or GENDERS.get(raw.lower())
    if not mapped:
        raise SystemExit("מגדר לא מוכר. האפשרויות: אישה, גבר.")
    return mapped


def normalize_social_kind(value: str) -> str:
    raw = (value or "").strip()
    mapped = SOCIAL_ALIASES.get(raw) or SOCIAL_ALIASES.get(raw.lower())
    if not mapped:
        known = "instagram, facebook, website, email, whatsapp, linkedin, behance"
        raise SystemExit(f"רשת לא מוכרת: {raw}. האפשרויות: {known}.")
    return mapped


def designer_first_name(full_name: str, override: str = "") -> str:
    wanted = (override or "").strip()
    if wanted:
        return wanted
    parts = (full_name or "").split()
    if not parts:
        raise SystemExit("חסר שם מעצב.")
    return parts[0]


def designer_description(text: str) -> str:
    # Term descriptions drop HTML for this site user, so paragraphs stay as blank lines.
    # The designer page turns those blank lines back into paragraphs.
    stripped = (text or "").strip()
    if not stripped:
        raise SystemExit("תיאור המעצב ריק.")
    if re.search(r"<[a-zA-Z][^>]*>", stripped):
        stripped = re.sub(r"</p>\s*<p[^>]*>", "\n\n", stripped, flags=re.IGNORECASE)
        stripped = re.sub(r"<br\s*/?>", "\n", stripped, flags=re.IGNORECASE)
        stripped = re.sub(r"<[^>]+>", "", stripped)
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", stripped) if part.strip()]
    if not paragraphs:
        raise SystemExit("תיאור המעצב ריק.")
    return "\n\n".join(paragraphs)


def designer_slug(english_name: str) -> str:
    slug = post_slug({"english_name": english_name})
    if not slug or slug == "font":
        raise SystemExit("חסר שם מעצב באנגלית, אי אפשר לבנות מזהה כתובת.")
    return slug


def normalize_link(kind: str, link: str) -> str:
    value = (link or "").strip()
    if not value:
        raise SystemExit("חסר קישור לרשת.")
    if kind == "email":
        if value.lower().startswith("mailto:"):
            return value
        if "@" not in value:
            raise SystemExit(f"מייל לא תקין: {value}")
        return "mailto:" + value
    if not value.startswith(("http://", "https://")):
        raise SystemExit(f"הקישור צריך להתחיל ב-http: {value}")
    return value


def _split_pair(raw: str, flag: str) -> tuple[str, str]:
    if "=" not in raw:
        raise SystemExit(f"{flag} צריך להיות בפורמט סוג=ערך, למשל instagram=https://...")
    kind, value = raw.split("=", 1)
    kind = kind.strip()
    value = value.strip()
    if not kind or not value:
        raise SystemExit(f"{flag} צריך להיות בפורמט סוג=ערך.")
    return kind, value


def parse_social_args(social_args: list[str], icon_args: list[str]) -> list[dict]:
    icons: dict[str, str] = {}
    for raw in icon_args:
        kind, path = _split_pair(raw, "--social-icon")
        icons[normalize_social_kind(kind)] = path
    items = []
    for raw in social_args:
        kind, link = _split_pair(raw, "--social")
        kind = normalize_social_kind(kind)
        items.append({"kind": kind, "link": link, "icon_path": icons.pop(kind, "")})
    if icons:
        missing = ", ".join(icons)
        raise SystemExit(f"יש אייקון בלי קישור תואם: {missing}")
    return items


def social_repeaters(
    items: list[dict],
    hebrew_first: str,
    english_first: str,
) -> tuple[dict, dict]:
    hebrew: dict = {}
    english: dict = {}
    for index, item in enumerate(items):
        kind = normalize_social_kind(str(item.get("kind") or ""))
        preset = SOCIAL_PRESETS[kind]
        icon = str(item.get("icon") or preset["icon"] or "").strip()
        if not icon:
            raise SystemExit(f"לרשת {preset['he']} צריך קובץ אייקון.")
        link = normalize_link(kind, str(item.get("link") or ""))
        hebrew[f"item-{index}"] = {
            "icon": icon,
            "social-name": preset["he"],
            "link": link,
            "first-name": hebrew_first,
        }
        english[f"item-{index}"] = {
            "icon": icon,
            "social-name": preset["en"],
            "link": link,
            "first-name": english_first,
        }
    return hebrew, english


def build_designer_terms(
    *,
    name: str,
    name_en: str,
    gender: str,
    description: str,
    description_en: str,
    image_url: str,
    social: list[dict],
    first_name: str = "",
    first_name_en: str = "",
) -> dict:
    hebrew_name = (name or "").strip()
    english_name = (name_en or "").strip()
    if not hebrew_name:
        raise SystemExit("חסר שם מעצב בעברית.")
    if not english_name:
        raise SystemExit("חסר שם מעצב באנגלית.")
    image = (image_url or "").strip()
    if not image:
        raise SystemExit("חסרה תמונת פרופיל של המעצב.")
    slug = designer_slug(english_name)
    hebrew_first = designer_first_name(hebrew_name, first_name)
    english_first = designer_first_name(english_name, first_name_en)
    hebrew_social, english_social = social_repeaters(social, hebrew_first, english_first)
    gender_value = normalize_gender(gender)
    meta_he = {
        "men-or-women": gender_value,
        "image-designer": image,
        "social": hebrew_social,
    }
    meta_en = {
        "men-or-women": gender_value,
        "image-designer": image,
        "social": english_social,
    }
    return {
        "he": {
            "name": hebrew_name,
            "slug": f"{slug}-he",
            "description": designer_description(description),
            "meta": meta_he,
        },
        "en": {
            "name": english_name,
            "slug": f"{slug}-en",
            "description": designer_description(description_en),
            "meta": meta_en,
        },
    }


def create_designer(
    wp: WordPress,
    *,
    name: str,
    name_en: str,
    gender: str,
    description: str,
    description_en: str,
    image: Path,
    social: list[dict],
    first_name: str = "",
    first_name_en: str = "",
) -> dict:
    hebrew_name = (name or "").strip()
    english_name = (name_en or "").strip()
    existing = wp.find_designer(hebrew_name)
    if existing:
        raise SystemExit(f"כבר קיים מעצב בשם {existing['name']} (#{existing['id']}).")
    existing_en = wp.find_designer(english_name)
    if existing_en:
        raise SystemExit(f"כבר קיים מעצב בשם {existing_en['name']} (#{existing_en['id']}).")
    base = designer_slug(english_name)
    for suffix in ("he", "en"):
        slug = f"{base}-{suffix}"
        found = wp.find_designer_by_slug(slug)
        if found:
            raise SystemExit(f"כבר קיים מעצב עם המזהה {slug} ({found['name']}).")

    image_path = Path(image)
    if not image_path.is_file():
        raise SystemExit(f"לא מצאתי את תמונת הפרופיל: {image_path}")
    suffix = image_path.suffix.lower() or ".webp"
    uploaded = wp.upload_media(image_path, f"תמונת-פרופיל-{hebrew_name}-לאתר{suffix}")

    prepared = []
    for item in social:
        icon = str(item.get("icon") or "")
        icon_path = str(item.get("icon_path") or "")
        if icon_path:
            path = Path(icon_path)
            if not path.is_file():
                raise SystemExit(f"לא מצאתי אייקון: {path}")
            icon = wp.upload_media(path, path.name)["url"]
        prepared.append({"kind": item.get("kind") or "", "link": item.get("link") or "", "icon": icon})

    pair = build_designer_terms(
        name=hebrew_name,
        name_en=english_name,
        gender=gender,
        description=description,
        description_en=description_en,
        image_url=uploaded["url"],
        social=prepared,
        first_name=first_name,
        first_name_en=first_name_en,
    )
    return wp.create_designer_terms(pair)

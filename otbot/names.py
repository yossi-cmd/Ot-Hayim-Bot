from __future__ import annotations

import re


def split_person_names(folder_name: str) -> tuple[str, str]:
    value = (folder_name or "").strip()
    if " - " in value:
        hebrew, english = value.split(" - ", 1)
        return hebrew.strip(), english.strip()
    return value, ""


def hebrew_display_name(state_or_name: dict | str) -> str:
    if isinstance(state_or_name, dict):
        if state_or_name.get("hebrew_name"):
            return str(state_or_name["hebrew_name"]).strip()
        return split_person_names(str(state_or_name.get("person_name") or ""))[0]
    return split_person_names(state_or_name)[0]


def english_display_name(state: dict) -> str:
    if state.get("english_name"):
        return str(state["english_name"]).strip()
    _, english = split_person_names(str(state.get("person_name") or ""))
    return english


def post_slug(state: dict) -> str:
    source = english_display_name(state) or str(state.get("english_token") or "")
    # Keep word separators as hyphens; do not collapse the English name into one token.
    slug = source.strip().lower()
    slug = re.sub(r"[^a-z0-9]+", "-", slug)
    return slug.strip("-") or "font"

from __future__ import annotations

import re

# Abbreviation / full Hebrew name → English abbreviation used on the site.
RANK_EN = {
    "טור'": "PVT",
    "טוראי": "PVT",
    'רב"ט': "CPL",
    "רב-טוראי": "CPL",
    "סמל": "SGT",
    'סמ"ר': "SSG",
    "סמל ראשון": "SSG",
    'רס"ל': "SFC",
    "רב-סמל": "SFC",
    'רס"ר': "MSG",
    "רב-סמל ראשון": "MSG",
    'רס"מ': "SGM",
    "רב-סמל מתקדם": "SGM",
    'רס"ב': "WO",
    "רב-סמל בכיר": "WO",
    'רנ"ג': "CWO",
    "רב-נגד": "CWO",
    'סג"ם': "2LT",
    "סגן משנה": "2LT",
    "סגן": "1LT",
    "סרן": "CPT",
    'רס"ן': "MAJ",
    "רב-סרן": "MAJ",
    'סא"ל': "LTC",
    "סגן-אלוף": "LTC",
    'אל"מ': "COL",
    "אלוף-משנה": "COL",
    'תא"ל': "BG",
    "תת-אלוף": "BG",
    "אלוף": "MG",
    'רא"ל': "LTG",
    "רב-אלוף": "LTG",
}

RESERVE_MARKERS = ("(במיל')", "(במיל׳)", "(במיל)", "במיל'")


def normalize_quotes(text: str) -> str:
    return (
        text.replace("״", '"')
        .replace("׳", "'")
        .replace("’", "'")
        .replace("‘", "'")
        .replace("”", '"')
        .replace("“", '"')
        .strip()
    )


def translate_degree(degree: str) -> str:
    text = normalize_quotes(degree or "")
    if not text:
        return ""
    reserve = False
    for marker in RESERVE_MARKERS:
        if marker in text:
            reserve = True
            text = text.replace(marker, " ")
    text = re.sub(r"\s+", " ", text).strip(" -")
    if not text:
        return "(Res.)" if reserve else ""

    by_length = sorted(RANK_EN.items(), key=lambda item: len(item[0]), reverse=True)
    translated = ""
    for hebrew, english in by_length:
        if text == hebrew or text.startswith(hebrew + " ") or text.endswith(" " + hebrew):
            translated = english
            break
        if hebrew in text and len(hebrew) >= 2:
            # Prefer exact token match around word boundaries for short ranks like סגן.
            pattern = r"(?<!\S)" + re.escape(hebrew) + r"(?!\S)"
            if re.search(pattern, text):
                translated = english
                break
    if not translated:
        return ""
    if reserve:
        return f"{translated} (Res.)"
    return translated

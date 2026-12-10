from __future__ import annotations

import html
import re
from pathlib import Path

import requests
from requests.auth import HTTPBasicAuth

from otbot.constants import DEMO_TEXT, FONT_NAME_DIF
from otbot.names import hebrew_display_name, post_slug
from otbot.ranks import translate_degree

MIMES = {
    ".webp": "image/webp",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".otf": "font/otf",
    ".ttf": "font/ttf",
    ".zip": "application/zip",
    ".pdf": "application/pdf",
}


def content_disposition(filename: str) -> str:
    cleaned = filename.replace("\\", "").replace('"', "").replace("\r", "").replace("\n", "")
    # HTTP headers are Latin-1. Encoding UTF-8 and decoding as Latin-1 keeps the
    # original UTF-8 bytes on the wire, so WordPress receives the Hebrew name.
    encoded = cleaned.encode("utf-8").decode("latin-1")
    return f'attachment; filename="{encoded}"'


def content_html(text: str) -> str:
    stripped = text.strip()
    if not stripped:
        raise SystemExit("תוכן הפוסט ריק.")
    if re.search(r"<[a-zA-Z][^>]*>", stripped):
        return stripped
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", stripped) if part.strip()]
    return "".join(
        "<p>" + html.escape(part).replace("\n", "<br>") + "</p>" for part in paragraphs
    )


def site_media_url(url: str) -> str:
    return (url or "").replace("https://vangus-cdn.com/www.ot-hayim.co.il/", "https://www.ot-hayim.co.il/")


class WordPress:
    def __init__(self, url: str, user: str, password: str) -> None:
        self.url = url.rstrip("/")
        self.base = self.url + "/wp-json/wp/v2"
        self.session = requests.Session()
        self.session.auth = HTTPBasicAuth(user, password)
        self.session.headers["User-Agent"] = "otbot/1.0 (Ot Hayim font upload)"

    def upload_media(self, path: Path, filename: str) -> dict:
        mime = MIMES.get(Path(filename).suffix.lower(), "application/octet-stream")
        response = self.session.post(
            self.base + "/media",
            data=path.read_bytes(),
            headers={
                "Content-Disposition": content_disposition(filename),
                "Content-Type": mime,
            },
            timeout=180,
        )
        if response.status_code >= 300:
            raise SystemExit(
                f"העלאת {filename} נכשלה ({response.status_code}): {response.text[:600]}"
            )
        body = response.json()
        source = site_media_url(body.get("source_url") or "")
        return {"id": body["id"], "url": source}

    def find_designer(self, name: str) -> dict | None:
        wanted = (name or "").strip()
        if not wanted:
            return None
        response = self.session.get(
            self.base + "/font-designers",
            params={"per_page": 100, "search": wanted},
            timeout=60,
        )
        if response.status_code >= 300:
            raise SystemExit(f"חיפוש מעצבים נכשל ({response.status_code}): {response.text[:400]}")
        exact = [term for term in response.json() if term.get("name") == wanted]
        if len(exact) == 1:
            return {"id": exact[0]["id"], "name": exact[0]["name"], "slug": exact[0].get("slug") or ""}
        return None

    def list_designer_matches(self, name: str) -> list[dict]:
        wanted = (name or "").strip()
        response = self.session.get(
            self.base + "/font-designers",
            params={"per_page": 100, "search": wanted},
            timeout=60,
        )
        if response.status_code >= 300:
            return []
        return [
            {"id": term["id"], "name": term.get("name") or "", "slug": term.get("slug") or ""}
            for term in response.json()
        ]

    def find_designer_by_slug(self, slug: str) -> dict | None:
        wanted = (slug or "").strip()
        if not wanted:
            return None
        response = self.session.get(
            self.base + "/font-designers",
            params={"slug": wanted, "per_page": 5},
            timeout=60,
        )
        if response.status_code >= 300:
            return None
        for term in response.json():
            if term.get("slug") == wanted:
                return {
                    "id": term["id"],
                    "name": term.get("name") or "",
                    "slug": term.get("slug") or "",
                }
        return None

    def create_designer_terms(self, pair: dict) -> dict:
        response = self.session.post(
            self.url + "/wp-json/otbot/v1/designer",
            json=pair,
            timeout=120,
        )
        if response.status_code == 404:
            raise SystemExit(
                "יצירת מעצב דורשת את הסניפט המעודכן "
                "wordpress-snippets/otbot-polylang-translate.php "
                "(נקודת הקצה POST /wp-json/otbot/v1/designer). "
                "עדכנו את Code Snippets והריצו שוב."
            )
        if response.status_code >= 300:
            raise SystemExit(
                f"יצירת המעצב נכשלה ({response.status_code}): {response.text[:800]}"
            )
        return response.json()

    def create_font(self, payload: dict) -> dict:
        response = self.session.post(self.base + "/fonts", json=payload, timeout=180)
        if response.status_code >= 300 and "the_font_repeater" in response.text:
            retry = dict(payload)
            meta = dict(retry.get("meta") or {})
            repeater = meta.get("the_font_repeater")
            if not isinstance(repeater, str):
                import json

                meta["the_font_repeater"] = json.dumps(repeater, ensure_ascii=False)
                retry["meta"] = meta
                response = self.session.post(self.base + "/fonts", json=retry, timeout=180)
        if response.status_code >= 300:
            raise SystemExit(
                f"יצירת הפוסט נכשלה ({response.status_code}): {response.text[:800]}"
            )
        body = response.json()
        return body

    def update_font(self, post_id: int, payload: dict) -> dict:
        response = self.session.post(f"{self.base}/fonts/{post_id}", json=payload, timeout=180)
        if response.status_code >= 300:
            raise SystemExit(
                f"עדכון הפוסט נכשל ({response.status_code}): {response.text[:800]}"
            )
        return response.json()

    def create_translation(self, from_post: int, lang: str = "en") -> dict:
        response = self.session.post(
            self.url + "/wp-json/otbot/v1/translate",
            json={"from_post": int(from_post), "lang": lang},
            timeout=120,
        )
        if response.status_code >= 300:
            raise SystemExit(
                f"יצירת תרגום נכשלה ({response.status_code}): {response.text[:800]}"
            )
        return response.json()

    def fill_english_translation(
        self,
        post_id: int,
        title: str,
        content: str,
        slug: str,
    ) -> dict:
        return self.update_font(
            post_id,
            {
                "title": title,
                "slug": slug,
                "content": content_html(content),
                "status": "draft",
            },
        )


def build_payload(state: dict, content: str, media: dict) -> dict:
    single_weight = len(state["weights"]) == 1
    repeater = {}
    for index, weight in enumerate(state["weights"]):
        files = weight["files"]
        stem = Path(files["woff2"]).stem
        raw_english = weight.get("english") or ""
        repeater[f"item-{index}"] = {
            "weight_name": "" if single_weight else weight["weight_name"],
            "weight_name_en": "" if single_weight else weight["weight_name_en"],
            "weight": weight["weight"],
            "weight_file": media["weights"][stem]["woff2"],
            "weight_file_woff": media["weights"][stem]["woff"],
            "english": "true" if str(raw_english).lower() in {"true", "1"} else "false",
            "demo_text": weight.get("demo_text") or DEMO_TEXT,
            "hide_chars": weight.get("hide_chars") or "",
            "allow-chars": weight.get("allow-chars") or "",
        }
    degree = state.get("degree") or ""
    degree_en = state.get("degree_en") or translate_degree(degree)
    payload = {
        "title": hebrew_display_name(state),
        "content": content_html(content),
        "slug": post_slug(state),
        "status": "draft",
        "featured_media": media["cover"]["id"],
        "meta": {
            "font-name": state["font_name"],
            "degree": degree,
            "degree_en": degree_en,
            "profile": media["profile"]["url"],
            "handwrite-image": media["handwriting"]["url"],
            "life-period": state.get("life_period") or "",
            "zip-to-down": media["zip"]["url"],
            "font-name-dif": FONT_NAME_DIF,
            "font-name-dif-en": FONT_NAME_DIF,
            "graduate_degree": "",
            "graduate_degree_en": "",
            "life-period_copy": state.get("life_period_en") or "",
            "gallery": [item["url"] for item in media["gallery"]],
            "the_font_repeater": repeater,
        },
    }
    designers = state.get("designer_ids") or []
    if designers:
        payload["font-designers"] = [int(item) for item in designers]
    return payload


def resolve_designers(wp: WordPress, names: list[str]) -> list[int]:
    ids: list[int] = []
    for name in names:
        wanted = name.strip()
        if not wanted:
            continue
        found = wp.find_designer(wanted)
        if found:
            ids.append(int(found["id"]))
            print(f"מעצב: {found['name']} (#{found['id']})")
            continue
        matches = wp.list_designer_matches(wanted)
        options = ", ".join(f"{item['name']} (#{item['id']})" for item in matches) or "אין הצעות"
        raise SystemExit(
            f'לא נמצאה התאמה מדויקת למעצב "{wanted}". מה שיש: {options}. '
            "אפשר ליצור מעצב חדש: שם בעברית, שם באנגלית, מגדר (אישה או גבר), "
            "ביוגרפיה בעברית ובאנגלית, תמונת פרופיל, וקישורי רשת."
        )
    return ids


def upload_state(wp: WordPress, state: dict, content: str) -> dict:
    exports = state.get("exports") or {}
    for key in ("cover", "profile", "handwriting"):
        if not exports.get(key) or not Path(exports[key]).is_file():
            raise SystemExit("חסרים קבצי התמונה אחרי פיגמה. קודם מריצים figma.")
    if state.get("designer_names") and not state.get("designer_ids"):
        state["designer_ids"] = resolve_designers(wp, list(state["designer_names"]))
    token = state["english_token"].lower()
    media = {
        "cover": wp.upload_media(Path(exports["cover"]), Path(exports["cover"]).name),
        "profile": wp.upload_media(Path(exports["profile"]), Path(exports["profile"]).name),
        "handwriting": wp.upload_media(Path(exports["handwriting"]), Path(exports["handwriting"]).name),
        "zip": wp.upload_media(Path(state["zip"]), f"OH_{state['english_token']}.zip"),
        "gallery": [],
        "weights": {},
    }
    for index, path in enumerate(state.get("gallery") or [], start=1):
        media["gallery"].append(wp.upload_media(Path(path), f"{token}-gallery-{index}{Path(path).suffix.lower()}"))
    for weight in state["weights"]:
        stem = Path(weight["files"]["woff2"]).stem
        media["weights"][stem] = {
            "woff2": wp.upload_media(Path(weight["files"]["woff2"]), f"{stem}.woff2")["url"],
            "woff": wp.upload_media(Path(weight["files"]["woff"]), f"{stem}.woff")["url"],
        }
    payload = build_payload(state, content, media)
    post = wp.create_font(payload)
    post_id = post["id"]
    link = f"{wp.url}/wp-admin/post.php?post={post_id}&action=edit"
    saved_meta = post.get("meta")
    missing = []
    if isinstance(saved_meta, dict):
        missing = [key for key in payload["meta"] if key not in saved_meta]
    return {
        "post_id": post_id,
        "edit_link": link,
        "link": post.get("link") or "",
        "missing_meta": missing,
        "slug": post.get("slug") or payload["slug"],
        "title": (post.get("title") or {}).get("raw") or payload["title"],
    }

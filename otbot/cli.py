from __future__ import annotations

import argparse
import warnings
from pathlib import Path

warnings.filterwarnings("ignore", category=FutureWarning)
warnings.filterwarnings("ignore", message="urllib3 v2 only supports OpenSSL")

from otbot.config import library_root
from otbot.drive import authorize
from otbot.pipeline import prepare, run_figma, run_translate, run_upload
from otbot.state import read_state


def _folder(value: str | None) -> Path:
    if value:
        return Path(value).expanduser().resolve()
    raise SystemExit("חסר נתיב תיקייה. העבירו --folder.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="otbot", description="בוט העלאת גופנים לאות חיים")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("auth-google", help="חיבור חד-פעמי לחשבון גוגל")

    prepare_cmd = sub.add_parser("prepare", help="הורדה מדרייב, אריזה והתקנת הגופן")
    prepare_cmd.add_argument("url")
    prepare_cmd.add_argument("--library", default="")

    figma_cmd = sub.add_parser("figma", help="עריכת תבנית פיגמה, ייצוא ודחיסה")
    figma_cmd.add_argument("--folder", required=True)
    figma_cmd.add_argument("--profile", required=True)
    figma_cmd.add_argument("--handwrite", required=True)
    figma_cmd.add_argument("--timeout", type=int, default=1800)

    upload_cmd = sub.add_parser("upload", help="העלאת טיוטת fonts לוורדפרס")
    upload_cmd.add_argument("--folder", required=True)
    upload_cmd.add_argument("--content", default="")
    upload_cmd.add_argument("--content-file", default="")
    upload_cmd.add_argument("--degree", default="")
    upload_cmd.add_argument("--degree-en", default="")
    upload_cmd.add_argument("--life-period", default="")
    upload_cmd.add_argument("--life-period-en", default="")
    upload_cmd.add_argument(
        "--designer",
        action="append",
        default=[],
        help="שם מעצב מטקסונומיית font-designers. אפשר כמה פעמים.",
    )
    upload_cmd.add_argument("--content-en", default="")
    upload_cmd.add_argument("--content-en-file", default="")
    upload_cmd.add_argument("--skip-translate", action="store_true")
    upload_cmd.add_argument("--dry-run", action="store_true")

    translate_cmd = sub.add_parser("translate", help="יצירת טיוטת אנגלית מקושרת בפולילנג")
    translate_cmd.add_argument("--folder", required=True)
    translate_cmd.add_argument("--content-en", default="")
    translate_cmd.add_argument("--content-en-file", default="")
    translate_cmd.add_argument("--post-id", type=int, default=0)

    status_cmd = sub.add_parser("status", help="הצגת מצב התיקייה")
    status_cmd.add_argument("--folder", required=True)

    designer_cmd = sub.add_parser("create-designer", help="יצירת מעצב חדש בעברית ובאנגלית")
    designer_cmd.add_argument("--name", required=True, help="שם בעברית")
    designer_cmd.add_argument("--name-en", required=True, help="שם באנגלית")
    designer_cmd.add_argument("--gender", required=True, help="אישה או גבר")
    designer_cmd.add_argument("--bio", default="")
    designer_cmd.add_argument("--bio-file", default="")
    designer_cmd.add_argument("--bio-en", default="")
    designer_cmd.add_argument("--bio-en-file", default="")
    designer_cmd.add_argument("--image", required=True, help="תמונת פרופיל")
    designer_cmd.add_argument("--first-name", default="", help="השם שמופיע בכפתור הרשת. ברירת מחדל: המילה הראשונה.")
    designer_cmd.add_argument("--first-name-en", default="")
    designer_cmd.add_argument(
        "--social",
        action="append",
        default=[],
        help="סוג=קישור, למשל instagram=https://... או email=name@example.com. אפשר כמה פעמים.",
    )
    designer_cmd.add_argument(
        "--social-icon",
        action="append",
        default=[],
        help="סוג=קובץ אייקון, למשל website=logo.png. חובה ללינקדאין וביהנס.",
    )

    args = parser.parse_args(argv)
    if args.command == "auth-google":
        authorize()
        return 0
    if args.command == "prepare":
        library = Path(args.library).expanduser() if args.library else library_root()
        prepare(args.url, library)
        return 0
    if args.command == "figma":
        run_figma(_folder(args.folder), args.profile, args.handwrite, args.timeout)
        return 0
    if args.command == "upload":
        content = args.content
        if args.content_file:
            content = Path(args.content_file).expanduser().read_text(encoding="utf-8")
        if not content.strip():
            raise SystemExit("חסר תוכן הפוסט. העבירו --content או --content-file.")
        content_en = args.content_en
        if args.content_en_file:
            content_en = Path(args.content_en_file).expanduser().read_text(encoding="utf-8")
        run_upload(
            _folder(args.folder),
            content,
            dry_run=args.dry_run,
            degree=args.degree,
            degree_en=args.degree_en,
            life_period=args.life_period,
            life_period_en=args.life_period_en,
            designers=args.designer,
            content_en=content_en,
            skip_translate=args.skip_translate,
        )
        return 0
    if args.command == "translate":
        content_en = args.content_en
        if args.content_en_file:
            content_en = Path(args.content_en_file).expanduser().read_text(encoding="utf-8")
        if not content_en.strip():
            raise SystemExit("חסר תוכן באנגלית. העבירו --content-en או --content-en-file.")
        run_translate(_folder(args.folder), content_en, post_id=args.post_id)
        return 0
    if args.command == "status":
        from otbot.pipeline import emit

        emit(read_state(_folder(args.folder)))
        return 0
    if args.command == "create-designer":
        from otbot.config import wordpress_settings
        from otbot.designers import create_designer, parse_social_args
        from otbot.wordpress import WordPress

        bio = args.bio
        if args.bio_file:
            bio = Path(args.bio_file).expanduser().read_text(encoding="utf-8")
        bio_en = args.bio_en
        if args.bio_en_file:
            bio_en = Path(args.bio_en_file).expanduser().read_text(encoding="utf-8")
        settings = wordpress_settings()
        wp = WordPress(settings["url"], settings["user"], settings["password"])
        created = create_designer(
            wp,
            name=args.name,
            name_en=args.name_en,
            gender=args.gender,
            description=bio,
            description_en=bio_en,
            image=Path(args.image).expanduser(),
            social=parse_social_args(args.social, args.social_icon),
            first_name=args.first_name,
            first_name_en=args.first_name_en,
        )
        for lang, label in (("he", "עברית"), ("en", "אנגלית")):
            term = created.get(lang) or {}
            print(f"מעצב ב{label}: {term.get('name') or ''} (#{term.get('id')})")
            if term.get("edit_link"):
                print(term["edit_link"])
            if term.get("link"):
                print(term["link"])
        return 0
    return 1

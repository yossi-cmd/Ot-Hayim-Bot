from __future__ import annotations

import io
import os
import shutil
import threading
import time
import unittest
import zipfile
from pathlib import Path
from urllib.request import Request, urlopen

from PIL import Image

from otbot.compress import compress_webp
from otbot.drive import parse_folder_id
from otbot.fonts import english_token, install_faces
from otbot.package import package_folder
from otbot.names import post_slug, split_person_names
from otbot.ranks import translate_degree
from otbot.designers import SOCIAL_PRESETS, build_designer_terms, parse_social_args
from otbot.wordpress import build_payload, content_html

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_FONT = Path(
    "/Users/yossibiton/אות חיים/אור ברנדס/OH_OrBrandes/Desktop/OHOrBrandes-Regular.otf"
)


def workspace_temp(name: str) -> Path:
    base = ROOT / ".tmp-tests" / name
    if base.exists():
        shutil.rmtree(base)
    base.mkdir(parents=True)
    return base


class TokenTests(unittest.TestCase):
    def test_drive_folder_id(self) -> None:
        url = "https://drive.google.com/drive/folders/1hmz3qW_CZguFC_LHU1LPhH9KPCCz33Qc?usp=drive_link"
        self.assertEqual(parse_folder_id(url), "1hmz3qW_CZguFC_LHU1LPhH9KPCCz33Qc")

    def test_english_token(self) -> None:
        self.assertEqual(english_token("OH OrBrandes"), "OrBrandes")
        self.assertEqual(english_token("OHOrBrandes"), "OrBrandes")
        self.assertEqual(english_token("Or Brandes"), "OrBrandes")

    def test_content_html(self) -> None:
        html = content_html("שורה ראשונה\n\nשורה שנייה")
        self.assertIn("<p>שורה ראשונה</p>", html)
        self.assertIn("<p>שורה שנייה</p>", html)

    def test_names_and_ranks(self) -> None:
        hebrew, english = split_person_names("עֹז ישעיה גרובר - Oz Yeshaia Gruber")
        self.assertEqual(hebrew, "עֹז ישעיה גרובר")
        self.assertEqual(english, "Oz Yeshaia Gruber")
        self.assertEqual(
            post_slug({"english_name": english, "english_token": "OzYeshayaGrober"}),
            "oz-yeshaia-gruber",
        )
        self.assertEqual(translate_degree('סמ"ר'), "SSG")
        self.assertEqual(translate_degree("סרן"), "CPT")
        self.assertEqual(translate_degree('סמ"ר (במיל\')'), "SSG (Res.)")

    def test_designer_terms_match_gilat_shape(self) -> None:
        pair = build_designer_terms(
            name="גילת בן לולו",
            name_en="Gilat Ben Lulu",
            gender="woman",
            description="אני גילת.\n\nנשואה.",
            description_en="I'm Gilat.\n\nMarried.",
            image_url="https://example.com/gilat.webp",
            social=[
                {"kind": "facebook", "link": "https://www.facebook.com/gilatbenlulu"},
                {"kind": "instagram", "link": "https://www.instagram.com/gilat.graphics/"},
                {"kind": "email", "link": "gilat@example.com"},
            ],
        )
        hebrew = pair["he"]
        english = pair["en"]
        self.assertEqual(hebrew["slug"], "gilat-ben-lulu-he")
        self.assertEqual(english["slug"], "gilat-ben-lulu-en")
        self.assertEqual(hebrew["meta"]["men-or-women"], "אישה")
        self.assertEqual(english["meta"]["men-or-women"], "אישה")
        self.assertEqual(hebrew["meta"]["image-designer"], "https://example.com/gilat.webp")
        facebook = hebrew["meta"]["social"]["item-0"]
        self.assertEqual(facebook["social-name"], "פייסבוק")
        self.assertEqual(facebook["first-name"], "גילת")
        self.assertEqual(facebook["icon"], SOCIAL_PRESETS["facebook"]["icon"])
        self.assertEqual(english["meta"]["social"]["item-0"]["social-name"], "Facebook")
        self.assertEqual(english["meta"]["social"]["item-0"]["first-name"], "Gilat")
        self.assertEqual(hebrew["meta"]["social"]["item-2"]["link"], "mailto:gilat@example.com")
        self.assertEqual(hebrew["description"], "אני גילת.\n\nנשואה.")
        self.assertEqual(english["description"], "I'm Gilat.\n\nMarried.")

    def test_designer_custom_icon_and_gender(self) -> None:
        pair = build_designer_terms(
            name="דני כהן",
            name_en="Dani Cohen",
            gender="גבר",
            description="מעצב.",
            description_en="Designer.",
            image_url="https://example.com/dani.webp",
            social=[
                {
                    "kind": "linkedin",
                    "link": "https://www.linkedin.com/in/dani",
                    "icon": "https://example.com/in.png",
                }
            ],
            first_name="דניאל",
            first_name_en="Daniel",
        )
        self.assertEqual(pair["he"]["meta"]["men-or-women"], "גבר")
        self.assertEqual(pair["he"]["meta"]["social"]["item-0"]["social-name"], "לינקדאין")
        self.assertEqual(pair["he"]["meta"]["social"]["item-0"]["first-name"], "דניאל")
        self.assertEqual(pair["en"]["meta"]["social"]["item-0"]["first-name"], "Daniel")
        parsed = parse_social_args(
            ["instagram=https://www.instagram.com/dani/", "website=https://dani.example"],
            ["website=/tmp/logo.png"],
        )
        self.assertEqual(parsed[1]["kind"], "website")
        self.assertEqual(parsed[1]["icon_path"], "/tmp/logo.png")
        with self.assertRaises(SystemExit):
            build_designer_terms(
                name="דני כהן",
                name_en="Dani Cohen",
                gender="גבר",
                description="מעצב.",
                description_en="Designer.",
                image_url="https://example.com/dani.webp",
                social=[{"kind": "behance", "link": "https://www.behance.net/dani"}],
            )


class PackageTests(unittest.TestCase):
    def setUp(self) -> None:
        if not SAMPLE_FONT.exists():
            self.skipTest("sample font is not on this machine")
        self.tmp = workspace_temp("package")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_package_matches_site_zip(self) -> None:
        person = self.tmp / "אור ברנדס"
        person.mkdir()
        shutil.copy(SAMPLE_FONT, person / "מקור.otf")
        (person / "Copyright_sample.pdf").write_bytes(b"%PDF-1.4")
        Image.new("RGB", (1200, 800), (20, 40, 60)).save(person / "פרופיל.jpg")
        gallery = person / "גלריה"
        gallery.mkdir()
        Image.new("RGB", (40, 40), (9, 9, 9)).save(gallery / "use.jpg")

        info = package_folder(person)
        self.assertEqual(info["english_token"], "OrBrandes")
        self.assertEqual(info["font_name"], "OrBrandes")
        self.assertTrue(info["images"])
        self.assertEqual(len(info["gallery"]), 1)
        self.assertEqual(info["weights"][0]["weight_name"], "רגיל")
        self.assertEqual(info["weights"][0]["weight"], "400")

        with zipfile.ZipFile(info["zip"]) as archive:
            names = set(archive.namelist())
        self.assertIn("Web/OHOrBrandes-Regular.woff2", names)
        self.assertIn("Web/OHOrBrandes-Regular.woff", names)
        self.assertIn("Desktop/OHOrBrandes-Regular.otf", names)
        self.assertIn("Desktop/OHOrBrandes-Regular.ttf", names)
        self.assertIn("Copyright_OHOrBrandes.pdf", names)

        fonts_dir = self.tmp / "fonts"
        installed = install_faces([Path(info["weights"][0]["files"]["otf"])], fonts_dir)
        self.assertTrue(installed[0].exists())

        payload = build_payload(
            info,
            "טקסט על האדם",
            {
                "cover": {"id": 5, "url": "https://example.com/cover.webp"},
                "profile": {"url": "https://example.com/profile.webp"},
                "handwriting": {"url": "https://example.com/hand.webp"},
                "zip": {"url": "https://example.com/font.zip"},
                "gallery": [{"url": "https://example.com/use.jpg"}],
                "weights": {
                    "OHOrBrandes-Regular": {
                        "woff2": "https://example.com/font.woff2",
                        "woff": "https://example.com/font.woff",
                    }
                },
            },
        )
        self.assertEqual(payload["title"], "אור ברנדס")
        self.assertEqual(payload["slug"], "orbrandes")
        self.assertEqual(payload["status"], "draft")
        self.assertEqual(payload["meta"]["font-name"], "OrBrandes")
        self.assertEqual(payload["meta"]["font-name-dif"], "[jet_engine_data]")
        self.assertEqual(payload["meta"]["font-name-dif-en"], "[jet_engine_data]")
        self.assertEqual(payload["meta"]["the_font_repeater"]["item-0"]["weight_name"], "")
        self.assertEqual(payload["meta"]["the_font_repeater"]["item-0"]["weight_name_en"], "")
        self.assertEqual(payload["meta"]["the_font_repeater"]["item-0"]["weight_file"], "https://example.com/font.woff2")
        self.assertEqual(payload["meta"]["the_font_repeater"]["item-0"]["weight_file_woff"], "https://example.com/font.woff")
        self.assertIn("טקסט על האדם", payload["content"])


class ExportTests(unittest.TestCase):
    def test_compress_and_bridge(self) -> None:
        os.environ["FIGMA_BRIDGE_PORT"] = "18765"
        tmp = workspace_temp("export")
        self.addCleanup(shutil.rmtree, tmp, True)
        source = tmp / "raw.png"
        Image.new("RGB", (1800, 1200), (180, 90, 40)).save(source)
        dest = compress_webp(source, tmp / "out.webp", "cover")
        size = dest.stat().st_size
        self.assertLessEqual(size, 120 * 1024)

        from otbot.figma_bridge import export_from_figma

        def client() -> None:
            deadline = time.time() + 8
            while time.time() < deadline:
                try:
                    with urlopen("http://127.0.0.1:18765/job", timeout=1) as response:
                        if response.status == 200:
                            break
                except Exception:
                    time.sleep(0.1)
            else:
                return
            hello = Request(
                "http://127.0.0.1:18765/hello",
                data=b'{"fileKey":"test-key"}',
                method="POST",
                headers={"Content-Type": "application/json"},
            )
            try:
                urlopen(hello, timeout=5).read()
            except Exception:
                pass
            png = io.BytesIO()
            Image.new("RGB", (900, 600), (10, 20, 30)).save(png, format="PNG")
            payload = png.getvalue()
            for name in ("cover", "profile", "handwriting"):
                request = Request(
                    f"http://127.0.0.1:18765/export/{name}",
                    data=payload,
                    method="POST",
                )
                urlopen(request, timeout=5).read()
            urlopen(Request("http://127.0.0.1:18765/export/done", data=b"", method="POST"), timeout=5).read()

        worker = threading.Thread(target=client, daemon=True)
        worker.start()
        saved = export_from_figma(
            "בדיקה",
            "OH OrBrandes",
            "Regular",
            source,
            source,
            tmp,
            timeout=15,
        )
        self.assertEqual(saved["cover"].parent.name, "לאתר")
        self.assertEqual(saved["cover"].name, "בדיקה קאבר.webp")
        self.assertEqual(saved["profile"].name, "בדיקה פרופיל.webp")
        self.assertEqual(saved["handwriting"].name, "בדיקה כתב יד.webp")


if __name__ == "__main__":
    unittest.main()

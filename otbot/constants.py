from __future__ import annotations

DEMO_TEXT = (
    "כתב ידו של אדם יחודי ואין דומה לו. הוא משקף משהו מאישיותו, משהו ממנו. "
    "יצירת פונט (גופן) על שמו – תשאיר בעולמנו אות חיים ממנו."
)

FONT_NAME_DIF = "[jet_engine_data]"

# weight_file on the site is the woff2 file. weight_file_woff is the woff file.
WEIGHT_CLASS = {
    100: "Thin",
    200: "ExtraLight",
    300: "Light",
    400: "Regular",
    500: "Medium",
    600: "SemiBold",
    700: "Bold",
    800: "ExtraBold",
    900: "Black",
}

WEIGHT_HEBREW = {
    "Thin": "דק",
    "ExtraLight": "דק במיוחד",
    "Light": "קליל",
    "Regular": "רגיל",
    "Medium": "בינוני",
    "SemiBold": "חצי עבה",
    "Bold": "עבה",
    "ExtraBold": "עבה במיוחד",
    "Black": "שחור",
}

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".tif", ".tiff"}
FONT_EXTENSIONS = {".otf", ".ttf", ".woff", ".woff2"}
GALLERY_DIR_NAMES = {"גלריה", "שימוש", "gallery", "uses"}

# Target compressed webp size, and a max edge in pixels.
EXPORT_TARGETS = {
    "cover": (70 * 1024, 120 * 1024, 1600),
    "profile": (70 * 1024, 120 * 1024, 1000),
    "handwriting": (130 * 1024, 170 * 1024, 1600),
}

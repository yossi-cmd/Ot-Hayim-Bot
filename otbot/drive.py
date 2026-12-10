from __future__ import annotations

import io
import re
from pathlib import Path

from otbot.config import CONFIG_DIR, DRIVE_SCOPES, GOOGLE_CREDENTIALS, GOOGLE_TOKEN

FOLDER_MIME = "application/vnd.google-apps.folder"
GOOGLE_APP_PREFIX = "application/vnd.google-apps."
FOLDER_URL = re.compile(r"/folders/([a-zA-Z0-9_-]+)")


def parse_folder_id(url: str) -> str:
    text = url.strip()
    match = FOLDER_URL.search(text)
    if match:
        return match.group(1)
    if re.fullmatch(r"[a-zA-Z0-9_-]{20,}", text):
        return text
    raise SystemExit("הלינק אינו תיקיית גוגל דרייב. צריך קישור שמכיל /folders/.")


def _credentials():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    if not GOOGLE_CREDENTIALS.exists():
        raise SystemExit(
            "חסר קובץ הרשאה של גוגל.\n"
            "1. ב-Google Cloud הפעילו את Google Drive API.\n"
            "2. צרו OAuth Client מסוג Desktop.\n"
            "3. הורידו את ה-JSON אל config/google-credentials.json\n"
            "4. הריצו: .venv/bin/python -m otbot auth-google"
        )

    creds = None
    if GOOGLE_TOKEN.exists():
        creds = Credentials.from_authorized_user_file(str(GOOGLE_TOKEN), DRIVE_SCOPES)
    if creds and creds.valid:
        return creds
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        GOOGLE_TOKEN.write_text(creds.to_json(), encoding="utf-8")
        return creds

    flow = InstalledAppFlow.from_client_secrets_file(str(GOOGLE_CREDENTIALS), DRIVE_SCOPES)
    creds = flow.run_local_server(port=0)
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    GOOGLE_TOKEN.write_text(creds.to_json(), encoding="utf-8")
    return creds


def drive_service():
    from googleapiclient.discovery import build

    return build("drive", "v3", credentials=_credentials(), cache_discovery=False)


def authorize() -> None:
    _credentials()
    print("החיבור לגוגל דרייב נשמר.")


def _safe_name(name: str) -> str:
    cleaned = name.replace("/", "־").replace("\x00", "").strip()
    return cleaned or "file"


def _list_children(service, folder_id: str) -> list[dict]:
    files: list[dict] = []
    token = None
    while True:
        response = (
            service.files()
            .list(
                q=f"'{folder_id}' in parents and trashed = false",
                fields="nextPageToken, files(id, name, mimeType, size)",
                pageSize=200,
                pageToken=token,
                supportsAllDrives=True,
                includeItemsFromAllDrives=True,
            )
            .execute()
        )
        files.extend(response.get("files", []))
        token = response.get("nextPageToken")
        if not token:
            return files


def _download_file(service, file_id: str, dest: Path) -> None:
    from googleapiclient.http import MediaIoBaseDownload

    dest.parent.mkdir(parents=True, exist_ok=True)
    request = service.files().get_media(fileId=file_id, supportsAllDrives=True)
    with io.FileIO(dest, "wb") as handle:
        downloader = MediaIoBaseDownload(handle, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()


def _download_tree(service, folder_id: str, dest: Path, skipped: list[str]) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    for item in _list_children(service, folder_id):
        name = _safe_name(item["name"])
        mime = item.get("mimeType", "")
        target = dest / name
        if mime == FOLDER_MIME:
            _download_tree(service, item["id"], target, skipped)
            continue
        if mime.startswith(GOOGLE_APP_PREFIX):
            skipped.append(name)
            continue
        print(f"מוריד {name}")
        _download_file(service, item["id"], target)


def download_drive_folder(url: str, library: Path) -> Path:
    service = drive_service()
    folder_id = parse_folder_id(url)
    meta = (
        service.files()
        .get(fileId=folder_id, fields="id, name, mimeType", supportsAllDrives=True)
        .execute()
    )
    if meta.get("mimeType") != FOLDER_MIME:
        raise SystemExit("הלינק אינו תיקייה.")
    person = _safe_name(meta["name"])
    dest = library / person
    skipped: list[str] = []
    print(f"יוצר תיקייה {dest}")
    _download_tree(service, folder_id, dest, skipped)
    if skipped:
        print("דילגתי על קבצי גוגל שאינם קבצים רגילים: " + ", ".join(skipped))
    return dest

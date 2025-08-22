import os
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
BOOKS_DIR = DATA_DIR / "books"
TRANSLATIONS_FILE = DATA_DIR / "translations.json"
TR_EN_FILE = DATA_DIR / "tr-en.json"
STATIC_DIR = ROOT / "static"

# env
TRANSLATE_PROVIDER = os.getenv("TRANSLATE_PROVIDER", "libre")
LIBRE_BASE = os.getenv("LIBRE_BASE", "https://libretranslate.com")
DEEPL_KEY = os.getenv("DEEPL_KEY", "")
GOOGLE_TLD = os.getenv("GOOGLE_TLD", "translate.googleapis.com")
OCR_LANGS = os.getenv("OCR_LANGS", "eng+tur")

for p in [DATA_DIR, BOOKS_DIR]:
    p.mkdir(parents=True, exist_ok=True)

# küçük yardımcılar

def load_json(path, default):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return default

def save_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")

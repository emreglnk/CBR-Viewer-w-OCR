from __future__ import annotations
from pathlib import Path
import zipfile
import hashlib
from typing import List
from .config import BOOKS_DIR

# CBR desteği için rarfile -> unrar/bsdtar gerekir.
try:
    import rarfile  # type: ignore
    RAR_OK = True
except Exception:
    RAR_OK = False

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def book_id_for(path: Path) -> str:
    h = hashlib.sha1(path.read_bytes()).hexdigest()[:16]
    return h


def extract_cbz(src: Path, dest: Path) -> List[Path]:
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(src, 'r') as zf:
        members = [m for m in zf.namelist() if Path(m).suffix.lower() in IMAGE_EXTS]
        members.sort()
        zf.extractall(dest)
    # sayfaları sırala
    pages = sorted([p for p in dest.rglob('*') if p.suffix.lower() in IMAGE_EXTS])
    return pages


def extract_cbr(src: Path, dest: Path) -> List[Path]:
    if not RAR_OK:
        raise RuntimeError(".cbr için 'rarfile' + sistemde unrar/bsdtar gerekli.")
    dest.mkdir(parents=True, exist_ok=True)
    with rarfile.RarFile(src) as rf:
        members = [m for m in rf.namelist() if Path(m).suffix.lower() in IMAGE_EXTS]
        members.sort()
        rf.extractall(dest)
    pages = sorted([p for p in dest.rglob('*') if p.suffix.lower() in IMAGE_EXTS])
    return pages


def handle_upload(src: Path) -> dict:
    bid = book_id_for(src)
    out_dir = BOOKS_DIR / bid
    images_dir = out_dir / "images"
    if images_dir.exists():
        # zaten var -> sayfaları oku
        pages = sorted([p for p in images_dir.rglob('*') if p.suffix.lower() in IMAGE_EXTS])
        return {"book_id": bid, "pages": [str(p.relative_to(out_dir)) for p in pages]}

    images_dir.mkdir(parents=True, exist_ok=True)
    if src.suffix.lower() == ".cbz":
        pages = extract_cbz(src, images_dir)
    elif src.suffix.lower() == ".cbr":
        pages = extract_cbr(src, images_dir)
    else:
        raise ValueError("Yalnızca .cbr/.cbz desteklenir")

    return {"book_id": bid, "pages": [str(p.relative_to(out_dir)) for p in pages]}

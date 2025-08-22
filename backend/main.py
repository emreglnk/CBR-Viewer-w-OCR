from __future__ import annotations
from fastapi import FastAPI, UploadFile, File, Form
from fastapi.responses import JSONResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path
import asyncio
import json
import re

from fastapi.staticfiles import StaticFiles
from .config import STATIC_DIR, BOOKS_DIR, DATA_DIR, OCR_LANGS
from .extractors import handle_upload
from .ocr import ocr_page
from .translate import TranslationService

app = FastAPI(title="Comic OCR Popover Viewer")

app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

translator = TranslationService()

# ---- Helpers ----
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
_num_re = re.compile(r"(\d+)")

def _natural_key(s: str):
    return [int(t) if t.isdigit() else t for t in _num_re.split(s)]

def _list_images(out_dir: Path):
    img_dir = out_dir / "images"
    images = [p for p in img_dir.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_EXTS]
    images.sort(key=lambda p: _natural_key(str(p.relative_to(img_dir)).lower()))
    return images

@app.post("/api/upload")
async def upload(file: UploadFile = File(...)):
    tmp = DATA_DIR / file.filename
    tmp.write_bytes(await file.read())

    info = handle_upload(tmp)
    book_id = info["book_id"]
    out_dir = BOOKS_DIR / book_id
    # Her zaman aynı doğal sıralamayı kullan
    images = _list_images(out_dir)

    # OCR görevleri
    tasks = []
    for idx, img_path in enumerate(images):
        page_json = out_dir / "pages" / f"{idx:04d}.json"
        if not page_json.exists():
            tasks.append(asyncio.to_thread(ocr_page, img_path, page_json, OCR_LANGS))
    if tasks:
        await asyncio.gather(*tasks)

    return {"book_id": book_id, "num_pages": len(images)}

@app.get("/api/book/{book_id}/pages")
async def list_pages(book_id: str):
    out_dir = BOOKS_DIR / book_id
    images = _list_images(out_dir)
    pages = []
    for idx, p in enumerate(images):
        pages.append({
            "index": idx,
            "image": f"/api/book/{book_id}/image/{idx}",
            "ocr": f"/api/book/{book_id}/ocr/{idx}",
        })
    return {"pages": pages}

@app.get("/api/book/{book_id}/image/{index}")
async def get_image(book_id: str, index: int):
    out_dir = BOOKS_DIR / book_id
    images = _list_images(out_dir)
    target = images[index]
    return FileResponse(target)

@app.get("/api/book/{book_id}/ocr/{index}")
async def get_ocr(book_id: str, index: int, refresh: int = 0):
    out_dir = BOOKS_DIR / book_id
    page_json = out_dir / "pages" / f"{index:04d}.json"
    images = _list_images(out_dir)
    target = images[index]

    regenerate = bool(refresh)
    if page_json.exists():
        try:
            data = json.loads(page_json.read_text(encoding="utf-8"))
            # Eski sürümde 'source' olmayabilir; veya farklı sayfa ile eşleşmiş olabilir
            if data.get("source") != target.name:
                regenerate = True
        except Exception:
            regenerate = True
    else:
        regenerate = True

    if regenerate:
        data = ocr_page(target, page_json, OCR_LANGS)
    else:
        # mevcut ve uyumlu
        data = json.loads(page_json.read_text(encoding="utf-8"))
    return JSONResponse(content=data)

@app.post("/api/translate")
async def translate(text: str = Form(...), src: str = Form("en"), tgt: str = Form("tr")):
    out = await translator.translate(text, src, tgt)
    return {"text": text, "translated": out}

# Mount static last so it doesn't shadow /api routes
app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")

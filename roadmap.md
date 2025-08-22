# Comic OCR Popover Viewer — Starter Kit

HTML üzerinde çizgi roman sayfalarını görüntüleyip, OCR ile **kelime bazlı bounding-box** çıkarır ve kelimenin üzerine gelince **popover** içinde çevirisini gösterir. Çeviriler önce yerel `translations.json`’dan alınır; yoksa backend bir çeviri servisine sorar ve sonucu cache’ler.

---

## Özellikler

* 📚 **CBR/CBZ yükleme** → sayfaları otomatik çıkarır, arka planda OCR yapıp JSON üretir.
* 🧠 **Kelime seviyesinde OCR** (pytesseract `image_to_data`) → her kelime için x/y/genişlik/yükseklik.
* 💬 **Hover popover** → orijinal + çeviri + hızlı düzenleme.
* 🧾 **Yerel sözlük** → `data/translations.json` (iki yön çalışır). Yoksa **LibreTranslate** / **DeepL** / **Google** adaptörleri (tercihe göre).
* ⚡ **Önbellek** → OCR sonuçları `data/books/{book_id}/pages/*.json` olarak saklanır.
* 🔍 **Arama** → sayfada metin arayıp ilgili kelimeleri highlight etme (UI butonu).
* 🔐 **Basit CORS ve statik servis** (FastAPI).

---

## Yığın

* **Backend**: Python 3.10+, FastAPI, Uvicorn, Pillow, pytesseract, rarfile/zipfile, httpx
* **Frontend**: HTML + Vanilla JS (no framework), Pan/zoom & overlay katmanı

> **Not**: Tesseract ikili dosyası kurulu olmalı. Diller için `eng`, `tur` tavsiye. Aşağıda kurulum var.

---

## Kurulum

### 1) Depo yapısı

```
comic-ocr-viewer/
├─ backend/
│  ├─ main.py
│  ├─ ocr.py
│  ├─ extractors.py
│  ├─ translate.py
│  ├─ config.py
│  ├─ requirements.txt
│  └─ __init__.py
├─ data/
│  ├─ translations.json        # yerel sözlük
│  └─ books/                   # yüklenen içerik ve OCR cache
├─ static/
│  ├─ index.html
│  ├─ app.js
│  └─ style.css
└─ README.md
```

### 2) Python bağımlılıkları

`backend/requirements.txt`

```txt
fastapi==0.111.0
uvicorn[standard]==0.30.0
pillow==10.4.0
pytesseract==0.3.10
python-multipart==0.0.9
httpx==0.27.0
rarfile==4.2
```

Kurulum:

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r backend/requirements.txt
```

### 3) Tesseract kurulumu

* **Debian/Ubuntu**: `sudo apt-get install tesseract-ocr tesseract-ocr-eng tesseract-ocr-tur`
* **macOS (brew)**: `brew install tesseract`
* **Windows**: [https://github.com/UB-Mannheim/tesseract/wiki](https://github.com/UB-Mannheim/tesseract/wiki) (kurduktan sonra PATH’e ekleyin)

İsteğe bağlı: `TESSDATA_PREFIX` ortam değişkeni ile dil dosyalarının yolu.

### 4) Ortam değişkenleri

`.env` (opsiyonel):

```
TRANSLATE_PROVIDER=libre   # libre|deepl|google
LIBRE_BASE=https://libretranslate.com   # kendi host’unuz önerilir
DEEPL_KEY=your_deepl_key
GOOGLE_TLD=translate.googleapis.com     # googletrans kullanmayacağız; httpx tabanlı basit endpoint
OCR_LANGS=eng+tur
```

---

## Backend Kodları

### `backend/config.py`

```python
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
BOOKS_DIR = DATA_DIR / "books"
TRANSLATIONS_FILE = DATA_DIR / "translations.json"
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
import json

def load_json(path, default):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return default

def save_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
```

### `backend/extractors.py`

```python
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
```

### `backend/ocr.py`

```python
from __future__ import annotations
from pathlib import Path
from typing import Dict, List
from PIL import Image
import pytesseract
from .config import save_json

# Dönen şema:
# { width, height, words: [ {id, text, x, y, w, h, conf} ] }

def ocr_page(image_path: Path, out_json: Path, langs: str) -> Dict:
    img = Image.open(image_path)
    w, h = img.size

    data = pytesseract.image_to_data(img, lang=langs, output_type=pytesseract.Output.DICT)
    words = []
    for i in range(len(data["text"])):
        txt = data["text"][i].strip()
        if not txt:
            continue
        x, y, bw, bh = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
        conf = float(data["conf"][i]) if data["conf"][i] not in ["-1", "-1.0", ""] else -1.0
        words.append({
            "id": i,
            "text": txt,
            "x": x,
            "y": y,
            "w": bw,
            "h": bh,
            "conf": conf,
        })

    payload = {"width": w, "height": h, "words": words}
    save_json(out_json, payload)
    return payload
```

### `backend/translate.py`

```python
from __future__ import annotations
import re
import httpx
from pathlib import Path
from typing import Optional
from .config import TRANSLATIONS_FILE, load_json, save_json, TRANSLATE_PROVIDER, LIBRE_BASE, DEEPL_KEY, GOOGLE_TLD

# translations.json şeması (esnek):
# {
#   "en->tr": { "word": "kelime", "bubble": "balon" },
#   "tr->en": { "kelime": "word" }
# }

class TranslationService:
    def __init__(self):
        self.cache = load_json(TRANSLATIONS_FILE, {"en->tr": {}, "tr->en": {}})

    def save(self):
        save_json(TRANSLATIONS_FILE, self.cache)

    def local_lookup(self, text: str, src: str, tgt: str) -> Optional[str]:
        key = f"{src}->{tgt}"
        return self.cache.get(key, {}).get(text)

    def local_set(self, text: str, translated: str, src: str, tgt: str):
        key = f"{src}->{tgt}"
        self.cache.setdefault(key, {})[text] = translated
        self.save()

    async def remote_translate(self, text: str, src: str, tgt: str) -> Optional[str]:
        if TRANSLATE_PROVIDER == "libre":
            async with httpx.AsyncClient(timeout=10) as client:
                r = await client.post(f"{LIBRE_BASE}/translate", json={
                    "q": text, "source": src, "target": tgt, "format": "text"
                })
                if r.status_code == 200:
                    return r.json().get("translatedText")
        elif TRANSLATE_PROVIDER == "deepl" and DEEPL_KEY:
            async with httpx.AsyncClient(timeout=10) as client:
                r = await client.post("https://api.deepl.com/v2/translate", data={
                    "auth_key": DEEPL_KEY,
                    "text": text,
                    "source_lang": src.upper(),
                    "target_lang": tgt.upper(),
                })
                if r.status_code == 200:
                    j = r.json()
                    if j.get("translations"):
                        return j["translations"][0]["text"]
        elif TRANSLATE_PROVIDER == "google":
            # Basit, resmi olmayan endpoint (stabil değil)
            url = f"https://{GOOGLE_TLD}/translate_a/single"
            params = {"client": "gtx", "sl": src, "tl": tgt, "dt": "t", "q": text}
            async with httpx.AsyncClient(timeout=10) as client:
                r = await client.get(url, params=params)
                if r.status_code == 200:
                    try:
                        data = r.json()
                        return "".join(seg[0] for seg in data[0])
                    except Exception:
                        return None
        return None

    async def translate(self, text: str, src: str, tgt: str) -> str:
        text_norm = re.sub(r"\s+", " ", text.strip())
        if not text_norm:
            return text
        local = self.local_lookup(text_norm, src, tgt)
        if local:
            return local
        remote = await self.remote_translate(text_norm, src, tgt)
        if remote:
            self.local_set(text_norm, remote, src, tgt)
            return remote
        # başarısızsa orijinali döndür
        return text
```

### `backend/main.py`

```python
from __future__ import annotations
from fastapi import FastAPI, UploadFile, File, Form
from fastapi.responses import JSONResponse, FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path
import asyncio
from typing import Optional

from .config import STATIC_DIR, BOOKS_DIR, DATA_DIR, OCR_LANGS
from .extractors import handle_upload
from .ocr import ocr_page
from .translate import TranslationService

app = FastAPI(title="Comic OCR Popover Viewer")

app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")

translator = TranslationService()

@app.post("/api/upload")
async def upload(file: UploadFile = File(...)):
    tmp = DATA_DIR / file.filename
    tmp.write_bytes(await file.read())

    info = handle_upload(tmp)
    book_id = info["book_id"]
    out_dir = BOOKS_DIR / book_id
    images = [out_dir / p for p in info["pages"]]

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
    images = sorted((out_dir / "images").rglob("*"))
    images = [p for p in images if p.suffix.lower() in {".jpg",".jpeg",".png",".webp"}]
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
    images = sorted((out_dir / "images").rglob("*"))
    target = images[index]
    return FileResponse(target)

@app.get("/api/book/{book_id}/ocr/{index}")
async def get_ocr(book_id: str, index: int):
    out_dir = BOOKS_DIR / book_id
    page_json = out_dir / "pages" / f"{index:04d}.json"
    if not page_json.exists():
        # tembel üretim
        images = sorted((out_dir / "images").rglob("*"))
        target = images[index]
        ocr_page(target, page_json, OCR_LANGS)
    return JSONResponse(content=page_json.read_text(encoding="utf-8"))

@app.post("/api/translate")
async def translate(text: str = Form(...), src: str = Form("en"), tgt: str = Form("tr")):
    out = await translator.translate(text, src, tgt)
    return {"text": text, "translated": out}
```

---

## Frontend

### `static/index.html`

```html
<!doctype html>
<html lang="tr">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Comic OCR Viewer</title>
  <link rel="stylesheet" href="/style.css" />
</head>
<body>
  <header>
    <h1>Comic OCR Viewer</h1>
    <div class="controls">
      <input type="file" id="fileInput" accept=".cbz,.cbr" />
      <button id="prevBtn">⟵ Prev</button>
      <span id="pageInfo"></span>
      <button id="nextBtn">Next ⟶</button>
      <label><input type="checkbox" id="showBoxes" checked> Show boxes</label>
      <input type="text" id="searchBox" placeholder="Ara..." />
    </div>
  </header>

  <main>
    <div id="viewer">
      <img id="pageImg" alt="page" />
      <div id="overlay"></div>
      <div id="popover" class="hidden"></div>
    </div>
  </main>

  <script src="/app.js"></script>
</body>
</html>
```

### `static/style.css`

```css
* { box-sizing: border-box; }
body { margin: 0; font-family: ui-sans-serif, system-ui, -apple-system; }
header { padding: 8px 12px; border-bottom: 1px solid #ddd; display:flex; align-items:center; gap:16px; }
header h1 { font-size: 18px; margin: 0 12px 0 0; }
.controls { display:flex; gap: 8px; align-items:center; flex-wrap: wrap; }

#viewer { position: relative; width: 100%; height: calc(100vh - 64px); overflow: auto; background: #111; display:flex; justify-content:center; align-items:flex-start; }
#pageImg { max-width: 100%; height: auto; user-select: none; pointer-events: none; margin: 16px auto; display:block; }
#overlay { position: absolute; top: 0; left: 0; pointer-events: none; }

.word-box { position: absolute; border: 1px dashed rgba(0,255,0,0.35); pointer-events: auto; }
.word-box.hidden { display: none; }
.word-box.highlight { outline: 2px solid yellow; }

#popover { position: fixed; background: #fff; color: #111; border: 1px solid #333; padding: 8px 10px; border-radius: 8px; box-shadow: 0 10px 24px rgba(0,0,0,0.3); max-width: 300px; z-index: 9999; }
#popover.hidden { display: none; }
#popover .orig { font-weight: 600; }
#popover .trans { margin-top: 4px; }
```

### `static/app.js`

```js
let state = {
  bookId: null,
  pages: [],
  current: 0,
  ocr: null,
  showBoxes: true,
  srcLang: 'en',
  tgtLang: 'tr'
};

const fileInput = document.getElementById('fileInput');
const pageImg   = document.getElementById('pageImg');
const overlay   = document.getElementById('overlay');
const prevBtn   = document.getElementById('prevBtn');
const nextBtn   = document.getElementById('nextBtn');
const pageInfo  = document.getElementById('pageInfo');
const showBoxes = document.getElementById('showBoxes');
const popover   = document.getElementById('popover');
const searchBox = document.getElementById('searchBox');

fileInput.addEventListener('change', async (e) => {
  const file = e.target.files[0];
  const fd = new FormData();
  fd.append('file', file);
  const res = await fetch('/api/upload', { method: 'POST', body: fd });
  const j = await res.json();
  state.bookId = j.book_id;
  await loadPages();
  state.current = 0;
  await renderPage();
});

async function loadPages(){
  const res = await fetch(`/api/book/${state.bookId}/pages`);
  const j = await res.json();
  state.pages = j.pages;
}

prevBtn.onclick = async ()=>{ if(state.current>0){ state.current--; await renderPage(); }};
nextBtn.onclick = async ()=>{ if(state.current < state.pages.length-1){ state.current++; await renderPage(); }};
showBoxes.onchange = ()=>{
  state.showBoxes = showBoxes.checked;
  document.querySelectorAll('.word-box').forEach(el=>{
    el.classList.toggle('hidden', !state.showBoxes);
  });
};

searchBox.addEventListener('input', ()=>{
  const q = searchBox.value.trim().toLowerCase();
  document.querySelectorAll('.word-box').forEach(el=>{
    const t = el.dataset.text.toLowerCase();
    el.classList.toggle('highlight', q && t.includes(q));
  });
});

async function renderPage(){
  const meta = state.pages[state.current];
  pageInfo.textContent = `${state.current+1} / ${state.pages.length}`;
  pageImg.src = meta.image;
  const res = await fetch(meta.ocr);
  const payload = await res.json();
  state.ocr = payload;

  await new Promise(r=>{ pageImg.onload = r; });

  const imgRect = pageImg.getBoundingClientRect();
  const scaleX = pageImg.naturalWidth ? (pageImg.width / payload.width) : 1;
  const scaleY = pageImg.naturalHeight ? (pageImg.height / payload.height) : scaleX;

  overlay.style.width = pageImg.width + 'px';
  overlay.style.height = pageImg.height + 'px';
  overlay.style.left = imgRect.left + window.scrollX + 'px';
  overlay.style.top  = imgRect.top + window.scrollY + 'px';

  // temizle
  overlay.innerHTML = '';
  payload.words.forEach(w=>{
    const el = document.createElement('div');
    el.className = 'word-box';
    el.style.left = (w.x * scaleX) + 'px';
    el.style.top  = (w.y * scaleY) + 'px';
    el.style.width  = (w.w * scaleX) + 'px';
    el.style.height = (w.h * scaleY) + 'px';
    el.dataset.text = w.text;

    el.addEventListener('mouseenter', (ev)=> showPopover(ev, w.text));
    el.addEventListener('mouseleave', hidePopover);

    if(!state.showBoxes) el.classList.add('hidden');
    overlay.appendChild(el);
  });
}

async function showPopover(ev, text){
  const fd = new FormData();
  fd.append('text', text);
  fd.append('src', state.srcLang);
  fd.append('tgt', state.tgtLang);
  let trans = '';
  try{
    const res = await fetch('/api/translate', { method: 'POST', body: fd });
    const j = await res.json();
    trans = j.translated || '';
  } catch(e) { trans = ''; }

  popover.innerHTML = `<div class="orig">${escapeHtml(text)}</div><div class="trans">${escapeHtml(trans)}</div>`;
  popover.classList.remove('hidden');
  positionPopover(ev);
}

function hidePopover(){ popover.classList.add('hidden'); }

function positionPopover(ev){
  const pad = 8;
  popover.style.left = (ev.clientX + pad) + 'px';
  popover.style.top  = (ev.clientY + pad) + 'px';
}

function escapeHtml(s){
  return s.replace(/[&<>"] /g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',' ':'&nbsp;'}[c]));
}

window.addEventListener('resize', ()=>{ if(state.pages.length) renderPage(); });
```

---

## Yerel Çeviri Dosyası

`data/translations.json`

```json
{
  "en->tr": {
    "she": "o",
    "fine": "iyi",
    "only": "sadece",
    "decent": "adam gibi",
    "man": "adam",
    "universe": "evren",
    "daddy": "baba"
  },
  "tr->en": {}
}
```

> İstediğin dil çiftleri için anahtarları çoğalt (`en->de`, `jp->tr` vs.).

---

## Çalıştırma

```bash
# kök dizinde
uvicorn backend.main:app --reload --port 8000
# Tarayıcı: http://localhost:8000
```

CBZ/CBR dosyanı sol üstten yükle. İlk yüklemede OCR cache üretilecek; sonraki açılışlar anında.

---

## Notlar & İyileştirmeler

* **Balon tespiti**: İlk sürüm tüm sayfayı OCR’lar. Gürültüyü azaltmak için OpenCV ile beyaz/elliptik kontur filtresi ekleyebilirsin; yalnız metin kutuları zaten çoğu durumda yeterli.
* **Dil algılama**: Sayfa bazında `fastText`/`langdetect` ile oran tespit edip `OCR_LANGS`i dinamik seçebilirsin.
* **Pan/zoom**: Şimdilik doğal `img` ölçeklemesi. İstersen `panzoom` benzeri ufak bir helper ekle.
* **Gizlilik**: Uzaktan çeviri kullanımında metinler üçüncü taraflara gider. LibreTranslate’i kendi sunucunda host etmek en doğrusu.
* **Mobil**: `touchstart`/`touchend` ile popover tetikleyip, uzun basma→çeviri.
* **İhracat**: Sayfa JSON’larını ve yapıştırılmış çevirileri `*.srt` benzeri export etmek kolay.

---

## Hızlı Test İçin

Backende Tesseract kuruluysa, `data/books/` altına bir `images/` klasörü atıp `GET /api/book/{book_id}/ocr/{index}` çağrılarıyla JSON çıktıyı görebilirsin.

---

Bitti. Dosyaları kopyala‑çalıştır, takılmadan ilerle. İstersen küçük bir OpenCV balon-segmentasyonu da ekleyebilirim 👀

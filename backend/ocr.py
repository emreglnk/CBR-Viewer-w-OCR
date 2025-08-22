from __future__ import annotations
from pathlib import Path
from typing import Dict, Tuple
import os
from PIL import Image
import pytesseract
from .config import save_json
import io

# OpenCV/Numpy (opsiyonel)
try:
    import cv2  # type: ignore
    import numpy as np  # type: ignore
    _CV_OK = True
except Exception:
    _CV_OK = False

# Dönen şema:
# { width, height, words: [ {id, text, x, y, w, h, conf} ] }

def _run_tesseract(img: Image.Image, langs: str) -> Tuple[Dict, float]:
    """Run Tesseract and return payload + score (sum of confidences)."""
    data = pytesseract.image_to_data(img, lang=langs, output_type=pytesseract.Output.DICT, config="--oem 3 --psm 6")
    w, h = img.size
    words = []
    conf_sum = 0.0
    for i in range(len(data["text"])):
        txt = (data["text"][i] or "").strip()
        if not txt:
            continue
        try:
            conf_val = float(data["conf"][i]) if data["conf"][i] not in ["-1", "-1.0", ""] else -1.0
        except Exception:
            conf_val = -1.0
        x, y = int(data["left"][i]), int(data["top"][i])
        bw, bh = int(data["width"][i]), int(data["height"][i])
        words.append({
            "id": i,
            "text": txt,
            "x": x,
            "y": y,
            "w": bw,
            "h": bh,
            "conf": conf_val,
        })
        if conf_val > 0:
            conf_sum += conf_val
    return {"width": w, "height": h, "words": words}, conf_sum


def _preprocess_invert_adapt(img: Image.Image) -> Image.Image:
    """Preprocess for light-on-dark: grayscale + CLAHE + adaptive threshold (inverse).
    Returns a PIL Image with black text on white background.
    """
    if not _CV_OK:
        return img
    arr = np.array(img.convert("RGB"))
    gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
    # Contrast Limited Adaptive Histogram Equalization
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    eq = clahe.apply(gray)
    # Gentle denoise
    den = cv2.bilateralFilter(eq, d=5, sigmaColor=50, sigmaSpace=50)
    # Adaptive threshold, then invert to get black text on white
    thr = cv2.adaptiveThreshold(den, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 31, 15)
    # Optional small opening to remove noise
    kernel = np.ones((1, 1), np.uint8)
    thr = cv2.morphologyEx(thr, cv2.MORPH_OPEN, kernel)
    return Image.fromarray(thr)


def ocr_page(image_path: Path, out_json: Path, langs: str) -> Dict:
    # Opsiyonel: Tesseract yolu (Windows için yararlı)
    tess_cmd = os.getenv("TESSERACT_CMD")
    if tess_cmd:
        pytesseract.pytesseract.tesseract_cmd = tess_cmd

    img_orig = Image.open(image_path).convert("RGB")

    # Pass 1: original
    payload1, score1 = _run_tesseract(img_orig, langs)

    # Pass 2: light-on-dark preprocessing
    img_inv = _preprocess_invert_adapt(img_orig)
    payload2, score2 = _run_tesseract(img_inv, langs)

    # Choose the better by more words, then total confidence
    def _metric(p, s):
        return (len(p["words"]), s)

    chosen = (payload1, score1)
    if _metric(payload2, score2) > _metric(payload1, score1):
        chosen = (payload2, score2)

    payload = chosen[0]
    payload["source"] = Path(image_path).name
    save_json(out_json, payload)
    return payload

# Comic OCR Popover Viewer — Starter Kit

Bu repo, CBZ/CBR çizgi roman arşivlerini yükleyip sayfaları görüntüleyen; arka planda Tesseract ile kelime seviyesinde OCR yapan ve kelime üzerine gelince popover içinde çeviri gösteren basit bir başlangıç projesidir.

## Kurulum

1) Python 3.10+ kurulu olmalı.
2) (Windows) Tesseract kurun: https://github.com/UB-Mannheim/tesseract/wiki ve PATH'e ekleyin. `eng` ve `tur` dil verilerini eklemeyi unutmayın.

### Sanal ortam ve bağımlılıklar

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r backend/requirements.txt
```

## Çalıştırma

```powershell
uvicorn backend.main:app --reload --port 8000
# Tarayıcı: http://localhost:8000
```

CBZ/CBR dosyanızı yükleyin. İlk sefer OCR önbelleği oluşturulur; sonraki açılışlar hızlıdır.

## Ortam Değişkenleri (.env – opsiyonel)

- TRANSLATE_PROVIDER: libre | deepl | google (varsayılan: libre)
- LIBRE_BASE: https://libretranslate.com
- DEEPL_KEY: (gerekiyorsa)
- GOOGLE_TLD: translate.googleapis.com
- OCR_LANGS: eng+tur

### Tesseract yolu (Windows)

Tesseract PATH'te değilse, uygulama çalışırken kullanılacak ikiliyi belirtmek için `TESSERACT_CMD` ortam değişkenini ayarlayabilirsiniz.

PowerShell (geçici):

```powershell
$env:TESSERACT_CMD = 'C:\\Program Files\\Tesseract-OCR\\tesseract.exe'
```

Kalıcı kullanıcı değişkeni (örnek):

```powershell
[Environment]::SetEnvironmentVariable('TESSERACT_CMD','C:\\Program Files\\Tesseract-OCR\\tesseract.exe','User')
```

## Notlar
- CBR desteği için sisteminizde unrar/bsdtar olmalıdır (rarfile).
- LibreTranslate kullanıyorsanız kendi host'unuzu kullanmanız önerilir.

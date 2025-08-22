from __future__ import annotations
import re
import httpx
from pathlib import Path
from typing import Optional, Dict
from .config import TRANSLATIONS_FILE, TR_EN_FILE, load_json, save_json, TRANSLATE_PROVIDER, LIBRE_BASE, DEEPL_KEY, GOOGLE_TLD

# translations.json şeması (esnek):
# {
#   "en->tr": { "word": "kelime", "bubble": "balon" },
#   "tr->en": { "kelime": "word" }
# }

class TranslationService:
    def __init__(self):
        self.cache = load_json(TRANSLATIONS_FILE, {"en->tr": {}, "tr->en": {}})
        # Merge external dictionary if present
        try:
            external = load_json(TR_EN_FILE, {})
            pairs = []
            if isinstance(external, list):
                # old format: [{"tr": "...", "en": "..."}, ...]
                for item in external:
                    tr = (item.get("tr") or "").strip()
                    en = (item.get("en") or "").strip()
                    if tr and en:
                        pairs.append((tr, en))
            elif isinstance(external, dict):
                # new format: {"tr": "en", ...}
                for tr, en in external.items():
                    tr_s = (str(tr) or "").strip()
                    en_s = (str(en) or "").strip()
                    if tr_s and en_s:
                        pairs.append((tr_s, en_s))
            # merge into bidirectional cache without overwriting existing
            for tr, en in pairs:
                tr_n = re.sub(r"\s+", " ", tr)
                en_n = re.sub(r"\s+", " ", en)
                self.cache.setdefault("tr->en", {}).setdefault(tr_n, en_n)
                self.cache.setdefault("en->tr", {}).setdefault(en_n, tr_n)
            if pairs:
                self.save()
        except Exception:
            # ignore merge errors silently
            pass

        # Build normalized indices for robust matching
        self._norm_cache: Dict[str, Dict[str, str]] = {}
        self._rebuild_norm_cache()

    # ---- Normalization helpers ----
    _punct_edges = re.compile(r"^[^\wÇĞİÖŞÜçğıöşü]+|[^\wÇĞİÖŞÜçğıöşü]+$")
    _smart = str.maketrans({
        "\u2018": "'", "\u2019": "'",  # ‘ ’ → '
        "\u201C": '"', "\u201D": '"',   # “ ” → "
    })

    @classmethod
    def _strip_edges(cls, s: str) -> str:
        return cls._punct_edges.sub("", s)

    @staticmethod
    def _lc(s: str) -> str:
        return s.casefold()

    @classmethod
    def _normalize(cls, s: str) -> str:
        s = s.translate(cls._smart)
        return cls._strip_edges(cls._lc(re.sub(r"\s+", " ", s.strip())))

    @classmethod
    def _normalize_en_inner(cls, s: str) -> str:
        # strip possessive 's at end, remove remaining apostrophes inside
        s = re.sub(r"(’|'|\u2019)s$", "", s)
        s = s.replace("’", "'")
        s = s.replace("'", "")
        return s

    @classmethod
    def _normalize_by_lang(cls, s: str, lang: str) -> str:
        base = cls._normalize(s)
        if lang == "en":
            base = cls._normalize_en_inner(base)
        return base

    @staticmethod
    def _singularize_en(w: str) -> str:
        # very simple rules
        if len(w) > 3 and w.endswith("ies"):
            return w[:-3] + "y"  # parties -> party
        if len(w) > 2 and w.endswith("es"):
            return w[:-2]  # boxes -> box, wishes -> wish
        if len(w) > 1 and w.endswith("s"):
            return w[:-1]  # cats -> cat
        return w

    _irregular_en = {
        "went": "go", "gone": "go", "did": "do", "done": "do",
        "was": "be", "were": "be", "been": "be",
        "saw": "see", "seen": "see", "thought": "think",
        "bought": "buy", "brought": "bring", "found": "find",
        "told": "tell", "said": "say", "made": "make",
        "had": "have", "got": "get", "taken": "take", "took": "take",
        "came": "come", "known": "know", "knew": "know",
        "wrote": "write", "written": "write", "ran": "run",
        "ate": "eat", "eaten": "eat", "gave": "give",
        "kept": "keep", "left": "leave", "felt": "feel",
        "put": "put", "set": "set", "let": "let",
        "began": "begin", "begun": "begin", "became": "become",
        "held": "hold", "met": "meet", "paid": "pay",
        "read": "read", "spoke": "speak", "spoken": "speak",
        "stood": "stand", "understood": "understand", "won": "win",
        "slept": "sleep", "heard": "hear", "hearing": "hear",
    }

    @classmethod
    def _lemmatize_en_basic(cls, w: str) -> str:
        if not w:
            return w
        if w in cls._irregular_en:
            return cls._irregular_en[w]
        # -ing
        if len(w) > 4 and w.endswith("ing"):
            return w[:-3]
        # -ied -> y
        if len(w) > 4 and w.endswith("ied"):
            return w[:-3] + "y"
        # -ed
        if len(w) > 3 and w.endswith("ed"):
            return w[:-2]
        return w

    _contractions_en = {
        "i'm": "i am", "you're": "you are", "we're": "we are", "they're": "they are",
        "he's": "he is", "she's": "she is", "it's": "it is", "that's": "that is",
        "there's": "there is", "what's": "what is", "who's": "who is",
        "can't": "cannot", "won't": "will not", "don't": "do not", "doesn't": "does not",
        "didn't": "did not", "isn't": "is not", "aren't": "are not", "weren't": "were not",
        "hasn't": "has not", "haven't": "have not", "hadn't": "had not",
        "i've": "i have", "you've": "you have", "we've": "we have", "they've": "they have",
        "i'll": "i will", "you'll": "you will", "we'll": "we will", "they'll": "they will",
        "i'd": "i would", "you'd": "you would", "we'd": "we would", "they'd": "they would",
    }

    @classmethod
    def _expand_contractions_en(cls, s: str) -> list[str]:
        # keep apostrophes for lookup; only unify quotes and lower
        s_norm = s.translate(cls._smart).strip().casefold()
        rep = cls._contractions_en.get(s_norm)
        return [rep] if rep else []

    @staticmethod
    def _desuffix_tr_plural(w: str) -> str:
        # handle common plural suffixes
        for suf in ("ları", "leri", "lar", "ler"):
            if len(w) > len(suf) + 1 and w.endswith(suf):
                return w[: -len(suf)]
        return w

    def _rebuild_norm_cache(self):
        self._norm_cache.clear()
        for key in ("en->tr", "tr->en"):
            base = self.cache.get(key, {})
            norm_map: Dict[str, str] = {}
            for k, v in base.items():
                src = key.split("->", 1)[0]
                nk = self._normalize_by_lang(k, src)
                if nk:
                    norm_map.setdefault(nk, v)
            self._norm_cache[key] = norm_map

    def save(self):
        save_json(TRANSLATIONS_FILE, self.cache)

    def local_lookup(self, text: str, src: str, tgt: str) -> Optional[str]:
        key = f"{src}->{tgt}"
        # 1) direct match
        direct = self.cache.get(key, {}).get(text)
        if direct:
            return direct
        # 2) normalized variants
        cand = []
        norm = self._normalize_by_lang(text, src)
        if norm and norm != text:
            cand.append(norm)
        lower = text.casefold()
        if lower != text:
            cand.append(lower)

        # single-token heuristics
        if " " not in norm:
            if src == "en":
                cand.append(self._singularize_en(norm))
                cand.append(self._lemmatize_en_basic(norm))
            elif src == "tr":
                cand.append(self._desuffix_tr_plural(norm))

        # contractions (EN) may expand to a phrase
        if src == "en":
            expanded = self._expand_contractions_en(text)
            cand.extend(expanded)
            # Per-token fallback: prefer 'not' if present
            for phrase in expanded:
                tokens = phrase.split()
                # stable order: 'not' first if present, else left-to-right
                tokens = sorted(range(len(tokens)), key=lambda i: 0 if tokens[i] == 'not' else 1)
                for idx in tokens:
                    tok = tokens[idx] if isinstance(tokens[idx], str) else phrase.split()[tokens[idx]]
                    tnorm = self._normalize_by_lang(tok, 'en')
                    sub = [tnorm]
                    if ' ' not in tnorm:
                        sub.append(self._singularize_en(tnorm))
                        sub.append(self._lemmatize_en_basic(tnorm))
                    for s in sub:
                        hit = nmap.get(s)
                        if hit:
                            return hit

        nmap = self._norm_cache.get(key, {})
        for c in cand:
            hit = nmap.get(c)
            if hit:
                return hit
        return None

    def local_set(self, text: str, translated: str, src: str, tgt: str):
        key = f"{src}->{tgt}"
        self.cache.setdefault(key, {})[text] = translated
        # also index normalized variant in memory
        nk = self._normalize(text)
        if nk:
            self._norm_cache.setdefault(key, {})[nk] = translated
        # persist helpful variant keys (do not overwrite existing)
        variants = set()
        # language-aware normalized
        nlang = self._normalize_by_lang(text, src)
        if nlang:
            variants.add(nlang)
        # lemma/singularization
        if ' ' not in nlang:
            if src == 'en':
                variants.add(self._singularize_en(nlang))
                variants.add(self._lemmatize_en_basic(nlang))
            elif src == 'tr':
                variants.add(self._desuffix_tr_plural(nlang))
        # contractions expand (EN)
        if src == 'en':
            for phrase in self._expand_contractions_en(text):
                variants.add(phrase)
        base_map = self.cache.setdefault(key, {})
        for v in variants:
            if v and v not in base_map:
                base_map[v] = translated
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

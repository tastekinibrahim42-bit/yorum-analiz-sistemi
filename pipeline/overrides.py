"""Yöneticinin elle yaptığı işletme düzeltmeleri. Kaynak yeniden okunduğunda kaybolmaması için veritabanında değil
`data/metadata/overrides.json` dosyasında tutulur ve dışa aktarmada (pipeline.export) satıra uygulanır.
Biçim: {"<yokla_id>": {"fields": {alan: değer}, "edited_at": ISO-UTC}}. Yalnız standart kütüphane kullanır.
"""
import json
import re
from datetime import datetime, timezone

from . import common
from .categories import LABELS

FIELDS = {"name": 200, "address": 300, "phone": 60, "website": 300, "opening_hours": 300, "category": 40}
_CTRL = re.compile(r"[\x00-\x1f\x7f]")
_URL = re.compile(r"^https?://[^\s<>\"']+$")


def _path():
    return common.DATA_DIR / "metadata" / "overrides.json"


def load():
    p = _path()
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def clean(fields):
    """Alanları doğrular. Boş dize/None = 'bu alanı temizle' (None). Hatalı alan ValueError üretir."""
    if not isinstance(fields, dict) or not fields:
        raise ValueError("alan verilmedi")
    out = {}
    for k, v in fields.items():
        if k not in FIELDS:
            raise ValueError(f"izin verilmeyen alan: {k}")
        if v is None or (isinstance(v, str) and not v.strip()):
            if k in ("name", "category"):
                raise ValueError(f"{k} boş olamaz")
            out[k] = None
            continue
        if not isinstance(v, str):
            raise ValueError(f"{k} metin olmalı")
        v = v.strip()
        if len(v) > FIELDS[k] or _CTRL.search(v):
            raise ValueError(f"{k} çok uzun ya da geçersiz karakter içeriyor")
        if k == "website" and not _URL.match(v):
            raise ValueError("website http(s) adresi olmalı")
        if k == "category" and v not in LABELS:
            raise ValueError("bilinmeyen kategori")
        out[k] = v
    return out


def get_override(yokla_id):
    return load().get(yokla_id)


def set_override(yokla_id, fields):
    """Düzeltmeyi kaydeder (önceki düzeltmeyle birleşir) ve kaydı döndürür. Yayına `pipeline.export` ile girer."""
    if not isinstance(yokla_id, str) or not re.match(r"^[A-Za-z0-9_.:-]{1,120}$", yokla_id):
        raise ValueError("geçersiz kimlik")
    new = clean(fields)
    data = load()
    rec = data.get(yokla_id) or {"fields": {}}
    rec["fields"].update(new)
    rec["edited_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    data[yokla_id] = rec
    p = _path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    tmp.replace(p)
    return rec

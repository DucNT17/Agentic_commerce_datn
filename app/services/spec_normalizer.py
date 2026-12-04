"""Canonical specification normalizer across Tiki, Lazada, and eBay.

Normalizes heterogeneous Vietnamese/English specification keys into a unified
set of canonical fields (cpu, gpu, ram, storage, display, battery, camera,
weight, os) while also extracting missing specs from product titles when
marketplace metadata is sparse (e.g. Lazada listings).
"""

import re
from typing import Any, Dict, Optional

CANONICAL_KEY_ALIASES: Dict[str, tuple[str, ...]] = {
    "cpu": ("cpu", "chip", "chipset", "processor", "vi xử lý", "vi_xu_ly", "bộ xử lý", "bo_xu_ly"),
    "gpu": ("gpu", "card đồ họa", "card_do_hoa", "graphics", "chip đồ họa", "vga"),
    "ram": ("ram", "dung lượng ram", "dung_luong_ram", "memory", "ram_size"),
    "storage": ("storage", "rom", "bộ nhớ trong", "bo_nho_trong", "ổ cứng", "o_cung", "ssd", "hdd", "storage_capacity"),
    "display": ("display", "màn hình", "man_hinh", "screen", "screen_size", "kích thước màn hình", "panel"),
    "battery": ("battery", "pin", "dung lượng pin", "dung_luong_pin", "thời lượng pin"),
    "camera": ("camera", "camera sau", "camera_sau", "main_camera", "rear_camera", "camera_resolution"),
    "weight": ("weight", "trọng lượng", "trong_luong", "khối lượng", "khoi_luong"),
    "os": ("os", "hệ điều hành", "he_dieu_hanh", "operating_system"),
}

BRAND_PATTERNS: Dict[str, tuple[str, ...]] = {
    "Apple": ("apple", "iphone", "ipad", "macbook"),
    "Samsung": ("samsung", "galaxy", "ss."),
    "Xiaomi": ("xiaomi", "redmi", "poco", "xia0.mi"),
    "Oppo": ("oppo", "opp0", "reno", "find n"),
    "Vivo": ("vivo", "iqoo"),
    "Realme": ("realme",),
    "Asus": ("asus", "rog", "zenbook", "vivobook", "tuf"),
    "Dell": ("dell", "xps", "inspiron", "latitude", "alienware"),
    "Lenovo": ("lenovo", "thinkpad", "ideapad", "legion", "yoga"),
    "HP": ("hp ", "pavilion", "envy", "spectre", "victus", "elitebook", "probook"),
    "Acer": ("acer", "nitro", "predator", "swift", "aspire"),
    "MSI": ("msi", "katana", "stealth", "cyborg"),
}

_RAM_ROM_PAIR_RE = re.compile(r"\b(\d{1,2})\s*GB\s*[/+]\s*(\d{2,4})\s*(GB|TB)\b", re.IGNORECASE)
_RAM_ONLY_RE = re.compile(r"\b(?:ram\s*)?(\d{1,2})\s*GB(?:\s*ram)?\b", re.IGNORECASE)
_STORAGE_ONLY_RE = re.compile(r"\b(\d{3,4}\s*GB|\d+\s*TB)(?:\s*(?:ssd|nvme|rom))?\b", re.IGNORECASE)
_BATTERY_RE = re.compile(r"\b(\d{4,5}\s*mAh|\d{2,3}\s*Wh)\b", re.IGNORECASE)
_SCREEN_RE = re.compile(r"\b(\d{1,2}(?:\.\d{1,2})?\s*inch)\b", re.IGNORECASE)
_GPU_RE = re.compile(r"\b((?:RTX|GTX|RX)\s*\d{3,4}(?:\s*(?:Ti|Super))?)\b", re.IGNORECASE)


def infer_brand_from_name(name: str) -> Optional[str]:
    """Infer standardized brand name from a product title."""
    lowered = (name or "").lower()
    for brand, tokens in BRAND_PATTERNS.items():
        if any(tok in lowered for tok in tokens):
            return brand
    return None


def sanitize_image_url(image_url: Optional[str]) -> Optional[str]:
    """Strip bloated inline data-URI placeholders from scraped CSVs."""
    if not image_url:
        return None
    cleaned = image_url.strip()
    if not cleaned or cleaned.lower().startswith("data:image/"):
        return None
    if cleaned.startswith(("http://", "https://")):
        return cleaned
    return None


def normalize_specifications(
    raw_specs: Optional[Dict[str, Any]],
    product_name: str = "",
) -> Dict[str, Any]:
    """Merge canonical keys (cpu, gpu, ram, storage, display, battery, camera, weight, os)
    into a normalized spec dictionary without discarding original attributes.
    """
    specs: Dict[str, Any] = dict(raw_specs) if isinstance(raw_specs, dict) else {}
    lowered_items = {str(k).strip().lower(): v for k, v in specs.items() if v is not None and str(v).strip()}

    canonical: Dict[str, str] = {}
    for canonical_key, aliases in CANONICAL_KEY_ALIASES.items():
        for raw_key, raw_val in lowered_items.items():
            if raw_key == canonical_key or any(alias in raw_key for alias in aliases):
                canonical[canonical_key] = str(raw_val).strip()
                break

    # Extract missing specs from product title (especially useful for Lazada/eBay)
    title = product_name or ""
    if title:
        pair_match = _RAM_ROM_PAIR_RE.search(title)
        if pair_match:
            canonical.setdefault("ram", f"{pair_match.group(1)}GB")
            canonical.setdefault("storage", f"{pair_match.group(2)}{pair_match.group(3).upper()}")
        else:
            if "ram" not in canonical:
                ram_m = _RAM_ONLY_RE.search(title)
                if ram_m:
                    canonical["ram"] = f"{ram_m.group(1)}GB"
            if "storage" not in canonical:
                st_m = _STORAGE_ONLY_RE.search(title)
                if st_m:
                    canonical["storage"] = st_m.group(1).replace(" ", "").upper()

        if "battery" not in canonical:
            bat_m = _BATTERY_RE.search(title)
            if bat_m:
                canonical["battery"] = bat_m.group(1).replace(" ", "")
        if "display" not in canonical:
            scr_m = _SCREEN_RE.search(title)
            if scr_m:
                canonical["display"] = scr_m.group(1)
        if "gpu" not in canonical:
            gpu_m = _GPU_RE.search(title)
            if gpu_m:
                canonical["gpu"] = gpu_m.group(1).upper()

    # Keep original specs plus canonical normalized fields
    merged = dict(specs)
    merged.update(canonical)
    return merged

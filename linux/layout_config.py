"""Persistent shared-coordinate layout for local and paired displays."""
import json
import os
import tempfile


def viewport(entries, width, height, padding=24):
    """Return (scale, offset_x, offset_y) for layout-to-canvas mapping."""
    if not entries or width <= padding * 2 or height <= padding * 2:
        return 1.0, padding, padding
    left = min(item["x"] for item in entries)
    top = min(item["y"] for item in entries)
    right = max(item["x"] + item["width"] for item in entries)
    bottom = max(item["y"] + item["height"] for item in entries)
    scale = min((width - padding * 2) / max(1, right - left),
                (height - padding * 2) / max(1, bottom - top))
    offset_x = (width - (right - left) * scale) / 2 - left * scale
    offset_y = (height - (bottom - top) * scale) / 2 - top * scale
    return scale, offset_x, offset_y


def snap_position(entries, index, x, y, distance):
    """Snap a dragged display to the nearest overlapping neighbour edge."""
    item = entries[index]
    candidates = []
    for i, other in enumerate(entries):
        if i == index:
            continue
        if y < other["y"] + other["height"] and other["y"] < y + item["height"]:
            for candidate in (other["x"] + other["width"], other["x"] - item["width"]):
                if abs(candidate - x) <= distance:
                    candidates.append((abs(candidate - x), candidate, y))
        if x < other["x"] + other["width"] and other["x"] < x + item["width"]:
            for candidate in (other["y"] + other["height"], other["y"] - item["height"]):
                if abs(candidate - y) <= distance:
                    candidates.append((abs(candidate - y), x, candidate))
    if candidates:
        _, x, y = min(candidates, key=lambda item: item[0])
    return max(-100000, min(100000, round(x))), max(-100000, min(100000, round(y)))


def validate(entries):
    if not isinstance(entries, list) or not 1 <= len(entries) <= 64:
        raise ValueError("Ekran listesi geçersiz")
    seen = set()
    for entry in entries:
        if not isinstance(entry, dict) or entry.get("device") not in ("linux", "windows"):
            raise ValueError("Ekran cihazı geçersiz")
        key = (entry["device"], entry.get("id"))
        if not isinstance(key[1], str) or not key[1] or len(key[1]) > 128 or key in seen:
            raise ValueError("Ekran kimliği geçersiz veya yinelenmiş")
        seen.add(key)
        for field in ("x", "y", "width", "height", "native_x", "native_y"):
            value = entry.get(field)
            if type(value) is not int or not -100000 <= value <= 100000:
                raise ValueError("Ekran koordinatı geçersiz")
        if entry["width"] <= 0 or entry["height"] <= 0:
            raise ValueError("Ekran boyutu geçersiz")
    for index, first in enumerate(entries):
        for second in entries[index + 1:]:
            if (first["x"] < second["x"] + second["width"] and
                second["x"] < first["x"] + first["width"] and
                first["y"] < second["y"] + second["height"] and
                second["y"] < first["y"] + first["height"]):
                raise ValueError("Ekranlar üst üste gelemez")
    return entries


def default_layout(local, remote):
    entries = []
    for screen in local:
        entries.append(dict(device="linux", id=screen["id"], x=screen["x"], y=screen["y"],
                            native_x=screen["x"], native_y=screen["y"],
                            width=screen["width"], height=screen["height"]))
    if not entries or not remote:
        raise ValueError("Yerel ve eşleştirilmiş ekranlar gerekli")
    shift_x = max(item["x"] + item["width"] for item in entries) - min(item["x"] for item in remote)
    shift_y = min(item["y"] for item in entries) - min(item["y"] for item in remote)
    for screen in remote:
        entries.append(dict(device="windows", id=screen["id"], x=screen["x"] + shift_x,
                            y=screen["y"] + shift_y, native_x=screen["x"], native_y=screen["y"],
                            width=screen["width"], height=screen["height"]))
    return validate(entries)


def save(path, entries):
    validate(entries)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix="layout-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as output:
            json.dump({"version": 1, "displays": entries}, output, ensure_ascii=False)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def load(path):
    with path.open(encoding="utf-8") as source:
        document = json.load(source)
    if not isinstance(document, dict) or document.get("version") != 1:
        raise ValueError("Ekran düzeni sürümü desteklenmiyor")
    return validate(document.get("displays"))


def load_or_default(path, local, remote):
    """Load saved layout or build and persist the default layout when missing."""
    try:
        return load(path)
    except FileNotFoundError:
        entries = default_layout(
            local() if callable(local) else local,
            remote() if callable(remote) else remote,
        )
        save(path, entries)
        return entries

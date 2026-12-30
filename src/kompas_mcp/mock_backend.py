"""Mock-бэкенд для разработки и автотестов без установленного КОМПАС-3D."""

from __future__ import annotations

import json
import math
import struct
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from kompas_mcp.backend_base import KompasBackend, SketchBuilder
from kompas_mcp.config import ServerConfig


def _write_minimal_png(path: Path, width: int = 320, height: int = 200) -> None:
    """Генерирует валидный PNG без сторонних библиотек (чистый stdlib)."""
    path.parent.mkdir(parents=True, exist_ok=True)

    def chunk(chunk_type: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)

    raw_rows = bytearray()
    for y in range(height):
        raw_rows.append(0)  # filter type 0
        for x in range(width):
            border = x < 4 or y < 4 or x >= width - 4 or y >= height - 4
            grid = (x % 32 == 0) or (y % 32 == 0)
            if border:
                raw_rows.extend((40, 120, 210))
            elif grid:
                raw_rows.extend((225, 232, 240))
            else:
                raw_rows.extend((245, 248, 252))

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows), level=6)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")
    path.write_bytes(png)


@dataclass
class _MockSketch:
    id: str
    name: str
    plane: str
    offset: float
    primitives: list[dict[str, Any]] = field(default_factory=list)
    closed: bool = False

    def bounds_2d(self) -> tuple[float, float, float, float]:
        xs: list[float] = []
        ys: list[float] = []
        for p in self.primitives:
            kind = p["kind"]
            if kind == "circle":
                xs.extend([p["cx"] - p["radius"], p["cx"] + p["radius"]])
                ys.extend([p["cy"] - p["radius"], p["cy"] + p["radius"]])
            elif kind == "rect":
                xs.extend([p["x"], p["x"] + p["width"]])
                ys.extend([p["y"], p["y"] + p["height"]])
            elif kind == "line":
                xs.extend([p["x1"], p["x2"]])
                ys.extend([p["y1"], p["y2"]])
        if not xs:
            return (0.0, 0.0, 0.0, 0.0)
        return (min(xs), max(xs), min(ys), max(ys))

    def area_approx(self) -> float:
        area = 0.0
        circles = [p for p in self.primitives if p["kind"] == "circle"]
        rects = [p for p in self.primitives if p["kind"] == "rect"]
        for r in rects:
            area += abs(r["width"] * r["height"])
        if circles:
            radii = sorted([abs(c["radius"]) for c in circles], reverse=True)
            # Если окружностей несколько, считаем внешнюю минус внутренние (кольцо/фланец)
            c_area = math.pi * (radii[0] ** 2)
            for inner_r in radii[1:]:
                c_area = max(0.0, c_area - math.pi * (inner_r ** 2))
            area += c_area
        return area


class _MockSketchBuilder(SketchBuilder):
    def __init__(self, sketch: _MockSketch) -> None:
        self._sketch = sketch

    def line(self, x1: float, y1: float, x2: float, y2: float, style: int = 1) -> "_MockSketchBuilder":
        self._sketch.primitives.append({"kind": "line", "x1": float(x1), "y1": float(y1), "x2": float(x2), "y2": float(y2), "style": style})
        return self

    def circle(self, cx: float, cy: float, radius: float, style: int = 1) -> "_MockSketchBuilder":
        if radius <= 0:
            raise ValueError("Радиус окружности должен быть > 0")
        self._sketch.primitives.append({"kind": "circle", "cx": float(cx), "cy": float(cy), "radius": float(radius), "style": style})
        return self

    def rect(self, x: float, y: float, width: float, height: float, style: int = 1) -> "_MockSketchBuilder":
        if width == 0 or height == 0:
            raise ValueError("Ширина и высота прямоугольника должны быть != 0")
        self._sketch.primitives.append({"kind": "rect", "x": float(x), "y": float(y), "width": float(width), "height": float(height), "style": style})
        return self

    def finish(self) -> _MockSketch:
        self._sketch.closed = True
        return self._sketch


class MockKompasBackend(KompasBackend):
    """Полноценная in-memory эмуляция КОМПАС-3D для тестов и оффлайн-разработки."""

    backend_name = "mock"

    def __init__(self, config: ServerConfig) -> None:
        super().__init__(config)
        self._doc: dict[str, Any] | None = None
        self._sketches: dict[str, _MockSketch] = {}
        self._features: list[dict[str, Any]] = []
        self._variables: dict[str, float] = {}
        self._errors: list[str] = []
        self._density_g_cm3: float = 7.85  # сталь по умолчанию

    def is_connected(self) -> bool:
        return True

    def _ensure_doc(self) -> dict[str, Any]:
        if self._doc is None:
            raise RuntimeError("Нет активного документа. Создайте деталь (k.new_part) или откройте файл.")
        return self._doc

    def _reset_doc(self, doc_type: str, name: str, path: str | None = None) -> dict[str, Any]:
        self._doc = {"type": doc_type, "name": name, "path": path, "dirty": True}
        self._sketches.clear()
        self._features.clear()
        self._variables.clear()
        self._errors.clear()
        return dict(self._doc)

    def new_part(self, name: str = "Деталь") -> dict[str, Any]:
        return self._reset_doc("part", name)

    def new_assembly(self, name: str = "Сборка") -> dict[str, Any]:
        return self._reset_doc("assembly", name)

    def new_drawing(self, name: str = "Чертёж") -> dict[str, Any]:
        return self._reset_doc("drawing", name)

    def open_document(self, path: str) -> dict[str, Any]:
        safe = self.config.resolve_safe_path(path, must_exist=True)
        ext = safe.suffix.lower()
        doc_type = {".m3d": "part", ".a3d": "assembly", ".cdw": "drawing", ".spw": "specification"}.get(ext, "unknown")
        return self._reset_doc(doc_type, safe.stem, str(safe))

    def sketch(self, plane: str = "XOY", offset: float = 0.0, name: str = "Эскиз") -> SketchBuilder:
        self._ensure_doc()
        sid = f"sk_{len(self._sketches) + 1}"
        sk = _MockSketch(id=sid, name=name, plane=plane.upper(), offset=float(offset))
        self._sketches[sid] = sk
        self._features.append({"id": sid, "type": "sketch", "name": name, "plane": sk.plane, "offset": sk.offset, "ok": True})
        return _MockSketchBuilder(sk)

    def extrude(self, sketch_handle: Any, depth: float, direction: str = "normal", name: str = "Выдавливание") -> dict[str, Any]:
        self._ensure_doc()
        if depth <= 0:
            raise ValueError("Глубина выдавливания должна быть > 0")
        if not isinstance(sketch_handle, _MockSketch):
            raise TypeError("Ожидался объект эскиза, возвращённый sk.finish()")
        feat = {
            "id": f"ext_{len(self._features) + 1}",
            "type": "extrude",
            "name": name,
            "sketch_id": sketch_handle.id,
            "depth": float(depth),
            "direction": direction,
            "ok": True,
        }
        self._features.append(feat)
        return feat

    def cut_extrude(self, sketch_handle: Any, depth: float, through: bool = False, name: str = "Вырезание") -> dict[str, Any]:
        self._ensure_doc()
        if not isinstance(sketch_handle, _MockSketch):
            raise TypeError("Ожидался объект эскиза, возвращённый sk.finish()")
        feat = {
            "id": f"cut_{len(self._features) + 1}",
            "type": "cut_extrude",
            "name": name,
            "sketch_id": sketch_handle.id,
            "depth": float(depth),
            "through": bool(through),
            "ok": True,
        }
        self._features.append(feat)
        return feat

    def fillet(self, radius: float, name: str = "Скругление") -> dict[str, Any]:
        self._ensure_doc()
        if radius <= 0:
            raise ValueError("Радиус скругления должен быть > 0")
        feat = {"id": f"fil_{len(self._features) + 1}", "type": "fillet", "name": name, "radius": float(radius), "ok": True}
        self._features.append(feat)
        return feat

    def chamfer(self, length: float, angle: float = 45.0, name: str = "Фаска") -> dict[str, Any]:
        self._ensure_doc()
        if length <= 0:
            raise ValueError("Длина фаски должна быть > 0")
        feat = {"id": f"chf_{len(self._features) + 1}", "type": "chamfer", "name": name, "length": float(length), "angle": float(angle), "ok": True}
        self._features.append(feat)
        return feat

    def set_var(self, name: str, value: float) -> dict[str, Any]:
        self._ensure_doc()
        self._variables[name] = float(value)
        return {"name": name, "value": float(value)}

    def get_vars(self) -> dict[str, float]:
        self._ensure_doc()
        return dict(self._variables)

    def rebuild(self) -> dict[str, Any]:
        self._ensure_doc()
        return {"ok": len(self._errors) == 0, "errors": list(self._errors), "features_count": len(self._features)}

    def _compute_metrics(self) -> dict[str, Any]:
        min_x = min_y = min_z = float("inf")
        max_x = max_y = max_z = float("-inf")
        volume_mm3 = 0.0

        for feat in self._features:
            if feat["type"] in {"extrude", "cut_extrude"}:
                sk = self._sketches.get(feat["sketch_id"])
                if not sk:
                    continue
                x0, x1, y0, y1 = sk.bounds_2d()
                z0 = sk.offset
                z1 = sk.offset + feat["depth"]
                area = sk.area_approx()
                if feat["type"] == "extrude":
                    min_x, max_x = min(min_x, x0), max(max_x, x1)
                    min_y, max_y = min(min_y, y0), max(max_y, y1)
                    min_z, max_z = min(min_z, z0), max(max_z, z1)
                    volume_mm3 += area * feat["depth"]
                else:
                    volume_mm3 = max(0.0, volume_mm3 - area * feat["depth"])

        if min_x == float("inf"):
            bbox = {"size_mm": [0.0, 0.0, 0.0], "min_mm": [0.0, 0.0, 0.0], "max_mm": [0.0, 0.0, 0.0]}
        else:
            bbox = {
                "size_mm": [round(max_x - min_x, 3), round(max_y - min_y, 3), round(max_z - min_z, 3)],
                "min_mm": [round(min_x, 3), round(min_y, 3), round(min_z, 3)],
                "max_mm": [round(max_x, 3), round(max_y, 3), round(max_z, 3)],
            }

        volume_cm3 = volume_mm3 / 1000.0
        mass_kg = (volume_cm3 * self._density_g_cm3) / 1000.0
        return {
            "bbox": bbox,
            "volume_cm3": round(volume_cm3, 4),
            "mass_kg": round(mass_kg, 5),
        }

    def verify(self, expected_size: list[float] | None = None, tolerance_mm: float = 0.5) -> dict[str, Any]:
        self._ensure_doc()
        metrics = self._compute_metrics()
        checks: list[dict[str, Any]] = []
        passed = len(self._errors) == 0

        if expected_size is not None:
            if len(expected_size) != 3:
                raise ValueError("expected_size должен содержать ровно 3 числа [X, Y, Z] в мм")
            actual = metrics["bbox"]["size_mm"]
            deltas = [round(abs(actual[i] - float(expected_size[i])), 3) for i in range(3)]
            size_ok = all(d <= tolerance_mm for d in deltas)
            checks.append({
                "check": "expected_size_mm",
                "expected": [float(v) for v in expected_size],
                "actual": actual,
                "deltas_mm": deltas,
                "tolerance_mm": tolerance_mm,
                "passed": size_ok,
            })
            passed = passed and size_ok

        return {
            "ok": passed,
            "backend": self.backend_name,
            "errors": list(self._errors),
            "bbox": metrics["bbox"],
            "volume_cm3": metrics["volume_cm3"],
            "mass_kg": metrics["mass_kg"],
            "checks": checks,
        }

    def render_view(self, output_path: str, view: str = "iso", dpi: int = 150) -> dict[str, Any]:
        self._ensure_doc()
        target = self.config.resolve_safe_path(output_path)
        _write_minimal_png(target)
        return {
            "ok": True,
            "backend": self.backend_name,
            "path": str(target),
            "view": view,
            "dpi": dpi,
            "note": "Сгенерировано mock-превью (без запущенного КОМПАС-3D).",
        }

    def export(self, output_path: str, fmt: str | None = None) -> dict[str, Any]:
        doc = self._ensure_doc()
        target = self.config.resolve_safe_path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        resolved_fmt = (fmt or target.suffix.lstrip(".") or "step").lower()

        payload = {
            "mock_export": True,
            "format": resolved_fmt,
            "document": doc,
            "features": self._features,
            "variables": self._variables,
            "metrics": self._compute_metrics(),
        }
        target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return {
            "ok": True,
            "backend": self.backend_name,
            "format": resolved_fmt,
            "path": str(target),
            "bytes": target.stat().st_size,
        }

    def get_state(self) -> dict[str, Any]:
        if self._doc is None:
            return {"backend": self.backend_name, "active_document": None, "features": [], "variables": {}, "errors": []}
        metrics = self._compute_metrics()
        return {
            "backend": self.backend_name,
            "active_document": dict(self._doc),
            "features": [
                {"id": f["id"], "type": f["type"], "name": f["name"], "ok": f["ok"]}
                for f in self._features
            ],
            "variables": dict(self._variables),
            "bbox_size_mm": metrics["bbox"]["size_mm"],
            "mass_kg": metrics["mass_kg"],
            "errors": list(self._errors),
        }

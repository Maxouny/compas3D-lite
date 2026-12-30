"""Реальный COM-бэкенд для КОМПАС-3D (Windows, API5 + API7 через pywin32).

Держит постоянное прогретое подключение к процессу КОМПАС-3D (как сокет в Blender MCP),
кэширует модули TLB/константы и предоставляет единый k-DSL + доступ к сырым app7/app5.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from kompas_mcp.backend_base import KompasBackend, SketchBuilder
from kompas_mcp.config import ServerConfig

# Стандартные GUID библиотек типов КОМПАС-3D (v20–v25)
GUID_API5 = "{0422828C-F174-495E-AC5D-D31014DBBE87}"
GUID_API7 = "{69AC2981-37C0-4379-84FD-5DD2F3C0A520}"
GUID_CONSTANTS_3D = "{2CAF168C-7961-4B90-9DA2-701419BEEFE3}"

# Числовые fallback-константы на случай, если gencache недоступен
FALLBACK_CONSTS = {
    "ksDocumentPart": 4,
    "ksDocumentAssembly": 5,
    "ksDocumentDrawing": 1,
    "o3d_planeXOY": 1,
    "o3d_planeXOZ": 2,
    "o3d_planeYOZ": 3,
    "o3d_bossExtrusion": 24,
    "o3d_cutExtrusion": 26,
    "dtNormal": 0,
    "dtReverse": 1,
    "dtBoth": 2,
    "etBlind": 0,
    "etThroughAll": 1,
}


class _ConstProxy:
    """Доступ к константам 3D: сначала из TLB, затем безопасный числовой fallback."""

    def __init__(self, tlb_constants: Any | None) -> None:
        self._tlb = tlb_constants

    def __getattr__(self, name: str) -> Any:
        if self._tlb is not None and hasattr(self._tlb, name):
            return getattr(self._tlb, name)
        if name in FALLBACK_CONSTS:
            return FALLBACK_CONSTS[name]
        raise AttributeError(f"Константа КОМПАС '{name}' не найдена в TLB и fallback-таблице.")


class _ComSketchBuilder(SketchBuilder):
    """Обёртка над ISketch -> IDrawingContainer (API7)."""

    def __init__(self, sketch_obj: Any, drawing_container: Any, cast_fn: Any) -> None:
        self._sketch = sketch_obj
        self._dc = drawing_container
        self._cast = cast_fn
        self._finished = False

    def line(self, x1: float, y1: float, x2: float, y2: float, style: int = 1) -> "_ComSketchBuilder":
        seg = self._cast(self._dc.LineSegments.Add(), "ILineSegment")
        seg.X1, seg.Y1 = float(x1), float(y1)
        seg.X2, seg.Y2 = float(x2), float(y2)
        seg.Style = int(style)
        seg.Update()
        return self

    def circle(self, cx: float, cy: float, radius: float, style: int = 1) -> "_ComSketchBuilder":
        c = self._cast(self._dc.Circles.Add(), "ICircle")
        c.Xc, c.Yc, c.Radius = float(cx), float(cy), float(radius)
        c.Style = int(style)
        c.Update()
        return self

    def rect(self, x: float, y: float, width: float, height: float, style: int = 1) -> "_ComSketchBuilder":
        x2, y2 = x + width, y + height
        self.line(x, y, x2, y, style)
        self.line(x2, y, x2, y2, style)
        self.line(x2, y2, x, y2, style)
        self.line(x, y2, x, y, style)
        return self

    def finish(self) -> Any:
        if not self._finished:
            self._sketch.EndEdit()
            self._sketch.Update()
            self._finished = True
        return self._sketch


class ComKompasBackend(KompasBackend):
    """Постоянное COM-подключение к локальному КОМПАС-3D."""

    backend_name = "com"

    def __init__(self, config: ServerConfig) -> None:
        super().__init__(config)
        self._pythoncom: Any = None
        self._win32com: Any = None
        self.app7: Any = None
        self.app5: Any = None
        self.kc3d: Any = _ConstProxy(None)
        self._api7_mod: Any = None
        self._api5_mod: Any = None
        self._connected = False

    def connect(self) -> None:
        if self._connected and self.app7 is not None:
            return

        import pythoncom  # type: ignore[import-not-found]
        import win32com.client as win32  # type: ignore[import-not-found]
        from win32com.client import gencache  # type: ignore[import-not-found]

        self._pythoncom = pythoncom
        self._win32com = win32
        pythoncom.CoInitialize()

        try:
            kc3d_mod = gencache.EnsureModule(GUID_CONSTANTS_3D, 0, 1, 0)
            self.kc3d = _ConstProxy(kc3d_mod.constants)
        except Exception:
            self.kc3d = _ConstProxy(None)

        try:
            self._api7_mod = gencache.EnsureModule(GUID_API7, 0, 1, 0)
        except Exception:
            self._api7_mod = None

        try:
            self._api5_mod = gencache.EnsureModule(GUID_API5, 0, 1, 0)
        except Exception:
            self._api5_mod = None

        # Подключаемся к уже запущенному КОМПАС-3D или запускаем новый экземпляр
        try:
            raw7 = win32.GetActiveObject("Kompas.Application.7")
        except Exception:
            raw7 = win32.Dispatch("Kompas.Application.7")

        self.app7 = self.cast(raw7, "IApplication")
        self.app7.Visible = self.config.visible

        try:
            raw5 = win32.GetActiveObject("Kompas.Application.5")
        except Exception:
            raw5 = win32.Dispatch("Kompas.Application.5")
        self.app5 = raw5
        self._connected = True

    def cast(self, obj: Any, interface_name: str) -> Any:
        if self._win32com is None:
            return obj
        try:
            return self._win32com.CastTo(obj, interface_name)
        except Exception:
            return obj

    def is_connected(self) -> bool:
        try:
            self.connect()
            return self.app7 is not None
        except Exception:
            return False

    def _active_doc3d(self) -> tuple[Any, Any]:
        self.connect()
        doc = self.app7.ActiveDocument
        if doc is None:
            raise RuntimeError("В КОМПАС-3D нет активного документа.")
        doc3d = self.cast(doc, "IKompasDocument3D")
        return doc3d, doc3d.TopPart

    def new_part(self, name: str = "Деталь") -> dict[str, Any]:
        self.connect()
        doc = self.app7.Documents.Add(self.kc3d.ksDocumentPart, True)
        doc3d = self.cast(doc, "IKompasDocument3D")
        part = doc3d.TopPart
        part.Name = name
        part.Update()
        return {"type": "part", "name": name}

    def new_assembly(self, name: str = "Сборка") -> dict[str, Any]:
        self.connect()
        doc = self.app7.Documents.Add(self.kc3d.ksDocumentAssembly, True)
        doc3d = self.cast(doc, "IKompasDocument3D")
        part = doc3d.TopPart
        part.Name = name
        part.Update()
        return {"type": "assembly", "name": name}

    def new_drawing(self, name: str = "Чертёж") -> dict[str, Any]:
        self.connect()
        self.app7.Documents.Add(self.kc3d.ksDocumentDrawing, True)
        return {"type": "drawing", "name": name}

    def open_document(self, path: str) -> dict[str, Any]:
        self.connect()
        safe = self.config.resolve_safe_path(path, must_exist=True)
        doc = self.app7.Documents.Open(str(safe), True, False)
        return {"path": str(safe), "name": getattr(doc, "Name", safe.name)}

    def sketch(self, plane: str = "XOY", offset: float = 0.0, name: str = "Эскиз") -> SketchBuilder:
        _, part = self._active_doc3d()
        container = self.cast(part, "IModelContainer")
        plane_map = {
            "XOY": self.kc3d.o3d_planeXOY,
            "XOZ": self.kc3d.o3d_planeXOZ,
            "YOZ": self.kc3d.o3d_planeYOZ,
        }
        base_plane = part.DefaultObject(plane_map.get(plane.upper(), self.kc3d.o3d_planeXOY))

        target_plane = base_plane
        if abs(float(offset)) > 1e-6:
            aux = container.AuxiliaryGeomContainer
            offset_plane = self.cast(aux.Planes3D.Add(0), "IPlane3DByOffset")
            offset_plane.BasePlane = base_plane
            offset_plane.Offset = float(offset)
            offset_plane.Direction = offset >= 0
            offset_plane.Update()
            target_plane = offset_plane

        sk = self.cast(container.Sketchs.Add(), "ISketch")
        sk.Plane = target_plane
        sk.Name = name
        sk.Update()

        frag = sk.BeginEdit()
        view0 = frag.ViewsAndLayersManager.Views.View(0)
        dc = self.cast(view0, "IDrawingContainer")
        return _ComSketchBuilder(sk, dc, self.cast)

    def extrude(self, sketch_handle: Any, depth: float, direction: str = "normal", name: str = "Выдавливание") -> dict[str, Any]:
        _, part = self._active_doc3d()
        container = self.cast(part, "IModelContainer")
        ext = self.cast(container.Extrusions.Add(self.kc3d.o3d_bossExtrusion), "IExtrusion")
        ext.Sketch = sketch_handle
        ext.Name = name
        dir_map = {"normal": self.kc3d.dtNormal, "reverse": self.kc3d.dtReverse, "both": self.kc3d.dtBoth}
        ext.Direction = dir_map.get(direction.lower(), self.kc3d.dtNormal)
        ext.SetSideParameters(True, self.kc3d.etBlind, float(depth), 0.0, False, None)
        ok = bool(ext.Update())
        return {"type": "extrude", "name": name, "depth": float(depth), "ok": ok}

    def cut_extrude(self, sketch_handle: Any, depth: float, through: bool = False, name: str = "Вырезание") -> dict[str, Any]:
        _, part = self._active_doc3d()
        container = self.cast(part, "IModelContainer")
        ext = self.cast(container.Extrusions.Add(self.kc3d.o3d_cutExtrusion), "IExtrusion")
        ext.Sketch = sketch_handle
        ext.Name = name
        ext.Direction = self.kc3d.dtNormal
        ext_type = self.kc3d.etThroughAll if through else self.kc3d.etBlind
        ext.SetSideParameters(True, ext_type, float(depth), 0.0, False, None)
        ok = bool(ext.Update())
        return {"type": "cut_extrude", "name": name, "depth": float(depth), "through": through, "ok": ok}

    def fillet(self, radius: float, name: str = "Скругление") -> dict[str, Any]:
        raise NotImplementedError(
            "В COM-режиме для скругления конкретных рёбер используйте API7 (IFillet) внутри run_script "
            "с выбором нужных IEdge — см. search_api('fillet')."
        )

    def chamfer(self, length: float, angle: float = 45.0, name: str = "Фаска") -> dict[str, Any]:
        raise NotImplementedError(
            "В COM-режиме для фаски конкретных рёбер используйте API7 (IChamfer) внутри run_script."
        )

    def set_var(self, name: str, value: float) -> dict[str, Any]:
        _, part = self._active_doc3d()
        feat = self.cast(part, "IFeature7")
        var = feat.Variable(False, True, name)
        if var is None:
            raise KeyError(f"Переменная '{name}' не найдена в активной детали.")
        var.Value = float(value)
        part.Update()
        return {"name": name, "value": float(value)}

    def get_vars(self) -> dict[str, float]:
        _, part = self._active_doc3d()
        feat = self.cast(part, "IFeature7")
        variables = feat.Variables(False, True) or []
        out: dict[str, float] = {}
        for v in variables:
            out[str(v.Name)] = float(v.Value)
        return out

    def rebuild(self) -> dict[str, Any]:
        doc3d, part = self._active_doc3d()
        ok = bool(doc3d.RebuildDocument())
        part.Update()
        return {"ok": ok}

    def verify(self, expected_size: list[float] | None = None, tolerance_mm: float = 0.5) -> dict[str, Any]:
        _, part = self._active_doc3d()
        bbox = {"size_mm": [0.0, 0.0, 0.0], "min_mm": [0.0, 0.0, 0.0], "max_mm": [0.0, 0.0, 0.0]}
        try:
            g = part.GetGabarit(False)
            if isinstance(g, (tuple, list)) and len(g) >= 7:
                _, x1, y1, z1, x2, y2, z2 = g[:7]
                bbox = {
                    "min_mm": [round(x1, 3), round(y1, 3), round(z1, 3)],
                    "max_mm": [round(x2, 3), round(y2, 3), round(z2, 3)],
                    "size_mm": [round(abs(x2 - x1), 3), round(abs(y2 - y1), 3), round(abs(z2 - z1), 3)],
                }
        except Exception:
            pass

        mass_kg = 0.0
        volume_cm3 = 0.0
        try:
            mip = part.CalcMassInertiaProperties(0)
            if mip is not None:
                mass_kg = round(float(getattr(mip, "Mass", 0.0)), 5)
                volume_cm3 = round(float(getattr(mip, "Volume", 0.0)) / 1000.0, 4)
        except Exception:
            pass

        checks: list[dict[str, Any]] = []
        ok = True
        if expected_size is not None and len(expected_size) == 3:
            actual = bbox["size_mm"]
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
            ok = ok and size_ok

        return {
            "ok": ok,
            "backend": self.backend_name,
            "bbox": bbox,
            "volume_cm3": volume_cm3,
            "mass_kg": mass_kg,
            "checks": checks,
        }

    def render_view(self, output_path: str, view: str = "iso", dpi: int = 150) -> dict[str, Any]:
        self.connect()
        target = self.config.resolve_safe_path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)

        doc5 = self.app5.ActiveDocument3D() or self.app5.ActiveDocument2D()
        if doc5 is None:
            raise RuntimeError("Нет активного документа для снимка вида.")

        rp = doc5.RasterFormatParam()
        rp.Init()
        ext = target.suffix.lower()
        rp.format = {".bmp": 0, ".gif": 1, ".jpg": 2, ".jpeg": 2, ".png": 3}.get(ext, 3)
        rp.extResolution = int(dpi)
        rp.extScale = 1
        rp.greyScale = False
        ok = bool(doc5.SaveAsToRasterFormat(str(target), rp))
        return {"ok": ok, "backend": self.backend_name, "path": str(target), "view": view, "dpi": dpi}

    def export(self, output_path: str, fmt: str | None = None) -> dict[str, Any]:
        self.connect()
        target = self.config.resolve_safe_path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        doc = self.app7.ActiveDocument
        if doc is None:
            raise RuntimeError("Нет активного документа для экспорта.")
        ok = bool(doc.SaveAs(str(target)))
        return {
            "ok": ok,
            "backend": self.backend_name,
            "format": (fmt or target.suffix.lstrip(".")).lower(),
            "path": str(target),
        }

    def get_state(self) -> dict[str, Any]:
        self.connect()
        doc = self.app7.ActiveDocument
        if doc is None:
            return {"backend": self.backend_name, "active_document": None, "features": [], "variables": {}}
        info: dict[str, Any] = {
            "backend": self.backend_name,
            "active_document": {
                "name": getattr(doc, "Name", ""),
                "path": getattr(doc, "PathName", ""),
                "type": getattr(doc, "DocumentType", None),
            },
            "features": [],
            "variables": {},
        }
        try:
            doc3d = self.cast(doc, "IKompasDocument3D")
            part = doc3d.TopPart
            feat = self.cast(part, "IFeature7")
            sub = feat.SubFeatures(0, True, True) or []
            info["features"] = [
                {"name": str(getattr(f, "Name", "")), "valid": bool(getattr(f, "Valid", True))}
                for f in list(sub)[:50]
            ]
            info["variables"] = self.get_vars()
        except Exception:
            pass
        return info

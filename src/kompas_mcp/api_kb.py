"""Встроенная компактная база знаний по k-DSL и COM API5/API7 КОМПАС-3D.

Позволяет ИИ-агенту мгновенно находить проверенные паттерны без галлюцинаций
и без раздувания системного промпта.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ApiEntry:
    id: str
    title: str
    tags: tuple[str, ...]
    summary: str
    snippet: str


API_ENTRIES: tuple[ApiEntry, ...] = (
    ApiEntry(
        id="dsl-new-part-extrude",
        title="Деталь + эскиз + выдавливание (k-DSL, за 1 вызов)",
        tags=("part", "деталь", "sketch", "эскиз", "extrude", "выдавливание", "dsl", "box", "cylinder"),
        summary="Быстрое создание 3D-детали с эскизом и выдавливанием через встроенный хелпер k.",
        snippet=(
            'doc = k.new_part("Фланец")\n'
            'sk = k.sketch("XOY", name="Эскиз_основа")\n'
            "sk.circle(0, 0, radius=40)\n"
            "sk.circle(0, 0, radius=15)\n"
            "sk.finish()\n"
            'k.extrude(sk, depth=12, name="Основание")\n'
            "k.rebuild()\n"
            "result = k.verify()"
        ),
    ),
    ApiEntry(
        id="dsl-sketch-primitives",
        title="Примитивы 2D-эскиза (линии, прямоугольник, окружность, дуга)",
        tags=("sketch", "эскиз", "2d", "line", "rect", "circle", "arc", "контур"),
        summary="Доступные методы объекта SketchBuilder внутри run_script.",
        snippet=(
            'sk = k.sketch("XOY")\n'
            "sk.rect(x=-25, y=-15, width=50, height=30)  # прямоугольник\n"
            "sk.circle(0, 0, radius=8)                   # отверстие по центру\n"
            "sk.line(0, 0, 20, 10)                       # отрезок\n"
            "sk.finish()"
        ),
    ),
    ApiEntry(
        id="dsl-cut-fillet-chamfer",
        title="Вырезание выдавливанием, скругление и фаска",
        tags=("cut", "вырезать", "fillet", "скругление", "chamfer", "фаска", "отверстие"),
        summary="Типовые операции доработки 3D-детали в одном скрипте.",
        snippet=(
            'sk_cut = k.sketch("XOY", offset=12, name="Эскиз_вырез")\n'
            "sk_cut.circle(25, 0, radius=4)\n"
            "sk_cut.finish()\n"
            'k.cut_extrude(sk_cut, depth=12, through=True, name="Отверстие_M8")\n'
            'k.fillet(radius=2.0, name="Скругление_R2")\n'
            'k.chamfer(length=1.0, angle=45.0, name="Фаска_1x45")\n'
            "k.rebuild()"
        ),
    ),
    ApiEntry(
        id="dsl-variables",
        title="Параметрические переменные модели",
        tags=("var", "variables", "переменные", "параметризация", "размеры"),
        summary="Чтение и изменение переменных детали/сборки с автоматическим перестроением.",
        snippet=(
            'k.set_var("L", 120.0)\n'
            'k.set_var("D", 45.0)\n'
            "k.rebuild()\n"
            "vars_now = k.get_vars()"
        ),
    ),
    ApiEntry(
        id="api7-connect",
        title="Подключение к КОМПАС-3D через API7 + API5 (pywin32)",
        tags=("com", "api7", "api5", "connect", "pywin32", "gencache"),
        summary="Стандартные GUID TLB и подключение к уже запущенному или новому процессу КОМПАС-3D.",
        snippet=(
            "# API5 GUID: {0422828C-F174-495E-AC5D-D31014DBBE87}\n"
            "# API7 GUID: {69AC2981-37C0-4379-84FD-5DD2F3C0A520}\n"
            "# Constants3D GUID: {2CAF168C-7961-4B90-9DA2-701419BEEFE3}\n"
            "# Внутри run_script прогретые объекты уже доступны как k.app7, k.app5, k.kc3d"
        ),
    ),
    ApiEntry(
        id="api7-extrusion-raw",
        title="Сырой API7: IModelContainer -> ISketch -> IExtrusion",
        tags=("api7", "IModelContainer", "ISketch", "IExtrusion", "raw", "выдавливание"),
        summary="Прямой вызов API7, если не хватает обёрток k-DSL.",
        snippet=(
            'doc3d = k.cast(k.app7.ActiveDocument, "IKompasDocument3D")\n'
            "part = doc3d.TopPart\n"
            'container = k.cast(part, "IModelContainer")\n'
            'sk = k.cast(container.Sketchs.Add(), "ISketch")\n'
            "sk.Plane = part.DefaultObject(k.kc3d.o3d_planeXOY)\n"
            "sk.Update()\n"
            "frag = sk.BeginEdit()\n"
            'dc = k.cast(frag.ViewsAndLayersManager.Views.View(0), "IDrawingContainer")\n'
            'c = k.cast(dc.Circles.Add(), "ICircle")\n'
            "c.Xc, c.Yc, c.Radius, c.Style = 0.0, 0.0, 25.0, 1\n"
            "c.Update()\n"
            "sk.EndEdit()\n"
            "sk.Update()\n"
            'ext = k.cast(container.Extrusions.Add(k.kc3d.o3d_bossExtrusion), "IExtrusion")\n'
            "ext.Sketch = sk\n"
            "ext.Direction = k.kc3d.dtNormal\n"
            "ext.SetSideParameters(True, k.kc3d.etBlind, 40.0, 0.0, False, None)\n"
            "ext.Update()"
        ),
    ),
    ApiEntry(
        id="api5-raster-render",
        title="Снимок вида (SaveAsToRasterFormat) для визуальной проверки",
        tags=("render", "screenshot", "png", "jpg", "SaveAsToRasterFormat", "растр", "вид"),
        summary="Сохранение активного 3D/2D документа в PNG/JPG через API5 RasterFormatParam.",
        snippet=(
            "doc = k.app5.ActiveDocument3D() or k.app5.ActiveDocument2D()\n"
            "rp = doc.RasterFormatParam()\n"
            "rp.Init()\n"
            "rp.format = 3          # 0=BMP, 1=GIF, 2=JPG, 3=PNG\n"
            "rp.extResolution = 150 # DPI\n"
            "rp.extScale = 1\n"
            'doc.SaveAsToRasterFormat(r"C:\\path\\preview.png", rp)'
        ),
    ),
    ApiEntry(
        id="export-step-stl-dxf",
        title="Экспорт в STEP / STL / DXF / PDF",
        tags=("export", "step", "stp", "stl", "dxf", "pdf", "SaveAs"),
        summary="Для экспорта проще вызывать MCP-тул export_file, а внутри скрипта — doc.SaveAs(path).",
        snippet=(
            "# Через MCP-тул: export_file(format='step', output_path='exports/part.step')\n"
            "# Внутри run_script:\n"
            'k.export("exports/part.step")'
        ),
    ),
    ApiEntry(
        id="verify-bbox-mass",
        title="Проверка габаритов (GetGabarit) и массы (IMassInertiaParam7)",
        tags=("verify", "measure", "bbox", "габариты", "масса", "GetGabarit", "IMassInertiaParam7"),
        summary="Контроль точности построения после каждой мутации модели.",
        snippet=(
            "# Через MCP-тул: verify_model(expected_size=[80, 80, 12], tolerance_mm=0.5)\n"
            "# Внутри run_script:\n"
            "info = k.verify()\n"
            "print(info['bbox'], info['mass_kg'])"
        ),
    ),
    ApiEntry(
        id="version-quirks",
        title="Отличия версий КОМПАС-3D v20–v25 и частые грабли",
        tags=("version", "v21", "v22", "v23", "v24", "v25", "ошибки", "study", "учебная", "quirks"),
        summary="Типовые нюансы версий: Visible=True, CoInitialize, 64-bit Python, gencache.",
        snippet=(
            "1. Python должен совпадать по разрядности с КОМПАС-3D (обычно x64).\n"
            "2. Для 3D-эскизов и переключения плоскостей держите app7.Visible = True.\n"
            "3. В учебной версии v24 файлы помечены учебным флагом, но COM API5/API7 работает.\n"
            "4. Если gencache.EnsureModule падает — очистите %LOCALAPPDATA%\\Temp\\gen_py и запустите kompas-doctor."
        ),
    ),
)


def search_kb(query: str, limit: int = 4) -> list[dict[str, str]]:
    """Ищет релевантные рецепты и фрагменты API по ключевым словам."""
    tokens = [t.strip().lower() for t in query.replace(",", " ").split() if t.strip()]
    if not tokens:
        return [
            {"id": e.id, "title": e.title, "summary": e.summary}
            for e in API_ENTRIES[:limit]
        ]

    scored: list[tuple[int, ApiEntry]] = []
    for entry in API_ENTRIES:
        haystack = " ".join([entry.id, entry.title, entry.summary, " ".join(entry.tags)]).lower()
        score = 0
        for tok in tokens:
            if tok in entry.tags:
                score += 4
            if tok in entry.title.lower():
                score += 3
            if tok in haystack:
                score += 1
        if score > 0:
            scored.append((score, entry))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [
        {
            "id": e.id,
            "title": e.title,
            "summary": e.summary,
            "snippet": e.snippet,
        }
        for _, e in scored[: max(1, min(limit, 8))]
    ]

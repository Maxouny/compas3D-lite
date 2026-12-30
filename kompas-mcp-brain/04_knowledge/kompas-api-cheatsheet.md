# Шпаргалка `k`-DSL и COM API5/API7 КОМПАС-3D

> Все эти рецепты также доступны агенту оффлайн через MCP-тул `search_api`.

## 1. Доступные методы объекта `k` внутри `run_script`

- `k.new_part(name="Деталь")` — создать новую 3D-деталь.
- `k.new_assembly(name="Сборка")` — создать сборку.
- `k.new_drawing(name="Чертёж")` — создать 2D-чертёж.
- `k.open_document(path)` — открыть существующий файл внутри рабочей папки.
- `sk = k.sketch(plane="XOY", offset=0.0, name="Эскиз")` — создать эскиз на `XOY` / `XOZ` / `YOZ` (при `offset != 0` автоматически строится смещённая плоскость).
  - `sk.rect(x, y, width, height)`
  - `sk.circle(cx, cy, radius)`
  - `sk.line(x1, y1, x2, y2)`
  - `sk_handle = sk.finish()` — обязательно закрыть эскиз перед выдавливанием!
- `k.extrude(sk_handle, depth, direction="normal", name="Выдавливание")` — `direction`: `"normal"`, `"reverse"`, `"both"`.
- `k.cut_extrude(sk_handle, depth, through=False, name="Вырезание")` — вырезание выдавливанием.
- `k.set_var(name, value)` / `k.get_vars()` — параметрические переменные.
- `k.rebuild()` — перестроить модель.
- `k.verify(expected_size=[X, Y, Z], tolerance_mm=0.5)` — габариты, объём, масса.
- `k.export(output_path, fmt=None)` — экспорт в STEP, STL, DXF, PDF и др.

## 2. Пример: параметрический фланец за 1 вызов `run_script`

```python
D_OUT = 100.0
D_IN = 40.0
THICK = 14.0
BOLT_R = 35.0
BOLT_D = 8.0

k.new_part("Фланец_D100")

sk = k.sketch("XOY", name="Эскиз_тело")
sk.circle(0, 0, D_OUT / 2)
sk.circle(0, 0, D_IN / 2)
k.extrude(sk.finish(), depth=THICK, name="Диск")

sk_holes = k.sketch("XOY", offset=THICK, name="Эскиз_крепеж")
for i in range(4):
    ang = i * (math.pi / 2)
    sk_holes.circle(BOLT_R * math.cos(ang), BOLT_R * math.sin(ang), BOLT_D / 2)
k.cut_extrude(sk_holes.finish(), depth=THICK, through=True, name="Отверстия_4xM8")

k.set_var("D_out", D_OUT)
k.set_var("Thick", THICK)
k.rebuild()
result = k.verify(expected_size=[D_OUT, D_OUT, THICK])
```

## 3. Прямой доступ к COM API7/API5 (для сложных операций)
В боевом COM-режиме внутри `run_script` доступны прогретые объекты:
- `k.app7` — `IApplication` (API7)
- `k.app5` — `KompasObject` (API5)
- `k.kc3d` — константы 3D (`o3d_planeXOY`, `o3d_bossExtrusion`, `dtNormal`, `etBlind` и т.д.)
- `k.cast(obj, "IInterfaceName")` — безопасный `win32com.client.CastTo`

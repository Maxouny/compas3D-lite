# Roadmap и журнал проверок `kompas-mcp`

## Выполнено (v0.1.0 — MVP)
- [x] Ядро MCP-сервера (`FastMCP`, 7 компактных инструментов в стиле Blender MCP).
- [x] Постоянный COM-адаптер (`com_backend.py`) с API5 + API7, `gencache` и fallback-константами.
- [x] Полноценный `mock`-движок (`mock_backend.py`) с расчётом габаритов, объёма, массы и PNG-превью на stdlib.
- [x] Диагностика ПК (`doctor.py` / `inspect_environment`) с поиском версий КОМПАС-3D и проверкой COM ProgID.
- [x] Установщик `scripts/install.ps1` и конфиги для Claude Desktop / Cursor / OpenCode.
- [x] Мозг проекта (`AGENTS.md`, `CLAUDE.md`, `kompas-mcp-brain/`) и скилл `skills/kompas-mcp-operator/SKILL.md`.
- [x] Автотесты (`tests/test_kompas_mcp.py`).

## Ближайшие шаги (после первого живого прогона на ПК с КОМПАС-3D)
- [ ] Прогнать `scripts/install.ps1` и `inspect_environment` на реальном ПК с КОМПАС-3D (v23/v24/v25).
- [ ] Проверить `k.sketch(..., offset=...)`, `k.extrude`, `k.cut_extrude`, `render_view` и `export_file` на живом КОМПАС-3D и зафиксировать нюансы конкретной версии в `04_knowledge/version-matrix.md`.
- [ ] Добавить в `k`-DSL: вращение (`revolve`), массив по окружности/сетке, вставку компонентов в сборку (`add_component`), базовые хелперы 2D-чертежей по ЕСКД.
- [ ] Собрать библиотеку готовых параметрических рецептов (`examples/recipes/`) по реальным задачам пользователей.

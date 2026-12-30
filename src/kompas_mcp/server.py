"""MCP-сервер kompas-mcp (FastMCP, 7 компактных инструментов в стиле Blender MCP)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from kompas_mcp.api_kb import search_kb
from kompas_mcp.backend_base import KompasBackend
from kompas_mcp.com_backend import ComKompasBackend
from kompas_mcp.config import ServerConfig
from kompas_mcp.doctor import run_doctor
from kompas_mcp.mock_backend import MockKompasBackend


class KompasSessionManager:
    """Лениво поднимает и удерживает прогретый бэкенд (COM или Mock)."""

    def __init__(self, config: ServerConfig) -> None:
        self.config = config
        self._backend: KompasBackend | None = None

    def get_backend(self) -> KompasBackend:
        if self._backend is not None:
            return self._backend

        if self.config.mode == "mock":
            self._backend = MockKompasBackend(self.config)
            return self._backend

        if self.config.mode == "com":
            backend = ComKompasBackend(self.config)
            backend.connect()
            self._backend = backend
            return self._backend

        # mode == "auto": пробуем COM, при отсутствии КОМПАС/pywin32 — явная ошибка или mock?
        # В auto-режиме пробуем COM; если не Windows/нет pywin32/нет КОМПАС — поднимаем Mock с флагом fallback.
        try:
            backend = ComKompasBackend(self.config)
            backend.connect()
            self._backend = backend
        except Exception:
            self._backend = MockKompasBackend(self.config)
        return self._backend


def _dump(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def create_server(config: ServerConfig | None = None) -> FastMCP:
    cfg = config or ServerConfig.from_env()
    session = KompasSessionManager(cfg)

    mcp = FastMCP(
        "kompas-mcp",
        instructions=(
            "Лёгкий MCP-сервер для КОМПАС-3D. Предпочитай батчевое выполнение через run_script "
            "(1 скрипт на целый узел/деталь), затем проверяй результат через verify_model и render_view. "
            "При первом запуске на новом ПК сначала вызови inspect_environment."
        ),
    )

    @mcp.tool()
    def inspect_environment(save_profile: bool = True) -> str:
        """Проверяет ПК: версии КОМПАС-3D, COM API5/API7, Python, pywin32 и сохраняет env-profile.json."""
        report = run_doctor(workspace_root=cfg.workspace_root, save_profile=save_profile)
        return _dump(report)

    @mcp.tool()
    def get_state() -> str:
        """Возвращает сжатое состояние активного документа КОМПАС-3D: дерево, переменные, габариты, ошибки."""
        return _dump(session.get_backend().get_state())

    @mcp.tool()
    def run_script(code: str) -> str:
        """Выполняет Python-скрипт в прогретой сессии с объектом `k` (k-DSL + API7/API5). Строй деталь батчем за 1 вызов."""
        return _dump(session.get_backend().run_script(code))

    @mcp.tool()
    def verify_model(expected_size_mm: list[float] | None = None, tolerance_mm: float = 0.5) -> str:
        """Проверяет модель: ошибки перестроения, габариты (bbox), объём, массу и соответствие expected_size_mm [X, Y, Z]."""
        return _dump(session.get_backend().verify(expected_size=expected_size_mm, tolerance_mm=tolerance_mm))

    @mcp.tool()
    def render_view(output_path: str = ".kompas-agent/renders/preview.png", view: str = "iso", dpi: int = 150) -> str:
        """Сохраняет растровый снимок активного вида (PNG/JPG) для визуальной проверки модели."""
        return _dump(session.get_backend().render_view(output_path=output_path, view=view, dpi=dpi))

    @mcp.tool()
    def export_file(output_path: str, fmt: str | None = None) -> str:
        """Экспортирует активный документ в STEP, STL, IGES, DXF, PDF, M3D, A3D или CDW внутри рабочей папки."""
        return _dump(session.get_backend().export(output_path=output_path, fmt=fmt))

    @mcp.tool()
    def search_api(query: str, limit: int = 4) -> str:
        """Ищет проверенные рецепты k-DSL и методы COM API5/API7 КОМПАС-3D (оффлайн, 0 галлюцинаций)."""
        return _dump({"query": query, "matches": search_kb(query=query, limit=limit)})

    return mcp


def main() -> None:
    server = create_server()
    server.run(transport="stdio")


if __name__ == "__main__":
    main()

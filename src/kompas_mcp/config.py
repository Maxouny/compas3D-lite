"""Конфигурация и безопасные границы путей для kompas-mcp."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class ServerConfig:
    """Параметры работы MCP-сервера."""

    mode: str = "auto"  # auto | com | mock
    workspace_root: Path = field(default_factory=lambda: Path.cwd())
    agent_dir: Path = field(default_factory=lambda: Path.cwd() / ".kompas-agent")
    visible: bool = True
    script_timeout_sec: int = 30
    allow_unsafe_imports: bool = False

    @classmethod
    def from_env(cls) -> "ServerConfig":
        mode = os.environ.get("KOMPAS_MCP_MODE", "auto").strip().lower()
        if mode not in {"auto", "com", "mock"}:
            mode = "auto"

        workspace_raw = os.environ.get("KOMPAS_MCP_WORKSPACE", "").strip()
        workspace_root = Path(workspace_raw).resolve() if workspace_raw else Path.cwd().resolve()

        agent_dir = workspace_root / ".kompas-agent"
        visible = os.environ.get("KOMPAS_MCP_VISIBLE", "1").strip().lower() not in {"0", "false", "no"}

        timeout_raw = os.environ.get("KOMPAS_MCP_TIMEOUT", "30").strip()
        try:
            script_timeout_sec = max(5, min(300, int(timeout_raw)))
        except ValueError:
            script_timeout_sec = 30

        allow_unsafe = os.environ.get("KOMPAS_MCP_ALLOW_UNSAFE", "0").strip().lower() in {"1", "true", "yes"}

        return cls(
            mode=mode,
            workspace_root=workspace_root,
            agent_dir=agent_dir,
            visible=visible,
            script_timeout_sec=script_timeout_sec,
            allow_unsafe_imports=allow_unsafe,
        )

    def resolve_safe_path(self, raw_path: str, must_exist: bool = False) -> Path:
        """Проверяет, что путь находится внутри workspace_root (защита от выхода за песочницу)."""
        candidate = Path(raw_path)
        if not candidate.is_absolute():
            candidate = self.workspace_root / candidate
        resolved = candidate.resolve()

        try:
            resolved.relative_to(self.workspace_root)
        except ValueError as exc:
            raise PermissionError(
                f"Доступ запрещён: путь '{resolved}' выходит за пределы рабочей папки '{self.workspace_root}'."
            ) from exc

        if must_exist and not resolved.exists():
            raise FileNotFoundError(f"Файл не найден: {resolved}")

        return resolved

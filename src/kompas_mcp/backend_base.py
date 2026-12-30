"""Общий интерфейс бэкенда, безопасный исполнитель скриптов и k-DSL."""

from __future__ import annotations

import ast
import io
import math
import traceback
from abc import ABC, abstractmethod
from contextlib import redirect_stdout
from typing import Any

from kompas_mcp.config import ServerConfig

FORBIDDEN_IMPORTS = frozenset({
    "subprocess",
    "shutil",
    "socket",
    "http",
    "urllib",
    "ctypes",
    "winreg",
})

FORBIDDEN_CALLS = frozenset({
    "eval",
    "exec",
    "compile",
    "__import__",
    "open",
})


def validate_script_ast(code: str, allow_unsafe: bool = False) -> None:
    """Базовая статическая проверка скрипта перед выполнением."""
    tree = ast.parse(code, mode="exec")
    if allow_unsafe:
        return

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in FORBIDDEN_IMPORTS:
                    raise PermissionError(
                        f"Импорт '{root}' заблокирован политикой безопасности "
                        "(включите KOMPAS_MCP_ALLOW_UNSAFE=1 при необходимости)."
                    )
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                root = node.module.split(".")[0]
                if root in FORBIDDEN_IMPORTS:
                    raise PermissionError(
                        f"Импорт из '{root}' заблокирован политикой безопасности."
                    )
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in FORBIDDEN_CALLS:
                raise PermissionError(
                    f"Вызов '{node.func.id}()' заблокирован внутри run_script. "
                    "Для файлов используйте k.export() или MCP-тул export_file."
                )


class SketchBuilder(ABC):
    """Упрощённый строитель 2D-эскиза."""

    @abstractmethod
    def line(self, x1: float, y1: float, x2: float, y2: float, style: int = 1) -> "SketchBuilder":
        ...

    @abstractmethod
    def circle(self, cx: float, cy: float, radius: float, style: int = 1) -> "SketchBuilder":
        ...

    @abstractmethod
    def rect(self, x: float, y: float, width: float, height: float, style: int = 1) -> "SketchBuilder":
        ...

    @abstractmethod
    def finish(self) -> Any:
        ...


class KompasBackend(ABC):
    """Единый интерфейс для реального COM-бэкенда и mock-бэкенда."""

    backend_name: str = "base"

    def __init__(self, config: ServerConfig) -> None:
        self.config = config

    @abstractmethod
    def is_connected(self) -> bool:
        ...

    @abstractmethod
    def get_state(self) -> dict[str, Any]:
        ...

    @abstractmethod
    def new_part(self, name: str = "Деталь") -> dict[str, Any]:
        ...

    @abstractmethod
    def new_assembly(self, name: str = "Сборка") -> dict[str, Any]:
        ...

    @abstractmethod
    def new_drawing(self, name: str = "Чертёж") -> dict[str, Any]:
        ...

    @abstractmethod
    def open_document(self, path: str) -> dict[str, Any]:
        ...

    @abstractmethod
    def sketch(self, plane: str = "XOY", offset: float = 0.0, name: str = "Эскиз") -> SketchBuilder:
        ...

    @abstractmethod
    def extrude(self, sketch_handle: Any, depth: float, direction: str = "normal", name: str = "Выдавливание") -> dict[str, Any]:
        ...

    @abstractmethod
    def cut_extrude(self, sketch_handle: Any, depth: float, through: bool = False, name: str = "Вырезание") -> dict[str, Any]:
        ...

    @abstractmethod
    def fillet(self, radius: float, name: str = "Скругление") -> dict[str, Any]:
        ...

    @abstractmethod
    def chamfer(self, length: float, angle: float = 45.0, name: str = "Фаска") -> dict[str, Any]:
        ...

    @abstractmethod
    def set_var(self, name: str, value: float) -> dict[str, Any]:
        ...

    @abstractmethod
    def get_vars(self) -> dict[str, float]:
        ...

    @abstractmethod
    def rebuild(self) -> dict[str, Any]:
        ...

    @abstractmethod
    def verify(self, expected_size: list[float] | None = None, tolerance_mm: float = 0.5) -> dict[str, Any]:
        ...

    @abstractmethod
    def render_view(self, output_path: str, view: str = "iso", dpi: int = 150) -> dict[str, Any]:
        ...

    @abstractmethod
    def export(self, output_path: str, fmt: str | None = None) -> dict[str, Any]:
        ...

    def run_script(self, code: str) -> dict[str, Any]:
        """Выполняет батч-скрипт пользователя с инъекцией объекта `k` и `math`."""
        try:
            validate_script_ast(code, allow_unsafe=self.config.allow_unsafe_imports)
        except Exception as exc:
            return {"ok": False, "error": str(exc), "stdout": ""}

        stdout_buf = io.StringIO()
        safe_builtins = {
            "abs": abs,
            "all": all,
            "any": any,
            "bool": bool,
            "dict": dict,
            "enumerate": enumerate,
            "float": float,
            "int": int,
            "len": len,
            "list": list,
            "max": max,
            "min": min,
            "print": print,
            "range": range,
            "round": round,
            "set": set,
            "sorted": sorted,
            "str": str,
            "sum": sum,
            "tuple": tuple,
            "zip": zip,
            "Exception": Exception,
            "ValueError": ValueError,
            "RuntimeError": RuntimeError,
        }
        if self.config.allow_unsafe_imports:
            safe_builtins["__import__"] = __import__

        env: dict[str, Any] = {
            "__builtins__": safe_builtins,
            "k": self,
            "math": math,
            "result": None,
        }

        try:
            with redirect_stdout(stdout_buf):
                exec(compile(code, "<kompas-script>", "exec"), env, env)
            return {
                "ok": True,
                "result": env.get("result"),
                "stdout": stdout_buf.getvalue().strip(),
                "state": self.get_state(),
            }
        except Exception as exc:
            return {
                "ok": False,
                "error": f"{type(exc).__name__}: {exc}",
                "traceback": traceback.format_exc(limit=4),
                "stdout": stdout_buf.getvalue().strip(),
            }

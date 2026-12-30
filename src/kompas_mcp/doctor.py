"""Авто-диагностика ПК под КОМПАС-3D (kompas-doctor).

Сканирует ОС, Python, pywin32, реестр Windows, стандартные папки ASCON
и COM ProgIDs, сохраняя .kompas-agent/env-profile.json для ИИ-агентов.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import platform
import struct
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _detect_kompas_installations() -> list[dict[str, str]]:
    """Ищет установленные версии КОМПАС-3D в стандартных папках и реестре Windows."""
    found: list[dict[str, str]] = []
    seen_paths: set[str] = set()

    # 1. Стандартные папки Program Files / ASCON
    roots = [
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "ASCON",
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "ASCON",
    ]
    for root in roots:
        if not root.exists():
            continue
        for child in root.iterdir():
            if not child.is_dir():
                continue
            name_low = child.name.lower()
            if "kompas" in name_low or "компас" in name_low:
                exe = child / "Bin" / "KOMPAS.exe"
                key = str(child.resolve()).lower()
                if key not in seen_paths:
                    seen_paths.add(key)
                    found.append({
                        "name": child.name,
                        "path": str(child),
                        "exe_exists": "yes" if exe.exists() else "no",
                        "source": "filesystem",
                    })

    # 2. Реестр Windows (только на Windows)
    if platform.system() == "Windows":
        try:
            import winreg

            reg_paths = [
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\ASCON\KOMPAS-3D"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\ASCON\KOMPAS-3D"),
                (winreg.HKEY_CLASSES_ROOT, r"Kompas.Application.7\CLSID"),
                (winreg.HKEY_CLASSES_ROOT, r"Kompas.Application.5\CLSID"),
            ]
            for hive, subkey in reg_paths:
                try:
                    with winreg.OpenKey(hive, subkey) as k:
                        val, _ = winreg.QueryValueEx(k, "")
                        found.append({
                            "name": subkey.split("\\")[0] if "CLSID" in subkey else subkey,
                            "path": str(val),
                            "exe_exists": "com-registered",
                            "source": "registry",
                        })
                except OSError:
                    continue
        except Exception:
            pass

    return found


def _check_com_progids() -> dict[str, bool]:
    """Проверяет регистрацию COM ProgID API5 и API7 в реестре (не запуская КОМПАС)."""
    result = {"Kompas.Application.5": False, "Kompas.Application.7": False}
    if platform.system() != "Windows":
        return result
    try:
        import winreg

        for prog_id in list(result.keys()):
            try:
                with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, f"{prog_id}\\CLSID"):
                    result[prog_id] = True
            except OSError:
                result[prog_id] = False
    except Exception:
        pass
    return result


def run_doctor(workspace_root: Path | None = None, save_profile: bool = True) -> dict[str, Any]:
    """Собирает профиль окружения и рекомендации по запуску."""
    root = (workspace_root or Path.cwd()).resolve()
    py_bits = struct.calcsize("P") * 8
    has_mcp = importlib.util.find_spec("mcp") is not None
    has_pywin32 = importlib.util.find_spec("win32com") is not None

    installations = _detect_kompas_installations()
    com_progids = _check_com_progids()

    kompas_ready = (
        platform.system() == "Windows"
        and has_pywin32
        and (com_progids["Kompas.Application.7"] or com_progids["Kompas.Application.5"])
    )

    recommendations: list[str] = []
    if platform.system() != "Windows":
        recommendations.append("КОМПАС-3D работает только на Windows. На текущей ОС доступен mock-режим (KOMPAS_MCP_MODE=mock).")
    if not has_mcp:
        recommendations.append("Установите пакет mcp: pip install -e .")
    if platform.system() == "Windows" and not has_pywin32:
        recommendations.append("Для работы с реальным КОМПАС-3D установите pywin32: pip install -e .[windows]")
    if platform.system() == "Windows" and not (com_progids["Kompas.Application.7"] or com_progids["Kompas.Application.5"]):
        recommendations.append("КОМПАС-3D не найден в COM-реестре. Установите КОМПАС-3D (v20–v25 / учебную) или используйте KOMPAS_MCP_MODE=mock.")
    if kompas_ready:
        recommendations.append("Окружение готово к боевой работе с КОМПАС-3D (KOMPAS_MCP_MODE=com или auto).")

    recommended_mode = "com" if kompas_ready else "mock"

    report: dict[str, Any] = {
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "os": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
        },
        "python": {
            "version": platform.python_version(),
            "bits": py_bits,
            "executable": sys.executable,
            "packages": {"mcp": has_mcp, "pywin32": has_pywin32},
        },
        "kompas": {
            "installations": installations,
            "com_progids": com_progids,
            "ready_for_com": kompas_ready,
        },
        "recommended_mode": recommended_mode,
        "recommendations": recommendations,
    }

    if save_profile:
        agent_dir = root / ".kompas-agent"
        agent_dir.mkdir(parents=True, exist_ok=True)
        profile_path = agent_dir / "env-profile.json"
        profile_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        report["profile_saved_to"] = str(profile_path)

    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Диагностика окружения kompas-mcp для КОМПАС-3D")
    parser.add_argument("--no-save", action="store_true", help="Не сохранять .kompas-agent/env-profile.json")
    parser.add_argument("--workspace", type=str, default="", help="Путь к рабочей папке проекта")
    args = parser.parse_args()

    ws = Path(args.workspace).resolve() if args.workspace else Path.cwd().resolve()
    report = run_doctor(workspace_root=ws, save_profile=not args.no_save)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

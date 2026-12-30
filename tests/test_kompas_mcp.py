"""Автотесты kompas-mcp (работают полностью оффлайн без установленного КОМПАС-3D)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from kompas_mcp.api_kb import search_kb
from kompas_mcp.config import ServerConfig
from kompas_mcp.doctor import run_doctor
from kompas_mcp.mock_backend import MockKompasBackend
from kompas_mcp.server import create_server


class TestKompasMcp(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.ws = Path(self._tmp.name).resolve()
        self.cfg = ServerConfig(mode="mock", workspace_root=self.ws, agent_dir=self.ws / ".kompas-agent")
        self.backend = MockKompasBackend(self.cfg)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_workspace_path_jail(self) -> None:
        safe = self.cfg.resolve_safe_path("exports/part.step")
        self.assertEqual(safe, (self.ws / "exports" / "part.step").resolve())

        with self.assertRaises(PermissionError):
            self.cfg.resolve_safe_path("../escape.step")

    def test_batch_script_flange_and_verify(self) -> None:
        script = """
D_OUT = 100.0
D_IN = 40.0
THICK = 12.0

k.new_part("Фланец_тест")
sk = k.sketch("XOY", name="Эскиз_тело")
sk.circle(0, 0, D_OUT / 2)
sk.circle(0, 0, D_IN / 2)
k.extrude(sk.finish(), depth=THICK, name="Основание")
k.set_var("D_out", D_OUT)
k.set_var("Thick", THICK)
k.rebuild()
result = k.verify(expected_size=[100.0, 100.0, 12.0], tolerance_mm=0.1)
"""
        res = self.backend.run_script(script)
        self.assertTrue(res["ok"], res)
        self.assertTrue(res["result"]["ok"])
        self.assertEqual(res["result"]["bbox"]["size_mm"], [100.0, 100.0, 12.0])
        self.assertGreater(res["result"]["mass_kg"], 0.5)
        self.assertEqual(res["state"]["variables"]["D_out"], 100.0)

        # Проверка провала по габаритам при неверном ТЗ
        bad_verify = self.backend.verify(expected_size=[200.0, 100.0, 12.0], tolerance_mm=0.5)
        self.assertFalse(bad_verify["ok"])

    def test_script_sandbox_blocks_dangerous_code(self) -> None:
        res_imp = self.backend.run_script("import subprocess\nprint('oops')")
        self.assertFalse(res_imp["ok"])
        self.assertIn("заблокирован", res_imp["error"])

        res_open = self.backend.run_script("open('secret.txt', 'w')")
        self.assertFalse(res_open["ok"])
        self.assertIn("заблокирован", res_open["error"])

    def test_render_view_creates_valid_png(self) -> None:
        self.backend.new_part("Куб")
        sk = self.backend.sketch("XOY")
        sk.rect(0, 0, 20, 20)
        self.backend.extrude(sk.finish(), depth=20)

        out = self.backend.render_view(".kompas-agent/renders/test.png")
        self.assertTrue(out["ok"])
        png_path = Path(out["path"])
        self.assertTrue(png_path.exists())
        self.assertTrue(png_path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))

    def test_export_file(self) -> None:
        self.backend.new_part("Деталь_экспорт")
        out = self.backend.export(".kompas-agent/exports/demo.step", fmt="step")
        self.assertTrue(out["ok"])
        exported = Path(out["path"])
        self.assertTrue(exported.exists())
        data = json.loads(exported.read_text(encoding="utf-8"))
        self.assertEqual(data["format"], "step")

    def test_doctor_saves_profile(self) -> None:
        report = run_doctor(workspace_root=self.ws, save_profile=True)
        self.assertIn("python", report)
        self.assertIn("kompas", report)
        profile_file = self.ws / ".kompas-agent" / "env-profile.json"
        self.assertTrue(profile_file.exists())

    def test_search_kb(self) -> None:
        hits = search_kb("выдавливание эскиз", limit=3)
        self.assertGreaterEqual(len(hits), 1)
        self.assertIn("snippet", hits[0])

    def test_mcp_server_registers_7_tools(self) -> None:
        server = create_server(self.cfg)
        tools = list(server._tool_manager._tools.keys())
        expected = {
            "inspect_environment",
            "get_state",
            "run_script",
            "verify_model",
            "render_view",
            "export_file",
            "search_api",
        }
        self.assertEqual(set(tools), expected)


if __name__ == "__main__":
    unittest.main()

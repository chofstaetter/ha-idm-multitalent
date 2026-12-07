"""Unit and async loopback tests for custom_components/idm_multitalent."""

from __future__ import annotations

import asyncio
import json
import py_compile
import sys
import types
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
COMP_DIR = REPO_ROOT / "custom_components" / "idm_multitalent"

# Allow importing protocol.py & client.py without homeassistant installed locally
_pkg = types.ModuleType("idm_multitalent")
_pkg.__path__ = [str(COMP_DIR)]
sys.modules.setdefault("idm_multitalent", _pkg)

from idm_multitalent.client import IdmMultitalentClient  # noqa: E402
from idm_multitalent.protocol import (  # noqa: E402
    FrameParser,
    build_frame,
    build_multi_block_request_frame,
    build_set_value_frame,
    classify_reply,
    load_firmware_definitions,
)


def _ascii_hex(text: str) -> str:
    return text.encode("ascii").hex().upper()


class TestHaComponentIntegrity(unittest.TestCase):
    def test_all_python_files_compile_and_json_valid(self) -> None:
        py_files = sorted(COMP_DIR.glob("*.py"))
        self.assertGreaterEqual(len(py_files), 10)
        for pyf in py_files:
            py_compile.compile(str(pyf), doraise=True)

        for jf in (
            COMP_DIR / "manifest.json",
            COMP_DIR / "strings.json",
            COMP_DIR / "translations" / "de.json",
            COMP_DIR / "translations" / "en.json",
        ):
            data = json.loads(jf.read_text(encoding="utf-8"))
            self.assertIsInstance(data, dict)
            if jf.name != "manifest.json":
                self.assertIn("reconfigure", data["config"]["step"])
                self.assertIn("reconfigure_successful", data["config"]["abort"])

        cf_src = (COMP_DIR / "config_flow.py").read_text(encoding="utf-8")
        self.assertIn("async def async_step_reconfigure(", cf_src)
        self.assertIn("async_update_reload_and_abort(", cf_src)

        manifest = json.loads((COMP_DIR / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["domain"], "idm_multitalent")
        self.assertTrue(manifest["config_flow"])
        self.assertEqual(manifest["requirements"], [])
        # hassfest requires domain, name, then alphabetically sorted keys
        keys = list(manifest.keys())
        self.assertEqual(keys[:2], ["domain", "name"])
        self.assertEqual(keys[2:], sorted(keys[2:]))

    def test_set_value_frame_encoding_and_validation(self) -> None:
        defs = load_firmware_definitions()
        sh = defs["S_H726100"]

        # Heizkreis-A.Nenntemperatur: fn=6, len=2, factor=1, min=5, max=35
        meta = sh.validate_write("Heizkreis-A.Nenntemperatur", 22)
        self.assertEqual(meta.function, 6)
        frame = build_set_value_frame(meta.function, 22, meta.length, meta.factor)
        self.assertIn(b"01610600011600\x03", frame)

        # Warmwasser.Betriebsart: fn=23 (0x17), len=1, factor=1, min=0, max=2
        meta_ww = sh.validate_write("Warmwasser.Betriebsart", 1)
        frame_ww = build_set_value_frame(meta_ww.function, 1, meta_ww.length, meta_ww.factor)
        self.assertIn(b"016117000101\x03", frame_ww)

        # Heizkreis-A.Kennlinie: fn=5, len=2, factor=1, min=1, max=20 (live verified!)
        meta_kl = sh.validate_write("Heizkreis-A.Kennlinie", 4)
        self.assertEqual(meta_kl.function, 5)
        frame_kl = build_set_value_frame(meta_kl.function, 4, meta_kl.length, meta_kl.factor)
        self.assertIn(b"01610500010400\x03", frame_kl)
        with self.assertRaises(ValueError):
            sh.validate_write("Heizkreis-A.Kennlinie", 0)

        # Out of range rejected
        with self.assertRaises(ValueError):
            sh.validate_write("Warmwasser.Sollwert", 99)

        # Read-only rejected
        with self.assertRaises(ValueError):
            sh.validate_write("Heizung.Aussentemperatur", 10)

    def test_multi_block_reply_parsing_real_capture(self) -> None:
        defs = load_firmware_definitions()
        sh = defs["S_H726100"]
        # Real payload captured from an S_H726100 Multitalent 002 controller
        payload = (
            "01F200"
            "0A000000002D00"
            "0B000001002B3B12060CEA07"
            "0C0000FEFF24002E001D000A001A001900D70000001A0000001E003B010500000000000A000A0000000000"
            "0D0000000000000000000000000000"
        )
        parsed, err = sh.parse_data_reply(payload)
        self.assertIsNone(err)
        self.assertEqual(set(parsed.keys()), {"0A", "0B", "0C", "0D"})
        self.assertEqual(parsed["0B"]["Zeit.Jahr"], 2026)
        self.assertEqual(parsed["0C"]["Heizung.Aussentemperatur"], -2)
        self.assertEqual(parsed["0C"]["Warmwasser.Speichertemperatur"], 46)
        self.assertEqual(parsed["0C"]["Heizkreis-A.Raumtemperatur"], 21.5)
        self.assertEqual(parsed["0C"]["Waermepumpe.HGTemperatur"], 31.5)
        self.assertEqual(parsed["0D"]["Stoerungen.Hochdruckwarnung"], 0)

    def test_multi_block_request_and_ack(self) -> None:
        req = build_multi_block_request_frame(["07", "0B", "0C", "0D"])
        self.assertIn(b"017107000B000C000D00\x03", req)
        self.assertEqual(classify_reply("01F100000000").kind, "REQ_OK")
        self.assertEqual(classify_reply("01E100").kind, "SET_OK")

    def test_async_client_double_write_and_sensor_poll(self) -> None:
        async def _run() -> None:
            received_payloads: list[str] = []

            async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
                parser = FrameParser()
                content_step = 0
                try:
                    while True:
                        chunk = await reader.read(1024)
                        if not chunk:
                            break
                        for frame in parser.feed(chunk):
                            p = frame.payload
                            received_payloads.append(p)
                            if p == "0160":
                                writer.write(build_frame("01E0" + _ascii_hex("S_H726100")))
                            elif p.startswith("0171"):
                                writer.write(build_frame("01F100000000"))
                            elif p == "0172":
                                content_step += 1
                                if content_step == 1:
                                    writer.write(build_frame("01F201"))
                                else:
                                    b07 = "07" + "00" * 36
                                    b0b = "0B000001002B3B12060CEA07"
                                    b0c = "0C0000FEFF24002E001D000A001A001900D70000001A0000001E003B010500000000000A000A0000000000"
                                    b0d = "0D" + "00" * 14
                                    writer.write(build_frame("01F200" + b07 + b0b + b0c + b0d))
                            elif p.startswith("0161"):
                                writer.write(build_frame("01E100"))
                            await writer.drain()
                finally:
                    writer.close()

            server = await asyncio.start_server(handle, "127.0.0.1", 0)
            port = server.sockets[0].getsockname()[1]
            async with server:
                client = IdmMultitalentClient("127.0.0.1", port, timeout=3.0)
                try:
                    fw = await client.async_connect_and_init()
                    self.assertEqual(fw, "S_H726100")

                    sensors = await client.async_poll_blocks("sensor")
                    self.assertEqual(sensors["Heizung.Aussentemperatur"], -2)
                    self.assertEqual(sensors["Warmwasser.Speichertemperatur"], 46)

                    await client.async_write_value("Heizkreis-A.Nenntemperatur", 23)
                    writes = [p for p in received_payloads if p.startswith("0161")]
                    self.assertEqual(writes, ["01610600011700", "01610600011700"])
                finally:
                    await client.async_close()

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()

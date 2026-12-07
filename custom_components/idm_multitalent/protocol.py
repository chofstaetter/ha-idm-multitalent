"""Wire protocol implementation for iDM Multitalent 002 (pure Python stdlib).

Implements framing, checksum verification, single- and multi-block decoding,
and range-checked write frames (0161) matching zloe/ioBroker.idm-multitalent_002.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SOH = 0x01
ETX = 0x03
EOT = 0x04

MAX_FRAME_LENGTH = 1024
DATABLOCKS_DIR = Path(__file__).resolve().parent / "datablocks"


@dataclass(frozen=True)
class ParsedFrame:
    """Decoded SOH..ETX<chk>EOT frame."""

    payload: str
    checksum_rx: str
    checksum_calc: int
    checksum_ok: bool
    raw_bytes: bytes


@dataclass(frozen=True)
class ReplyInfo:
    """Classified protocol reply."""

    kind: str  # INIT_OK, REQ_OK, REQ_REJECTED, SET_OK, SET_ERROR, NOT_READY, DATA_OK, DATA_ERROR, UNKNOWN
    payload: str
    version: str | None = None
    block: str | None = None
    block_data_hex: str | None = None


@dataclass(frozen=True)
class FieldMeta:
    """Metadata for a single named register in a firmware definition."""

    statename: str
    block: str
    field: str
    description: str
    length: int
    factor: float
    writable: bool
    function: int
    unit: str
    min_val: float | None
    max_val: float | None


def calc_checksum(payload: str) -> int:
    """XOR over ASCII codes of payload."""
    checksum = 0
    for ch in payload:
        checksum ^= ord(ch)
    return checksum


def format_checksum(checksum: int) -> str:
    return f"{max(0, checksum):03d}"


def build_frame(payload: str) -> bytes:
    payload_ascii = payload.encode("ascii")
    chk_ascii = format_checksum(calc_checksum(payload)).encode("ascii")
    return bytes([SOH]) + payload_ascii + bytes([ETX]) + chk_ascii + bytes([EOT])


def build_init_frame() -> bytes:
    return build_frame("0160")


def build_block_request_frame(block_hex: str) -> bytes:
    block = block_hex.strip().upper()
    if len(block) != 2:
        raise ValueError(f"Invalid block id: {block_hex!r}")
    int(block, 16)
    return build_frame(f"0171{block}00")


def build_multi_block_request_frame(blocks: list[str]) -> bytes:
    if not blocks:
        raise ValueError("blocks must not be empty")
    parts: list[str] = []
    for block_hex in blocks:
        block = block_hex.strip().upper()
        if len(block) != 2:
            raise ValueError(f"Invalid block id: {block_hex!r}")
        int(block, 16)
        parts.append(f"{block}00")
    return build_frame("0171" + "".join(parts))


def build_data_content_frame() -> bytes:
    return build_frame("0172")


def encode_word_le(word: int) -> str:
    """Encode signed/unsigned 16-bit integer as 4-char Little-Endian hex."""
    val = int(word) & 0xFFFF
    return f"{val & 0xFF:02X}{(val >> 8) & 0xFF:02X}"


def encode_value_le(raw_int: int, size: int) -> str:
    """Encode 1- or 2-byte signed/unsigned integer as Little-Endian hex."""
    if size == 1:
        return f"{int(raw_int) & 0xFF:02X}"
    if size == 2:
        return encode_word_le(raw_int)
    raise ValueError(f"Unsupported field byte size: {size}")


def build_set_value_frame(
    function_id: int,
    value: float | int,
    size: int,
    factor: float,
) -> bytes:
    """Build 0161 set-value frame matching zloe/ioBroker.idm-multitalent_002."""
    if function_id < 0:
        raise ValueError(f"Invalid function_id for write: {function_id}")
    scaled = value / factor if factor != 0 else value
    raw_int = round(scaled)
    payload = f"0161{encode_word_le(function_id)}01{encode_value_le(raw_int, size)}"
    return build_frame(payload)


def parse_uint8(hex2: str) -> int:
    return int(hex2[:2], 16)


def parse_int16_le(hex4: str) -> int:
    val = int(hex4[0:2], 16) + 256 * int(hex4[2:4], 16)
    if val > 32767:
        val -= 65536
    return val


def decode_hex_ascii(hex_str: str) -> str:
    chars: list[str] = []
    usable = len(hex_str) - (len(hex_str) % 2)
    for i in range(0, usable, 2):
        code = int(hex_str[i : i + 2], 16)
        if code == 0:
            continue
        chars.append(chr(code) if 32 <= code <= 126 else "?")
    return "".join(chars)


class FrameParser:
    """Incremental byte-stream parser for SOH..ETX<chk>EOT frames."""

    def __init__(self) -> None:
        self._state = 0
        self._payload: list[str] = []
        self._chk: list[str] = []
        self._raw = bytearray()

    def reset(self) -> None:
        self._state = 0
        self._payload.clear()
        self._chk.clear()
        self._raw.clear()

    def feed(self, data: bytes) -> list[ParsedFrame]:
        frames: list[ParsedFrame] = []
        for b in data:
            if self._state == 0:
                if b == SOH:
                    self._state = 1
                    self._payload.clear()
                    self._chk.clear()
                    self._raw = bytearray([b])
                elif b == EOT:
                    continue
            elif self._state == 1:
                if b == SOH:
                    self._payload.clear()
                    self._chk.clear()
                    self._raw = bytearray([b])
                elif b == ETX:
                    self._raw.append(b)
                    self._state = 2
                elif b == EOT:
                    self.reset()
                else:
                    self._raw.append(b)
                    self._payload.append(chr(b))
                    if len(self._payload) > MAX_FRAME_LENGTH:
                        self.reset()
            elif self._state == 2:
                if b == SOH:
                    self._state = 1
                    self._payload.clear()
                    self._chk.clear()
                    self._raw = bytearray([b])
                elif b == ETX:
                    self.reset()
                elif b == EOT:
                    self._raw.append(b)
                    payload = "".join(self._payload)
                    chk_rx = "".join(self._chk)
                    chk_calc = calc_checksum(payload)
                    chk_ok = len(chk_rx) == 3 and chk_rx.isdigit() and int(chk_rx, 10) == chk_calc
                    frames.append(
                        ParsedFrame(
                            payload=payload,
                            checksum_rx=chk_rx,
                            checksum_calc=chk_calc,
                            checksum_ok=chk_ok,
                            raw_bytes=bytes(self._raw),
                        )
                    )
                    self.reset()
                else:
                    self._raw.append(b)
                    self._chk.append(chr(b))
                    if len(self._chk) > 8:
                        self.reset()
        return frames


def classify_reply(payload: str) -> ReplyInfo:
    p = payload.upper()
    if len(p) < 4:
        return ReplyInfo(kind="UNKNOWN", payload=p)
    if p.startswith("01E0"):
        return ReplyInfo(kind="INIT_OK", payload=p, version=decode_hex_ascii(p[4:]))
    if p.startswith("01F100"):
        return ReplyInfo(kind="REQ_OK", payload=p)
    if p.startswith("01F1"):
        return ReplyInfo(kind="REQ_REJECTED", payload=p)
    if p.startswith("01E100"):
        return ReplyInfo(kind="SET_OK", payload=p)
    if p.startswith("01E1"):
        return ReplyInfo(kind="SET_ERROR", payload=p)
    if p.startswith("01F201"):
        return ReplyInfo(kind="NOT_READY", payload=p)
    if p.startswith("01F200") and len(p) >= 8:
        return ReplyInfo(kind="DATA_OK", payload=p, block=p[6:8], block_data_hex=p[8:])
    if p.startswith("01F2"):
        return ReplyInfo(kind="DATA_ERROR", payload=p)
    return ReplyInfo(kind="UNKNOWN", payload=p)


class FirmwareDefinition:
    """Loaded JSON datablock definitions for one firmware version."""

    def __init__(self, raw: dict[str, Any]) -> None:
        self.version: str = str(raw["version"])
        self.sensor_blocks: list[str] = [b.upper() for b in raw.get("sensorBlocks", [])]
        self.settings_blocks: list[str] = [b.upper() for b in raw.get("settingsBlocks", [])]
        self.speed: int = int(raw.get("speed", 100))
        self.blocks: dict[str, list[dict[str, Any]]] = {}
        self.wire_lengths: dict[str, int] = {}
        self.fields_by_statename: dict[str, FieldMeta] = {}

        for b_entry in raw.get("data_blocks", []):
            bnum = str(b_entry["block_number"]).upper()
            defn = list(b_entry.get("definition", []))
            self.blocks[bnum] = defn
            if isinstance(b_entry.get("wireLength"), int):
                self.wire_lengths[bnum] = int(b_entry["wireLength"])
            for f in defn:
                sname = str(f.get("statename", "") or "")
                if not sname:
                    continue
                self.fields_by_statename[sname] = FieldMeta(
                    statename=sname,
                    block=bnum,
                    field=str(f.get("field", "")),
                    description=str(f.get("description", "")),
                    length=int(f.get("length", 2)),
                    factor=float(f.get("factor", 1)),
                    writable=bool(f.get("writable", False)),
                    function=int(f.get("function", -1)),
                    unit=str(f.get("unit", "")),
                    min_val=float(f["min"]) if "min" in f and f["min"] is not None else None,
                    max_val=float(f["max"]) if "max" in f and f["max"] is not None else None,
                )

    def supports_multi_block(self, blocks: list[str]) -> bool:
        return bool(blocks) and all(b.upper() in self.wire_lengths for b in blocks)

    def parse_block_data(self, block: str, data_hex: str) -> dict[str, float | int]:
        """Parse one single block payload (after block id) into statename -> value."""
        defn = self.blocks.get(block.upper())
        if not defn:
            return {}
        data = data_hex.upper()
        pos = 0
        values: dict[str, float | int] = {}
        for entry in defn:
            length = int(entry.get("length", 0))
            if length not in (1, 2):
                continue
            next_pos = pos + length * 2
            if len(data) < next_pos:
                break
            raw_hex = data[pos:next_pos]
            raw_val = parse_uint8(raw_hex) if length == 1 else parse_int16_le(raw_hex)
            factor = float(entry.get("factor", 1))
            sname = str(entry.get("statename", "") or "")
            if sname:
                values[sname] = raw_val if factor == 1 else round(raw_val * factor, 4)
            pos = next_pos
        return values

    def parse_data_reply(self, payload: str) -> tuple[dict[str, dict[str, float | int]], str | None]:
        """Parse a 01F200... reply (single-block or combined multi-block).

        Returns (blocks_parsed: {block_id: {statename: value}}, error_or_none).
        """
        p = payload.upper()
        if not p.startswith("01F200") or len(p) < 8:
            return {}, f"Invalid data reply: {p}"

        first_block = p[6:8]
        first_wl = self.wire_lengths.get(first_block)

        # If we have verified wireLengths, walk the full payload for 1..N blocks
        if first_wl is not None:
            parsed: dict[str, dict[str, float | int]] = {}
            pos = 6
            while pos < len(p):
                if len(p) - pos < 2:
                    return parsed, f"Trailing nibble(s) at offset {pos}"
                bnum = p[pos : pos + 2]
                pos += 2
                wl = self.wire_lengths.get(bnum)
                if wl is None:
                    return parsed, f"Unknown block {bnum} at offset {pos - 2}"
                end_pos = pos + wl * 2
                if len(p) < end_pos:
                    return parsed, f"Truncated block {bnum}: expected {wl}B, got {(len(p) - pos) // 2}B"
                bdata = p[pos:end_pos]
                pos = end_pos
                parsed[bnum] = self.parse_block_data(bnum, bdata)
            return parsed, None

        # Fallback: single-block reply (e.g. firmware without declared wireLength)
        return {first_block: self.parse_block_data(first_block, p[8:])}, None

    def validate_write(self, statename: str, value: float | int) -> FieldMeta:
        meta = self.fields_by_statename.get(statename)
        if meta is None:
            raise ValueError(f"Unknown register {statename!r} for firmware {self.version}")
        if not meta.writable or meta.function < 0:
            raise ValueError(f"Register {statename!r} is read-only")
        if meta.min_val is not None and value < meta.min_val:
            raise ValueError(f"Value {value} below minimum {meta.min_val} for {statename}")
        if meta.max_val is not None and value > meta.max_val:
            raise ValueError(f"Value {value} above maximum {meta.max_val} for {statename}")
        return meta


def load_firmware_definitions(datablocks_dir: Path = DATABLOCKS_DIR) -> dict[str, FirmwareDefinition]:
    """Load all bundled firmware JSON definitions keyed by version string."""
    defs: dict[str, FirmwareDefinition] = {}
    if not datablocks_dir.exists():
        return defs
    for path in sorted(datablocks_dir.glob("*.json")):
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(raw, dict) and isinstance(raw.get("version"), str):
            fd = FirmwareDefinition(raw)
            defs[fd.version] = fd
    return defs

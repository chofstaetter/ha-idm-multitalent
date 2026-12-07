"""Async TCP client for iDM Multitalent 002 over RS-422/Ethernet bridge."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from .protocol import (
    FirmwareDefinition,
    FrameParser,
    ParsedFrame,
    build_block_request_frame,
    build_data_content_frame,
    build_init_frame,
    build_multi_block_request_frame,
    build_set_value_frame,
    classify_reply,
    load_firmware_definitions,
)

_LOGGER = logging.getLogger(__name__)


class IdmConnectionError(Exception):
    """Raised when TCP connection or protocol exchange fails."""


class IdmProtocolError(Exception):
    """Raised when the controller returns an unexpected or corrupt reply."""


class IdmMultitalentClient:
    """Serialized async TCP client for one iDM Multitalent 002 heat pump."""

    def __init__(
        self,
        host: str,
        port: int = 8000,
        timeout: float = 4.0,
        definitions: dict[str, FirmwareDefinition] | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout
        self._definitions = definitions if definitions is not None else load_firmware_definitions()
        self._lock = asyncio.Lock()
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._parser = FrameParser()
        self.firmware_version: str | None = None
        self.firmware_def: FirmwareDefinition | None = None

    @property
    def connected(self) -> bool:
        return self._writer is not None and not self._writer.is_closing()

    async def async_close(self) -> None:
        async with self._lock:
            await self._close_locked()

    async def _close_locked(self) -> None:
        if self._writer is not None:
            try:
                self._writer.close()
                await asyncio.wait_for(self._writer.wait_closed(), timeout=1.0)
            except Exception:  # noqa: BLE001
                pass
            finally:
                self._writer = None
                self._reader = None
                self._parser.reset()

    async def _ensure_connected_locked(self) -> None:
        if self.connected:
            return
        try:
            self._reader, self._writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port),
                timeout=self.timeout,
            )
            self._parser.reset()
        except (OSError, asyncio.TimeoutError) as err:
            await self._close_locked()
            raise IdmConnectionError(f"Verbindung zu {self.host}:{self.port} fehlgeschlagen: {err}") from err

    async def _send_and_recv_locked(self, frame: bytes) -> ParsedFrame:
        await self._ensure_connected_locked()
        assert self._writer is not None and self._reader is not None
        self._parser.reset()
        try:
            self._writer.write(frame)
            await asyncio.wait_for(self._writer.drain(), timeout=self.timeout)
        except (OSError, asyncio.TimeoutError) as err:
            await self._close_locked()
            raise IdmConnectionError(f"Senden fehlgeschlagen: {err}") from err

        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.timeout
        while True:
            remaining = deadline - loop.time()
            if remaining <= 0:
                await self._close_locked()
                raise IdmConnectionError(f"Timeout nach {self.timeout:.1f}s auf Antwort der Wärmepumpe")
            try:
                chunk = await asyncio.wait_for(self._reader.read(4096), timeout=remaining)
            except asyncio.TimeoutError as err:
                await self._close_locked()
                raise IdmConnectionError(f"Timeout nach {self.timeout:.1f}s auf Antwort der Wärmepumpe") from err
            except OSError as err:
                await self._close_locked()
                raise IdmConnectionError(f"Lesefehler: {err}") from err

            if not chunk:
                await self._close_locked()
                raise IdmConnectionError("TCP-Verbindung von Gegenstelle geschlossen")

            frames = self._parser.feed(chunk)
            if frames:
                if not frames[0].checksum_ok:
                    raise IdmProtocolError(
                        f"Checksummen-Fehler: rx={frames[0].checksum_rx}, calc={frames[0].checksum_calc:03d}"
                    )
                return frames[0]

    async def _init_locked(self) -> str:
        frame = await self._send_and_recv_locked(build_init_frame())
        reply = classify_reply(frame.payload)
        if reply.kind != "INIT_OK" or not reply.version:
            raise IdmProtocolError(f"Unerwartete Init-Antwort: {frame.payload}")
        self.firmware_version = reply.version
        self.firmware_def = self._definitions.get(reply.version)
        if self.firmware_def is None:
            raise IdmProtocolError(f"Unbekannte Firmware-Version: {reply.version}")
        return reply.version

    async def async_connect_and_init(self) -> str:
        """Connect (if needed) and read firmware version."""
        async with self._lock:
            return await self._init_locked()

    async def async_poll_blocks(self, group: str = "sensor") -> dict[str, float | int]:
        """Poll 'sensor' or 'settings' block group and return merged statename -> value."""
        async with self._lock:
            if self.firmware_def is None:
                await self._init_locked()
            assert self.firmware_def is not None

            blocks = (
                list(self.firmware_def.sensor_blocks)
                if group == "sensor"
                else list(self.firmware_def.settings_blocks)
            )
            if not blocks:
                return {}

            # Always start cleanly with 0160 init handshake (keeps controller state synced)
            await self._init_locked()

            if self.firmware_def.supports_multi_block(blocks):
                return await self._poll_multi_block_locked(blocks)
            return await self._poll_single_blocks_locked(blocks)

    async def _poll_multi_block_locked(self, blocks: list[str]) -> dict[str, float | int]:
        assert self.firmware_def is not None
        req_frame = build_multi_block_request_frame(blocks)
        ack = await self._send_and_recv_locked(req_frame)
        ack_info = classify_reply(ack.payload)
        if ack_info.kind != "REQ_OK":
            raise IdmProtocolError(f"Multi-Block-Anforderung abgelehnt: {ack.payload}")

        missing = set(blocks)
        collected: dict[str, dict[str, float | int]] = {}
        delay = 1.0
        max_reasks = 12

        for _ in range(max_reasks):
            await asyncio.sleep(delay)
            data_frame = await self._send_and_recv_locked(build_data_content_frame())
            info = classify_reply(data_frame.payload)
            if info.kind == "NOT_READY":
                delay = min(2.5, delay * 1.4)
                continue
            if info.kind != "DATA_OK":
                raise IdmProtocolError(f"Unerwartete Datenantwort: {data_frame.payload}")

            parsed_blocks, err = self.firmware_def.parse_data_reply(data_frame.payload)
            if err:
                _LOGGER.warning("Multi-Block Parse-Hinweis: %s (payload=%s)", err, data_frame.payload)
            newly_found = 0
            for bnum, bvals in parsed_blocks.items():
                if bnum in missing:
                    missing.remove(bnum)
                    newly_found += 1
                collected[bnum] = bvals

            if not missing:
                break
            delay = 0.85 if newly_found > 0 else min(2.5, delay * 1.5)

        if missing:
            _LOGGER.warning("Multi-Block unvollständig, fehlende Blöcke: %s", sorted(missing))

        merged: dict[str, float | int] = {}
        for bnum in blocks:
            if bnum in collected:
                merged.update(collected[bnum])
        return merged

    async def _poll_single_blocks_locked(self, blocks: list[str]) -> dict[str, float | int]:
        assert self.firmware_def is not None
        merged: dict[str, float | int] = {}
        for bnum in blocks:
            ack = await self._send_and_recv_locked(build_block_request_frame(bnum))
            ack_info = classify_reply(ack.payload)
            if ack_info.kind != "REQ_OK":
                _LOGGER.debug("Block %s abgelehnt: %s", bnum, ack.payload)
                continue

            delay = 0.75
            for _ in range(6):
                await asyncio.sleep(delay)
                data_frame = await self._send_and_recv_locked(build_data_content_frame())
                info = classify_reply(data_frame.payload)
                if info.kind == "NOT_READY":
                    delay = min(2.0, delay + 0.35)
                    continue
                if info.kind == "DATA_OK":
                    parsed_blocks, _ = self.firmware_def.parse_data_reply(data_frame.payload)
                    for vals in parsed_blocks.values():
                        merged.update(vals)
                break
        return merged

    async def async_write_value(self, statename: str, value: float | int) -> None:
        """Write a validated writable register using zloe's double-write sequence."""
        async with self._lock:
            if self.firmware_def is None:
                await self._init_locked()
            assert self.firmware_def is not None

            meta = self.firmware_def.validate_write(statename, value)
            frame = build_set_value_frame(meta.function, value, meta.length, meta.factor)

            _LOGGER.info(
                "Schreibe iDM-Register %s (fn=%d) = %s (len=%d, factor=%s)",
                statename,
                meta.function,
                value,
                meta.length,
                meta.factor,
            )

            # 1. Clean Init handshake
            await self._init_locked()
            await asyncio.sleep(0.25)

            # 2. First 0161 write
            ack1 = await self._send_and_recv_locked(frame)
            if classify_reply(ack1.payload).kind != "SET_OK":
                raise IdmProtocolError(f"Schreibbefehl #1 abgelehnt ({statename}={value}): {ack1.payload}")

            # 3. Second 0161 write after 1.0s (required by Multitalent 002 to commit)
            await asyncio.sleep(1.0)
            ack2 = await self._send_and_recv_locked(frame)
            if classify_reply(ack2.payload).kind != "SET_OK":
                raise IdmProtocolError(f"Schreibbefehl #2 abgelehnt ({statename}={value}): {ack2.payload}")

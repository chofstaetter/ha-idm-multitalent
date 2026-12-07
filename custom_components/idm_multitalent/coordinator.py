"""DataUpdateCoordinator for iDM Multitalent 002."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import IdmConnectionError, IdmMultitalentClient, IdmProtocolError
from .const import (
    CONF_ALLOW_WRITE,
    CONF_ROOM_SENSOR,
    CONF_SCAN_INTERVAL,
    DEFAULT_ALLOW_WRITE,
    DEFAULT_ROOM_SENSOR,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SETTINGS_EVERY_N_POLLS,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


@dataclass
class IdmSnapshot:
    """Combined sensor + settings snapshot from the heat pump."""

    firmware: str
    values: dict[str, float | int] = field(default_factory=dict)

    @property
    def wp_time_str(self) -> str | None:
        v = self.values
        try:
            year = int(v["Zeit.Jahr"])
            month = int(v["Zeit.Monat"])
            day = int(v["Zeit.Tag"])
            hour = int(v["Zeit.Stunde"])
            minute = int(v["Zeit.Minute"])
            second = int(v["Zeit.Sekunde"])
        except (KeyError, ValueError, TypeError):
            return None
        if year < 2000 or not (1 <= month <= 12) or not (1 <= day <= 31):
            return None
        return f"{year:04d}-{month:02d}-{day:02d} {hour:02d}:{minute:02d}:{second:02d}"


class IdmDataUpdateCoordinator(DataUpdateCoordinator[IdmSnapshot]):
    """Coordinates periodic sensor/settings polls and serialized writes."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: IdmMultitalentClient,
    ) -> None:
        self.client = client
        self._poll_counter = 0
        self._cached_settings: dict[str, float | int] = {}
        self._force_settings_refresh = True

        scan_interval = int(
            entry.options.get(
                CONF_SCAN_INTERVAL,
                entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
            )
        )
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{entry.entry_id}",
            update_interval=timedelta(seconds=max(10, scan_interval)),
            config_entry=entry,
        )

    @property
    def room_sensor_entity_id(self) -> str:
        return str(
            self.config_entry.options.get(
                CONF_ROOM_SENSOR,
                self.config_entry.data.get(CONF_ROOM_SENSOR, DEFAULT_ROOM_SENSOR),
            )
            or ""
        ).strip()

    @property
    def allow_write(self) -> bool:
        return bool(
            self.config_entry.options.get(
                CONF_ALLOW_WRITE,
                self.config_entry.data.get(CONF_ALLOW_WRITE, DEFAULT_ALLOW_WRITE),
            )
        )

    async def _async_update_data(self) -> IdmSnapshot:
        try:
            sensors = await self.client.async_poll_blocks("sensor")
            need_settings = (
                self._force_settings_refresh
                or not self._cached_settings
                or (self._poll_counter % DEFAULT_SETTINGS_EVERY_N_POLLS == 0)
            )
            if need_settings:
                self._cached_settings = await self.client.async_poll_blocks("settings")
                self._force_settings_refresh = False

            self._poll_counter += 1
            merged: dict[str, float | int] = {}
            merged.update(self._cached_settings)
            merged.update(sensors)
            return IdmSnapshot(
                firmware=self.client.firmware_version or "unknown",
                values=merged,
            )
        except (IdmConnectionError, IdmProtocolError, OSError) as err:
            raise UpdateFailed(f"iDM Wärmepumpe nicht erreichbar: {err}") from err

    async def async_write_register(self, statename: str, value: float | int) -> None:
        """Write a setting to the heat pump and immediately refresh settings."""
        if not self.allow_write:
            raise HomeAssistantError(
                "Schreibzugriff ist in den Integrations-Optionen deaktiviert (nur lesend)."
            )
        try:
            await self.client.async_write_value(statename, value)
        except (IdmConnectionError, IdmProtocolError, ValueError) as err:
            raise HomeAssistantError(f"Schreiben von {statename}={value} fehlgeschlagen: {err}") from err

        self._force_settings_refresh = True
        await self.async_request_refresh()

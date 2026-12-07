"""Shared base entity for iDM Multitalent 002."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_HOST, CONF_PORT, DOMAIN
from .coordinator import IdmDataUpdateCoordinator


class IdmEntity(CoordinatorEntity[IdmDataUpdateCoordinator]):
    """Base entity grouping all iDM entities under one Home Assistant device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: IdmDataUpdateCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        host = entry.data.get(CONF_HOST, "")
        port = entry.data.get(CONF_PORT, 8000)
        fw = coordinator.data.firmware if coordinator.data else (coordinator.client.firmware_version or "S_H726100")

        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="iDM Wärmepumpe",
            manufacturer="iDM Energiesysteme",
            model=f"Multitalent 002 ({host}:{port})",
            sw_version=fw,
        )

    def _get_val(self, statename: str) -> float | int | None:
        if not self.coordinator.data:
            return None
        return self.coordinator.data.values.get(statename)

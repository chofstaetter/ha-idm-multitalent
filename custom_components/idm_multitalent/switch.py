"""Switch platform for iDM Multitalent 002."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import IdmDataUpdateCoordinator
from .entity import IdmEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: IdmDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([IdmWarmwasserVorrangSwitch(coordinator)])


class IdmWarmwasserVorrangSwitch(IdmEntity, SwitchEntity):
    """Toggle domestic hot water priority (Warmwasser.Vorrangschaltung)."""

    _attr_name = "Warmwasser Vorrangschaltung"
    _attr_icon = "mdi:water-check"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: IdmDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "switch_warmwasser_vorrang")

    @property
    def is_on(self) -> bool | None:
        val = self._get_val("Warmwasser.Vorrangschaltung")
        if val is None:
            return None
        return bool(int(val))

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_write_register("Warmwasser.Vorrangschaltung", 1)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_write_register("Warmwasser.Vorrangschaltung", 0)

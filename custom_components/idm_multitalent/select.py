"""Select platform (operating modes) for iDM Multitalent 002."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    DOMAIN,
    HKA_MODE_INT_TO_KEY,
    HKA_MODE_KEY_TO_INT,
    WW_MODE_INT_TO_KEY,
    WW_MODE_KEY_TO_INT,
)
from .coordinator import IdmDataUpdateCoordinator
from .entity import IdmEntity


@dataclass(frozen=True, kw_only=True)
class IdmSelectDescription(SelectEntityDescription):
    """Describes an enum operating mode register."""

    statename: str
    int_to_key: dict[int, str]
    key_to_int: dict[str, int]


SELECT_DESCRIPTIONS: tuple[IdmSelectDescription, ...] = (
    IdmSelectDescription(
        key="hka_betriebsart",
        name="Heizkreis A Betriebsart",
        statename="Heizkreis-A.Betriebsart",
        options=list(HKA_MODE_INT_TO_KEY.values()),
        int_to_key=HKA_MODE_INT_TO_KEY,
        key_to_int=HKA_MODE_KEY_TO_INT,
        icon="mdi:radiator",
    ),
    IdmSelectDescription(
        key="warmwasser_betriebsart",
        name="Warmwasser Betriebsart",
        statename="Warmwasser.Betriebsart",
        options=list(WW_MODE_INT_TO_KEY.values()),
        int_to_key=WW_MODE_INT_TO_KEY,
        key_to_int=WW_MODE_KEY_TO_INT,
        icon="mdi:water-boiler",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: IdmDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        IdmSelectEntity(coordinator, desc) for desc in SELECT_DESCRIPTIONS
    )


class IdmSelectEntity(IdmEntity, SelectEntity):
    """Represents a selectable operating mode register."""

    entity_description: IdmSelectDescription

    def __init__(
        self,
        coordinator: IdmDataUpdateCoordinator,
        description: IdmSelectDescription,
    ) -> None:
        super().__init__(coordinator, f"select_{description.key}")
        self.entity_description = description

    @property
    def current_option(self) -> str | None:
        val = self._get_val(self.entity_description.statename)
        if val is None:
            return None
        return self.entity_description.int_to_key.get(int(val))

    async def async_select_option(self, option: str) -> None:
        raw_code = self.entity_description.key_to_int[option]
        await self.coordinator.async_write_register(
            self.entity_description.statename, raw_code
        )

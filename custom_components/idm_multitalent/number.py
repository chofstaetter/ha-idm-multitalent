"""Number platform (writable setpoints) for iDM Multitalent 002."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberEntityDescription, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import IdmDataUpdateCoordinator
from .entity import IdmEntity


@dataclass(frozen=True, kw_only=True)
class IdmNumberDescription(NumberEntityDescription):
    """Describes a writable numeric iDM setpoint."""

    statename: str


NUMBER_DESCRIPTIONS: tuple[IdmNumberDescription, ...] = (
    IdmNumberDescription(
        key="warmwasser_sollwert",
        name="Warmwasser Sollwert",
        statename="Warmwasser.Sollwert",
        device_class=NumberDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        native_min_value=35.0,
        native_max_value=60.0,
        native_step=1.0,
        mode=NumberMode.BOX,
        icon="mdi:water-thermometer",
    ),
    IdmNumberDescription(
        key="hka_nenntemperatur",
        name="Heizkreis A Nenntemperatur (Tag)",
        statename="Heizkreis-A.Nenntemperatur",
        device_class=NumberDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        native_min_value=15.0,
        native_max_value=28.0,
        native_step=1.0,
        mode=NumberMode.BOX,
        icon="mdi:thermometer-high",
    ),
    IdmNumberDescription(
        key="hka_spartemperatur",
        name="Heizkreis A Spartemperatur (Nacht)",
        statename="Heizkreis-A.Spartemperatur",
        device_class=NumberDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        native_min_value=12.0,
        native_max_value=24.0,
        native_step=1.0,
        mode=NumberMode.BOX,
        icon="mdi:thermometer-low",
    ),
    IdmNumberDescription(
        key="hka_kennlinie",
        name="Heizkreis A Kennlinie",
        statename="Heizkreis-A.Kennlinie",
        native_min_value=1.0,
        native_max_value=20.0,
        native_step=1.0,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        icon="mdi:chart-bell-curve-cumulative",
    ),
    IdmNumberDescription(
        key="sommer_winter_umschalt",
        name="Sommer-Winter-Umschalttemperatur",
        statename="Heizung.SommerWinterUmschaltTemp",
        device_class=NumberDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        native_min_value=5.0,
        native_max_value=25.0,
        native_step=1.0,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        icon="mdi:sun-snowflake-variant",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: IdmDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        IdmNumberEntity(coordinator, desc) for desc in NUMBER_DESCRIPTIONS
    )


class IdmNumberEntity(IdmEntity, NumberEntity):
    """Represents a writable numeric register on the iDM heat pump."""

    entity_description: IdmNumberDescription

    def __init__(
        self,
        coordinator: IdmDataUpdateCoordinator,
        description: IdmNumberDescription,
    ) -> None:
        super().__init__(coordinator, f"number_{description.key}")
        self.entity_description = description

    @property
    def native_value(self) -> float | None:
        val = self._get_val(self.entity_description.statename)
        return float(val) if val is not None else None

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_write_register(
            self.entity_description.statename, round(value)
        )

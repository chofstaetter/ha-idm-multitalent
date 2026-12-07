"""Sensor platform for iDM Multitalent 002."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, PERCENTAGE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import IdmDataUpdateCoordinator, IdmSnapshot
from .entity import IdmEntity


@dataclass(frozen=True, kw_only=True)
class IdmSensorDescription(SensorEntityDescription):
    """Describes an iDM sensor entity."""

    statename: str | None = None
    value_fn: Callable[[IdmSnapshot], float | int | str | None] | None = None


def _triac_pct(statename: str) -> Callable[[IdmSnapshot], float | None]:
    def _extract(snap: IdmSnapshot) -> float | None:
        val = snap.values.get(statename)
        if val is None:
            return None
        return round(float(val) / 100.0, 1)

    return _extract


SENSOR_DESCRIPTIONS: tuple[IdmSensorDescription, ...] = (
    IdmSensorDescription(
        key="aussentemperatur",
        name="Außentemperatur",
        statename="Heizung.Aussentemperatur",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
    ),
    IdmSensorDescription(
        key="speichertemperatur",
        name="Speichertemperatur",
        statename="Warmwasser.Speichertemperatur",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        icon="mdi:water-boiler",
    ),
    IdmSensorDescription(
        key="zapftemperatur",
        name="Zapftemperatur",
        statename="Warmwasser.Zapftemperatur",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        icon="mdi:faucet",
    ),
    IdmSensorDescription(
        key="wp_vorlauf",
        name="WP-Vorlauf",
        statename="Waermepumpe.Vorlauftemperatur",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
    ),
    IdmSensorDescription(
        key="wp_ruecklauf",
        name="WP-Rücklauf",
        statename="Waermepumpe.Ruecklauftemperatur",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
    ),
    IdmSensorDescription(
        key="vorlauf_hka",
        name="Vorlauf Heizkreis A",
        statename="Heizkreis-A.Vorlauftemperatur",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
    ),
    IdmSensorDescription(
        key="soll_vorlauf_hka",
        name="Soll-Vorlauf Heizkreis A",
        statename="Heizkreis-A.SollVorlauftemperatur",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        icon="mdi:thermometer-chevron-up",
    ),
    IdmSensorDescription(
        key="raumtemperatur_bedienteil",
        name="Raumtemperatur Bedienteil",
        statename="Heizkreis-A.Raumtemperatur",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    IdmSensorDescription(
        key="heissgastemperatur",
        name="Heißgastemperatur",
        statename="Waermepumpe.HGTemperatur",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        icon="mdi:fire",
    ),
    IdmSensorDescription(
        key="sole_austritt",
        name="Sole-Austrittstemperatur",
        statename="Waermepumpe.SoleTemperatur",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        icon="mdi:snowflake-thermometer",
    ),
    IdmSensorDescription(
        key="ladepumpe_prozent",
        name="Ladepumpe Leistung",
        value_fn=_triac_pct("Status.Triac2-Ladepumpe"),
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        icon="mdi:pump",
    ),
    IdmSensorDescription(
        key="pumpe_hka_prozent",
        name="Pumpe Heizkreis A Leistung",
        value_fn=_triac_pct("Status.Triac3-Pumpe-HK-A"),
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        icon="mdi:pump",
    ),
    IdmSensorDescription(
        key="plattentauscherpumpe_prozent",
        name="Plattentauscherpumpe Leistung",
        value_fn=_triac_pct("Status.Triac1-PlattenTauscherWW"),
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        icon="mdi:pump",
    ),
    IdmSensorDescription(
        key="kennlinie_hka",
        name="Heizkreis A Kennlinie",
        statename="Heizkreis-A.Kennlinie",
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:chart-bell-curve-cumulative",
    ),
    IdmSensorDescription(
        key="wp_uhrzeit",
        name="Steuerungs-Uhrzeit",
        value_fn=lambda snap: snap.wp_time_str,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:clock-outline",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: IdmDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        IdmSensorEntity(coordinator, desc) for desc in SENSOR_DESCRIPTIONS
    )


class IdmSensorEntity(IdmEntity, SensorEntity):
    """Represents a numeric or diagnostic iDM sensor."""

    entity_description: IdmSensorDescription

    def __init__(
        self,
        coordinator: IdmDataUpdateCoordinator,
        description: IdmSensorDescription,
    ) -> None:
        super().__init__(coordinator, f"sensor_{description.key}")
        self.entity_description = description

    @property
    def native_value(self) -> float | int | str | None:
        if not self.coordinator.data:
            return None
        if self.entity_description.value_fn is not None:
            return self.entity_description.value_fn(self.coordinator.data)
        if self.entity_description.statename:
            return self.coordinator.data.values.get(self.entity_description.statename)
        return None

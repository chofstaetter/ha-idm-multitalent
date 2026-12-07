"""Binary sensor platform for iDM Multitalent 002 relays and fault flags."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import IdmDataUpdateCoordinator
from .entity import IdmEntity


@dataclass(frozen=True, kw_only=True)
class IdmBinarySensorDescription(BinarySensorEntityDescription):
    """Describes an iDM binary sensor entity."""

    statename: str


BINARY_SENSOR_DESCRIPTIONS: tuple[IdmBinarySensorDescription, ...] = (
    IdmBinarySensorDescription(
        key="kompressor_stufe_1",
        name="Kompressor Stufe 1",
        statename="Status.Relais02-WP-Stufe-1",
        device_class=BinarySensorDeviceClass.RUNNING,
        icon="mdi:heat-pump",
    ),
    IdmBinarySensorDescription(
        key="kompressor_stufe_2",
        name="Kompressor Stufe 2",
        statename="Status.Relais05-WP-Stufe-2",
        device_class=BinarySensorDeviceClass.RUNNING,
        icon="mdi:heat-pump",
    ),
    IdmBinarySensorDescription(
        key="solepumpe",
        name="Solepumpe",
        statename="Status.Relais01-SolePumpe",
        device_class=BinarySensorDeviceClass.RUNNING,
        icon="mdi:pump",
    ),
    IdmBinarySensorDescription(
        key="zirkulationspumpe",
        name="Zirkulationspumpe",
        statename="Status.Relais12-ZirkulationsP",
        device_class=BinarySensorDeviceClass.RUNNING,
        icon="mdi:pump",
    ),
    IdmBinarySensorDescription(
        key="sommerbetrieb",
        name="Sommerbetrieb",
        statename="Heizung.Sommerbetrieb",
        icon="mdi:weather-sunny",
    ),
    IdmBinarySensorDescription(
        key="sperrzeit",
        name="EVU-Sperrzeit",
        statename="Heizung.Sperrzeit",
        icon="mdi:timer-lock-outline",
    ),
    IdmBinarySensorDescription(
        key="stoerung_sammelmelder",
        name="Störung Sammelmelder",
        statename="Status.Relais13-Stoerung",
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    IdmBinarySensorDescription(
        key="stoerung_fuehlerdefekt",
        name="Störung Fühlerdefekt",
        statename="Stoerungen.Fuehlerdefekt",
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    IdmBinarySensorDescription(
        key="stoerung_hochdruck",
        name="Störung Hochdruck",
        statename="Stoerungen.Hochdruckwarnung",
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    IdmBinarySensorDescription(
        key="stoerung_niederdruck",
        name="Störung Niederdruck",
        statename="Stoerungen.Niederdruckwarnung",
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    IdmBinarySensorDescription(
        key="stoerung_thermorelais",
        name="Störung Thermorelais",
        statename="Stoerungen.Thermorelais",
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    IdmBinarySensorDescription(
        key="stoerung_sole_zu_kalt",
        name="Störung Sole zu kalt",
        statename="Stoerungen.SoleZuKalt",
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    IdmBinarySensorDescription(
        key="stoerung_spreizung",
        name="Störung Spreizung zu hoch",
        statename="Stoerungen.SpreizungZuHoch",
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    IdmBinarySensorDescription(
        key="stoerung_std_imp",
        name="Störung Verhältnis Std/Imp",
        statename="Stoerungen.VerhaeltnisStundenImpulse",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    IdmBinarySensorDescription(
        key="mischer_a_auf",
        name="Mischer A auf",
        statename="Status.Relais03-MischerA-Auf",
        device_class=BinarySensorDeviceClass.RUNNING,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    IdmBinarySensorDescription(
        key="mischer_a_zu",
        name="Mischer A zu",
        statename="Status.Relais04-MischerA-Zu",
        device_class=BinarySensorDeviceClass.RUNNING,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    IdmBinarySensorDescription(
        key="hg_mischer_auf",
        name="HG-Mischer auf",
        statename="Status.Relais10-HG-Mischer-Auf",
        device_class=BinarySensorDeviceClass.RUNNING,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    IdmBinarySensorDescription(
        key="hg_mischer_zu",
        name="HG-Mischer zu",
        statename="Status.Relais11-HG-Mischer-Zu",
        device_class=BinarySensorDeviceClass.RUNNING,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    IdmBinarySensorDescription(
        key="telefonkontakt",
        name="Externer Kontakt",
        statename="Status.Telefonkontakt",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    IdmBinarySensorDescription(
        key="uebertemperatur_flag",
        name="Status Übertemperatur-Flag",
        statename="Status.Uebertemperatur",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: IdmDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        IdmBinarySensorEntity(coordinator, desc) for desc in BINARY_SENSOR_DESCRIPTIONS
    )


class IdmBinarySensorEntity(IdmEntity, BinarySensorEntity):
    """Represents one binary relay or fault flag."""

    entity_description: IdmBinarySensorDescription

    def __init__(
        self,
        coordinator: IdmDataUpdateCoordinator,
        description: IdmBinarySensorDescription,
    ) -> None:
        super().__init__(coordinator, f"binary_{description.key}")
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        val = self._get_val(self.entity_description.statename)
        if val is None:
            return None
        return bool(int(val))

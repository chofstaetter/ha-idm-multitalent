"""Climate platform (Heizkreis A) for iDM Multitalent 002."""

from __future__ import annotations

from typing import Any

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_TEMPERATURE, STATE_UNAVAILABLE, STATE_UNKNOWN, UnitOfTemperature
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event

from .const import DOMAIN, HKA_MODE_INT_TO_KEY, HKA_MODE_KEY_TO_INT
from .coordinator import IdmDataUpdateCoordinator
from .entity import IdmEntity

PRESET_MODES: list[str] = list(HKA_MODE_INT_TO_KEY.values())


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: IdmDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([IdmHeizkreisAClimate(coordinator)])


class IdmHeizkreisAClimate(IdmEntity, ClimateEntity):
    """Thermostat entity for Heizkreis A using an external HA room sensor."""

    _attr_name = "Heizkreis A"
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_target_temperature_step = 1.0
    _attr_min_temp = 15.0
    _attr_max_temp = 28.0
    _attr_hvac_modes = [HVACMode.AUTO, HVACMode.HEAT, HVACMode.OFF]
    _attr_preset_modes = PRESET_MODES
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.PRESET_MODE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )

    def __init__(self, coordinator: IdmDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "climate_heizkreis_a")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        room_entity = self.coordinator.room_sensor_entity_id
        if room_entity:
            self.async_on_remove(
                async_track_state_change_event(
                    self.hass,
                    [room_entity],
                    self._async_room_sensor_changed,
                )
            )

    @callback
    def _async_room_sensor_changed(self, event: Event) -> None:
        self.async_write_ha_state()

    @property
    def native_current_temperature(self) -> float | None:
        room_entity = self.coordinator.room_sensor_entity_id
        if room_entity and self.hass is not None:
            st = self.hass.states.get(room_entity)
            if st is not None and st.state not in (STATE_UNKNOWN, STATE_UNAVAILABLE):
                try:
                    return float(st.state)
                except ValueError:
                    pass
        val = self._get_val("Heizkreis-A.Raumtemperatur")
        return float(val) if val is not None else None

    @property
    def native_target_temperature(self) -> float | None:
        mode = self._get_val("Heizkreis-A.Betriebsart")
        if mode == 2:  # Dauer-Sparbetrieb
            spar = self._get_val("Heizkreis-A.Spartemperatur")
            if spar is not None:
                return float(spar)
        nenn = self._get_val("Heizkreis-A.Nenntemperatur")
        return float(nenn) if nenn is not None else None

    @property
    def hvac_mode(self) -> HVACMode | None:
        mode = self._get_val("Heizkreis-A.Betriebsart")
        if mode is None:
            return None
        m = int(mode)
        if m == 0:
            return HVACMode.AUTO
        if m == 3:
            return HVACMode.OFF
        return HVACMode.HEAT

    @property
    def preset_mode(self) -> str | None:
        mode = self._get_val("Heizkreis-A.Betriebsart")
        if mode is None:
            return None
        return HKA_MODE_INT_TO_KEY.get(int(mode))

    @property
    def hvac_action(self) -> HVACAction | None:
        mode = self._get_val("Heizkreis-A.Betriebsart")
        if mode is not None and int(mode) == 3:
            return HVACAction.OFF
        st1 = self._get_val("Status.Relais02-WP-Stufe-1")
        st2 = self._get_val("Status.Relais05-WP-Stufe-2")
        if (st1 and int(st1) == 1) or (st2 and int(st2) == 1):
            return HVACAction.HEATING
        return HVACAction.IDLE

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "vorlauf_ist": self._get_val("Heizkreis-A.Vorlauftemperatur"),
            "vorlauf_soll": self._get_val("Heizkreis-A.SollVorlauftemperatur"),
            "nenntemperatur": self._get_val("Heizkreis-A.Nenntemperatur"),
            "spartemperatur": self._get_val("Heizkreis-A.Spartemperatur"),
            "kennlinie": self._get_val("Heizkreis-A.Kennlinie"),
            "raumeinfluss": self._get_val("Heizkreis-A.Raumeinfluss"),
            "room_sensor_entity": self.coordinator.room_sensor_entity_id or None,
        }

    async def async_set_temperature(self, **kwargs: Any) -> None:
        temp = kwargs.get(ATTR_TEMPERATURE)
        if temp is None:
            return
        mode = self._get_val("Heizkreis-A.Betriebsart")
        target_reg = (
            "Heizkreis-A.Spartemperatur"
            if mode is not None and int(mode) == 2
            else "Heizkreis-A.Nenntemperatur"
        )
        await self.coordinator.async_write_register(target_reg, round(float(temp)))

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        mapping = {
            HVACMode.AUTO: 0,
            HVACMode.HEAT: 1,
            HVACMode.OFF: 3,
        }
        if hvac_mode in mapping:
            await self.coordinator.async_write_register(
                "Heizkreis-A.Betriebsart", mapping[hvac_mode]
            )

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        if preset_mode in HKA_MODE_KEY_TO_INT:
            await self.coordinator.async_write_register(
                "Heizkreis-A.Betriebsart", HKA_MODE_KEY_TO_INT[preset_mode]
            )

    async def async_turn_on(self) -> None:
        await self.async_set_hvac_mode(HVACMode.AUTO)

    async def async_turn_off(self) -> None:
        await self.async_set_hvac_mode(HVACMode.OFF)

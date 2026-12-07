"""Constants for the iDM Multitalent 002 Home Assistant integration."""

from __future__ import annotations

from homeassistant.const import Platform

DOMAIN = "idm_multitalent"

CONF_HOST = "host"
CONF_PORT = "port"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_ROOM_SENSOR = "room_sensor"
CONF_ALLOW_WRITE = "allow_write"

DEFAULT_HOST = ""
DEFAULT_PORT = 8000
DEFAULT_SCAN_INTERVAL = 20  # seconds between sensor sweeps
DEFAULT_SETTINGS_EVERY_N_POLLS = 3  # ~60s settings refresh
DEFAULT_ROOM_SENSOR = ""
DEFAULT_ALLOW_WRITE = False

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.CLIMATE,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SWITCH,
]

# Betriebsart Heizkreis A (S_H726100 function 11)
HKA_MODE_INT_TO_KEY: dict[int, str] = {
    0: "Automatik",
    1: "Dauer-Nennbetrieb",
    2: "Dauer-Sparbetrieb",
    3: "Aus",
    4: "Konstanttemperatur",
    5: "Kühlen",
}
HKA_MODE_KEY_TO_INT: dict[str, int] = {v: k for k, v in HKA_MODE_INT_TO_KEY.items()}

# Betriebsart Warmwasser (S_H726100 function 23)
WW_MODE_INT_TO_KEY: dict[int, str] = {
    0: "Nach Ladeprogramm",
    1: "Dauernd ein (Boost)",
    2: "Dauernd aus",
}
WW_MODE_KEY_TO_INT: dict[str, int] = {v: k for k, v in WW_MODE_INT_TO_KEY.items()}

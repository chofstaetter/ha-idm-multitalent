"""The iDM Multitalent 002 integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .client import IdmConnectionError, IdmMultitalentClient, IdmProtocolError
from .const import CONF_HOST, CONF_PORT, DOMAIN, PLATFORMS
from .coordinator import IdmDataUpdateCoordinator
from .protocol import load_firmware_definitions


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up iDM Multitalent 002 from a config entry."""
    definitions = await hass.async_add_executor_job(load_firmware_definitions)
    client = IdmMultitalentClient(
        host=str(entry.data[CONF_HOST]),
        port=int(entry.data[CONF_PORT]),
        definitions=definitions,
    )
    try:
        await client.async_connect_and_init()
    except (IdmConnectionError, IdmProtocolError, OSError) as err:
        await client.async_close()
        raise ConfigEntryNotReady(f"iDM Wärmepumpe nicht erreichbar: {err}") from err

    coordinator = IdmDataUpdateCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload integration when options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry and close TCP socket."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        coordinator: IdmDataUpdateCoordinator | None = hass.data.get(DOMAIN, {}).pop(
            entry.entry_id, None
        )
        if coordinator is not None:
            await coordinator.client.async_close()
    return unload_ok

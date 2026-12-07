"""Config flow and options flow for iDM Multitalent 002."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback

from .client import IdmConnectionError, IdmMultitalentClient, IdmProtocolError
from .protocol import load_firmware_definitions
from .const import (
    CONF_ALLOW_WRITE,
    CONF_HOST,
    CONF_PORT,
    CONF_ROOM_SENSOR,
    CONF_SCAN_INTERVAL,
    DEFAULT_ALLOW_WRITE,
    DEFAULT_HOST,
    DEFAULT_PORT,
    DEFAULT_ROOM_SENSOR,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


class IdmMultitalentConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for iDM Multitalent 002."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            host = str(user_input[CONF_HOST]).strip()
            port = int(user_input[CONF_PORT])
            await self.async_set_unique_id(f"{host}:{port}")
            self._abort_if_unique_id_configured()

            definitions = await self.hass.async_add_executor_job(load_firmware_definitions)
            client = IdmMultitalentClient(
                host=host, port=port, timeout=4.0, definitions=definitions
            )
            try:
                firmware = await client.async_connect_and_init()
            except IdmConnectionError:
                errors["base"] = "cannot_connect"
            except IdmProtocolError:
                errors["base"] = "unsupported_firmware"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unerwarteter Fehler beim iDM-Verbindungstest")
                errors["base"] = "unknown"
            finally:
                await client.async_close()

            if not errors:
                return self.async_create_entry(
                    title=f"iDM Wärmepumpe ({firmware})",
                    data={
                        CONF_HOST: host,
                        CONF_PORT: port,
                        CONF_SCAN_INTERVAL: int(user_input[CONF_SCAN_INTERVAL]),
                        CONF_ROOM_SENSOR: str(user_input.get(CONF_ROOM_SENSOR, "")).strip(),
                        CONF_ALLOW_WRITE: bool(user_input.get(CONF_ALLOW_WRITE, DEFAULT_ALLOW_WRITE)),
                    },
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=DEFAULT_HOST): str,
                vol.Required(CONF_PORT, default=DEFAULT_PORT): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=65535)
                ),
                vol.Required(CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL): vol.All(
                    vol.Coerce(int), vol.Range(min=10, max=300)
                ),
                vol.Optional(CONF_ROOM_SENSOR, default=DEFAULT_ROOM_SENSOR): str,
                vol.Optional(CONF_ALLOW_WRITE, default=DEFAULT_ALLOW_WRITE): bool,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle reconfiguration of host/IP and TCP port without losing entities."""
        errors: dict[str, str] = {}
        reconfigure_entry = self._get_reconfigure_entry()
        current_host = str(reconfigure_entry.data.get(CONF_HOST, DEFAULT_HOST))
        current_port = int(reconfigure_entry.data.get(CONF_PORT, DEFAULT_PORT))

        suggested_host = current_host
        suggested_port = current_port

        if user_input is not None:
            host = str(user_input[CONF_HOST]).strip()
            port = int(user_input[CONF_PORT])
            suggested_host = host
            suggested_port = port

            if not host:
                errors["base"] = "cannot_connect"
            elif host == current_host and port == current_port:
                return self.async_update_reload_and_abort(
                    reconfigure_entry,
                    data_updates={CONF_HOST: host, CONF_PORT: port},
                    reload_even_if_entry_is_unchanged=False,
                )
            else:
                new_unique_id = f"{host}:{port}"
                for other in self._async_current_entries():
                    if (
                        other.entry_id != reconfigure_entry.entry_id
                        and other.unique_id == new_unique_id
                    ):
                        return self.async_abort(reason="already_configured")

                definitions = await self.hass.async_add_executor_job(
                    load_firmware_definitions
                )
                client = IdmMultitalentClient(
                    host=host, port=port, timeout=4.0, definitions=definitions
                )
                firmware = ""
                try:
                    firmware = await client.async_connect_and_init()
                except IdmConnectionError:
                    errors["base"] = "cannot_connect"
                except IdmProtocolError:
                    errors["base"] = "unsupported_firmware"
                except Exception:  # noqa: BLE001
                    _LOGGER.exception(
                        "Unerwarteter Fehler beim iDM-Verbindungstest (Reconfigure)"
                    )
                    errors["base"] = "unknown"
                finally:
                    await client.async_close()

                if not errors:
                    return self.async_update_reload_and_abort(
                        reconfigure_entry,
                        unique_id=new_unique_id,
                        title=f"iDM Wärmepumpe ({firmware})",
                        data_updates={CONF_HOST: host, CONF_PORT: port},
                    )

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=suggested_host): str,
                vol.Required(CONF_PORT, default=suggested_port): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=65535)
                ),
            }
        )
        return self.async_show_form(
            step_id="reconfigure", data_schema=schema, errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return IdmMultitalentOptionsFlow()


class IdmMultitalentOptionsFlow(OptionsFlow):
    """Handle options for iDM Multitalent 002."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        current_scan = int(
            self.config_entry.options.get(
                CONF_SCAN_INTERVAL,
                self.config_entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
            )
        )
        current_room = str(
            self.config_entry.options.get(
                CONF_ROOM_SENSOR,
                self.config_entry.data.get(CONF_ROOM_SENSOR, DEFAULT_ROOM_SENSOR),
            )
        )
        current_write = bool(
            self.config_entry.options.get(
                CONF_ALLOW_WRITE,
                self.config_entry.data.get(CONF_ALLOW_WRITE, DEFAULT_ALLOW_WRITE),
            )
        )

        schema = vol.Schema(
            {
                vol.Required(CONF_SCAN_INTERVAL, default=current_scan): vol.All(
                    vol.Coerce(int), vol.Range(min=10, max=300)
                ),
                vol.Optional(CONF_ROOM_SENSOR, default=current_room): str,
                vol.Optional(CONF_ALLOW_WRITE, default=current_write): bool,
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)

"""Configure a bound Shenzhen Gas account."""

from http.client import HTTPMessage
from email.parser import Parser

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import SelectSelector, SelectSelectorConfig, TextSelector, TextSelectorConfig

from .api import GasAuthError, GasClient, GasError
from .const import CONF_ACCOUNT, CONF_CHANNEL_ID, CONF_CODE_ID, CONF_METER, DOMAIN


def suffix(identifier):
    return f"尾号 {identifier[-4:]}"


def parse_headers(value: str) -> tuple[str, str]:
    value = value.replace("\r\n", "\n").strip()
    lines = value.splitlines()
    if lines and lines[0].startswith(("GET ", "POST ")):
        value = "\n".join(lines[1:])
    parsed = Parser(_class=HTTPMessage).parsestr(value, headersonly=True)
    code = (parsed.get("CodeId") or "").strip()
    channel = (parsed.get("accountChannelId") or "").strip()
    if not code or not code.isascii() or any(char.isspace() for char in code):
        raise ValueError
    if not channel.isascii() or not channel.isdecimal() or len(channel) > 20:
        raise ValueError
    return code, channel


class GasConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        return await self._credentials("user", user_input)

    async def async_step_reauth(self, entry_data):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        return await self._credentials("reauth_confirm", user_input)

    async def _credentials(self, step, user_input):
        errors = {}
        if user_input is not None:
            try:
                self._code, self._channel = parse_headers(user_input["headers"])
            except ValueError:
                errors["base"] = "invalid_headers"
            else:
                self._client = GasClient(async_get_clientsession(self.hass), self._code, self._channel)
                try:
                    accounts = await self._client.accounts()
                except GasAuthError:
                    errors["base"] = "invalid_auth"
                except GasError:
                    errors["base"] = "cannot_connect"
                else:
                    if step == "reauth_confirm":
                        entry = self._get_reauth_entry()
                        if entry.data[CONF_ACCOUNT] in accounts:
                            return self.async_update_reload_and_abort(
                                entry, data_updates={
                                    CONF_CODE_ID: self._code, CONF_CHANNEL_ID: self._channel
                                }
                            )
                        errors["base"] = "account_missing"
                    elif accounts:
                        self._accounts = accounts
                        return await self.async_step_account(
                            {"account": next(iter(accounts))} if len(accounts) == 1 else None
                        )
                    else:
                        errors["base"] = "no_accounts"
        return self.async_show_form(
            step_id=step,
            data_schema=vol.Schema({
                vol.Required("headers"): TextSelector(TextSelectorConfig(multiline=True))
            }),
            errors=errors,
        )

    async def async_step_account(self, user_input=None):
        errors = {}
        if user_input is not None:
            self._account = user_input["account"]
            try:
                self._meters = await self._client.meters(self._account)
            except GasError:
                errors["base"] = "cannot_connect"
            else:
                if len(self._meters) > 1:
                    return await self.async_step_meter()
                return await self._finish(self._meters[0] if self._meters else None)
        return self.async_show_form(
            step_id="account",
            data_schema=vol.Schema({
                vol.Required("account"): SelectSelector(SelectSelectorConfig(options=[
                    {"value": number, "label": f"燃气户号 {suffix(number)}"}
                    for number in self._accounts
                ]))
            }),
            errors=errors,
        )

    async def async_step_meter(self, user_input=None):
        if user_input is not None:
            return await self._finish(user_input["meter"])
        return self.async_show_form(
            step_id="meter",
            data_schema=vol.Schema({
                vol.Required("meter"): SelectSelector(SelectSelectorConfig(options=[
                    {"value": meter, "label": f"燃气表 {suffix(meter)}"} for meter in self._meters
                ]))
            }),
        )

    async def _finish(self, meter):
        await self.async_set_unique_id(self._account)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=f"深圳燃气 {suffix(self._account)}",
            data={CONF_CODE_ID: self._code, CONF_CHANNEL_ID: self._channel,
                  CONF_ACCOUNT: self._account, CONF_METER: meter},
        )

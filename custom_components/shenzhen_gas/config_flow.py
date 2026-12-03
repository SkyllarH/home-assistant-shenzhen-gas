"""Configure a bound Shenzhen Gas account."""

from datetime import date, datetime

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, OptionsFlowWithReload
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import DateSelector, SelectSelector, SelectSelectorConfig, TextSelector, TextSelectorConfig, TextSelectorType

from .api import GasAuthError, GasClient, GasError
from .const import CONF_ACCOUNT, CONF_CHANNEL_ID, CONF_CODE_ID, CONF_METER, CONF_START_DATE, CONF_START_READING, DOMAIN

from .model import SHENZHEN, number


def suffix(identifier):
    return f"尾号 {identifier[-4:]}"


def parse_headers(value: str) -> tuple[str, str]:
    headers = {}
    for line in value.strip().replace("\r\n", "\n").split("\n\n", 1)[0].splitlines():
        name, separator, field = line.partition(":")
        name, field = name.strip().lower(), field.strip()
        if not separator or name not in {"codeid", "accountchannelid"}:
            continue
        if name in headers and headers[name] != field:
            raise ValueError
        headers[name] = field
    return validate_credentials(headers.get("codeid", ""), headers.get("accountchannelid", ""))


def validate_credentials(code, channel):
    code, channel = code.strip(), channel.strip()
    if not code or any(not 33 <= ord(char) <= 126 for char in code):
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

    @staticmethod
    def async_get_options_flow(config_entry):
        return GasOptionsFlow()

    async def _credentials(self, step, user_input):
        self._credential_step = step
        errors = {}
        if user_input is not None:
            header = user_input.get("headers") or ""
            try:
                self._prefill = {}
                if header.strip():
                    code, channel = parse_headers(header)
                    self._prefill = {CONF_CODE_ID: code, CONF_CHANNEL_ID: channel}
            except ValueError:
                errors["base"] = "invalid_headers"
            else:
                return await self.async_step_fields()
        return self.async_show_form(
            step_id=step,
            data_schema=vol.Schema({
                vol.Optional("headers"): TextSelector(TextSelectorConfig(multiline=True))
            }),
            errors=errors,
        )

    async def async_step_fields(self, user_input=None):
        errors = {}
        step = self._credential_step
        if user_input is not None:
            self._prefill = user_input
            try:
                self._code, self._channel = validate_credentials(
                    user_input[CONF_CODE_ID], user_input[CONF_CHANNEL_ID]
                )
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
        schema = vol.Schema({
            vol.Required(CONF_CODE_ID): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
            vol.Required(CONF_CHANNEL_ID): TextSelector(),
        })
        return self.async_show_form(
            step_id="fields",
            data_schema=self.add_suggested_values_to_schema(schema, self._prefill),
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
        self._meter = meter
        if meter:
            return await self.async_step_history()
        return self._create_account({})

    async def async_step_history(self, user_input=None):
        settings, errors = history_settings(user_input)
        if user_input is not None and not errors:
            return self._create_account(settings)
        return self.async_show_form(
            step_id="history",
            data_schema=self.add_suggested_values_to_schema(
                history_schema(), user_input if user_input is not None else {
                    CONF_START_DATE: datetime.now(SHENZHEN).date().replace(day=1).isoformat()
                }
            ),
            errors=errors,
        )

    def _create_account(self, settings):
        return self.async_create_entry(
            title=f"深圳燃气 {suffix(self._account)}",
            data={CONF_CODE_ID: self._code, CONF_CHANNEL_ID: self._channel,
                  CONF_ACCOUNT: self._account, CONF_METER: self._meter},
            options=settings,
        )


def history_schema():
    return vol.Schema({
        vol.Optional(CONF_START_DATE): DateSelector(),
        vol.Optional(CONF_START_READING): vol.Coerce(float),
    })


def history_settings(user_input):
    settings, errors = {}, {}
    if not user_input:
        return settings, errors
    if raw_date := user_input.get(CONF_START_DATE):
        try:
            start = date.fromisoformat(raw_date)
            today = datetime.now(SHENZHEN).date()
            month_age = (today.year - start.year) * 12 + today.month - start.month
            if month_age >= 120 or start > today:
                raise ValueError
            settings[CONF_START_DATE] = start.isoformat()
        except (TypeError, ValueError):
            errors[CONF_START_DATE] = "invalid_start_date"
    if (raw_reading := user_input.get(CONF_START_READING)) is not None:
        reading = number(raw_reading)
        if reading is None or reading < 0:
            errors[CONF_START_READING] = "invalid_start_reading"
        else:
            settings[CONF_START_READING] = reading
    return settings, errors


class GasOptionsFlow(OptionsFlowWithReload):
    async def async_step_init(self, user_input=None):
        if not self.config_entry.data.get(CONF_METER):
            return self.async_abort(reason="no_meter")
        settings, errors = history_settings(user_input)
        if user_input is not None and not errors:
            return self.async_create_entry(title="", data=settings)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                history_schema(), self.config_entry.options if user_input is None else user_input
            ),
            errors=errors,
        )

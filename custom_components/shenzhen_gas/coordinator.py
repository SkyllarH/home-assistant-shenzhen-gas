"""Refresh one gas account and its selected meter."""

from datetime import datetime, timedelta
import asyncio
import logging

from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import GasAuthError, GasError
from .const import DOMAIN
from .model import SHENZHEN, bill_lines, bills, daily_usage, mapping, number, scalar

LOGGER = logging.getLogger(__name__)


class GasCoordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry, client):
        super().__init__(hass, LOGGER, config_entry=entry, name=DOMAIN,
                         update_interval=timedelta(minutes=30))
        self.client = client
        self.account = None
        self.history = None

    async def _async_setup(self):
        await self._load_account()

    async def _load_account(self):
        try:
            self.account = (await self.client.accounts()).get(self.config_entry.data["account"])
        except GasAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except GasError as err:
            raise UpdateFailed(str(err)) from err
        if self.account is None:
            raise ConfigEntryAuthFailed("当前微信会话未绑定该燃气户号")

    async def _async_update_data(self):
        account = self.account
        meter = self.config_entry.data.get("meter")
        today = datetime.now(SHENZHEN).date()
        yesterday = today - timedelta(days=1)
        queries = {
            "bills": self.client.bills(account.number),
            "arrears": self.client.arrears(account.number),
            "balance": self.client.balance(account),
        }
        if meter:
            queries["usage"] = self.client.usage(account.number, meter, today.strftime("%Y%m"))
            queries["meter"] = self.client.meter_status(account.number, meter)
            if today.month != yesterday.month:
                queries["previous"] = self.client.usage(account.number, meter, yesterday.strftime("%Y%m"))

        responses = await asyncio.gather(*queries.values(), return_exceptions=True)
        raw = {}
        for key, response in zip(queries, responses, strict=True):
            if isinstance(response, GasError):
                LOGGER.debug("深圳燃气 %s 查询暂不可用", key)
            elif isinstance(response, BaseException):
                raise response
            else:
                raw[key] = response

        if any(isinstance(response, GasAuthError) for response in responses):
            await self._load_account()
        if not raw:
            raise UpdateFailed("暂时无法读取该户号的燃气数据")

        days = daily_usage(raw.get("previous", {}), raw.get("usage", {}))
        available_days = [day for day, row in days.items() if day.month == today.month and day <= today and row["reading"] is not None]
        latest_reading = days[max(available_days)]["reading"] if available_days else None
        last_day = max((day for day in days if day <= today), default=None)
        history = bills(raw.get("bills", {}))
        latest_bill = history[0] if history else {}
        details = []
        detail_usages = []
        if latest_bill.get("segments"):
            for segment in dict.fromkeys(latest_bill["segments"]):
                try:
                    detail = await self.client.bill_detail(account.number, segment)
                except GasError:
                    continue
                details.extend(bill_lines(detail))
                usage = number(detail.get("totalGas"))
                if usage is not None:
                    detail_usages.append(usage)
            if latest_bill["usage"] is None and len(detail_usages) == len(set(latest_bill["segments"])):
                latest_bill["usage"] = sum(detail_usages)

        iot = mapping(raw.get("balance", {}).get("internetThings"))
        meter_data = raw.get("meter", {})
        arrears = raw.get("arrears", {})
        payable = number(arrears.get("payableAmt"))
        battery = number(meter_data.get("batteryVoltage"))
        return {
            "last_refresh": datetime.now(SHENZHEN).isoformat(),
            "meter_reading": latest_reading,
            "today_usage": days.get(today, {}).get("usage"),
            "yesterday_usage": days.get(yesterday, {}).get("usage"),
            "reading_date": last_day,
            "daily_history": [days[day] for day in sorted(days) if day <= today],
            "balance": number(iot.get("residualAmount")),
            "payable": payable if payable is not None else number(arrears.get("totalArrearage")),
            "bill_amount": latest_bill.get("amount"),
            "bill_usage": latest_bill.get("usage"),
            "bill_period": latest_bill.get("period"),
            "bill_due": latest_bill.get("due_date"),
            "bills": [{key: value for key, value in bill.items() if key != "segments"} for bill in history],
            "bill_lines": details,
            "raw_reading": number(iot.get("rawReading")),
            "report_time": scalar(iot.get("receiveTime")),
            "valve": scalar(meter_data.get("valveStatus")),
            "battery": battery if battery is not None and 0 <= battery <= 100 else None,
            "online": {"1": True, "0": False}.get(str(meter_data.get("online"))),
        }

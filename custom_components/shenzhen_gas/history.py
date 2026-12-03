"""Cache daily readings and publish completed days to Recorder."""

from datetime import date, datetime, time, timedelta
import asyncio
import logging

from homeassistant.components.recorder.statistics import (
    StatisticMeanType,
    async_add_external_statistics,
)
from homeassistant.const import UnitOfVolume
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.util.unit_conversion import VolumeConverter

from .api import GasAuthError, GasError
from .const import CONF_ACCOUNT, CONF_METER, CONF_START_DATE, CONF_START_READING, DOMAIN
from .model import SHENZHEN, daily_usage

LOGGER = logging.getLogger(__name__)
HISTORY_MONTHS = 12


def previous_month(day: date) -> date:
    return (day.replace(day=1) - timedelta(days=1)).replace(day=1)


def months_from(today: date, start: date | None = None):
    for offset in range(HISTORY_MONTHS if start is None else (today.year - start.year) * 12 + today.month - start.month + 1):
        index = today.year * 12 + today.month - 1 - offset
        year, month = divmod(index, 12)
        yield date(year, month + 1, 1)


def recorder_rows(volumes: dict[str, float]):
    """Place each completed day's usage within its Shenzhen calendar day."""
    total = 0.0
    for day, volume in sorted(volumes.items()):
        start = datetime.combine(date.fromisoformat(day), time(12), SHENZHEN)
        yield {"start": start - timedelta(hours=1), "state": total, "sum": total}
        total = round(total + volume, 9)
        yield {"start": start, "state": total, "sum": total}


class GasHistory:
    def __init__(self, hass, entry, client, coordinator=None):
        self.hass = hass
        self.entry = entry
        self.client = client
        self.coordinator = coordinator
        self.account = entry.data[CONF_ACCOUNT]
        self.meter = entry.data[CONF_METER]
        self.statistic_id = f"{DOMAIN}:daily_gas_{entry.entry_id.lower()}"
        self.start = date.fromisoformat(entry.options[CONF_START_DATE]) if entry.options.get(CONF_START_DATE) else None
        self.manual_reading = entry.options.get(CONF_START_READING)
        if self.start:
            self.statistic_id += f"_{self.start:%Y%m%d}"
        self.readings = {}
        self.available_months = ()
        self.store = Store(hass, 1, f"{DOMAIN}.daily_gas.{entry.entry_id}")
        self.checked = {}
        self.submitted = None

    @property
    def baseline(self):
        if self.manual_reading is not None:
            return self.manual_reading, None
        earliest = min(
            (day for day in self.readings if self.start is None or day >= self.start.isoformat()),
            default=None,
        )
        return self.readings.get(earliest), earliest

    async def run(self):
        """Keep statistics updated independently of sensor refreshes."""
        volumes = None
        while True:
            try:
                if volumes is None:
                    saved = await self.store.async_load() or {}
                    volumes = saved.get("volumes") or {}
                    self.readings = dict(saved.get("readings") or {})

                today = datetime.now(SHENZHEN).date()
                updated = await self._read_months(today, volumes)
                if updated != volumes or self.readings != saved.get("readings", {}):
                    await self.store.async_save({"volumes": updated, "readings": self.readings})
                    saved = {"readings": dict(self.readings)}
                    volumes = updated
                selected = (
                    {day: value for day, value in volumes.items() if day >= self.start.isoformat()}
                    if self.start else volumes
                )
                self.available_months = tuple(sorted({day[:7] for day in selected}, reverse=True))
                if selected and selected != self.submitted:
                    async_add_external_statistics(
                        self.hass,
                        {
                            "statistic_id": self.statistic_id,
                            "source": DOMAIN,
                            "name": (
                                f"{self.entry.title} · 每日用气量（自 {self.start}）"
                                if self.start else f"{self.entry.title} · 每日用气量"
                            ),
                            "unit_of_measurement": UnitOfVolume.CUBIC_METERS,
                            "unit_class": VolumeConverter.UNIT_CLASS,
                            "has_sum": True,
                            "mean_type": StatisticMeanType.NONE,
                        },
                        list(recorder_rows(selected)),
                    )
                    self.submitted = selected
                if self.coordinator:
                    self.coordinator.async_update_listeners()
            except (OSError, HomeAssistantError):
                LOGGER.warning("深圳燃气历史统计更新失败，下次同步时重试")
            await asyncio.sleep(3600)

    async def _read_months(self, today, volumes):
        result = dict(volumes)
        current_month = today.replace(day=1)
        prior_month = previous_month(today)
        for month in months_from(today, self.start):
            last_check = self.checked.get(month)
            if (
                month != current_month
                and last_check is not None
                and today - last_check < timedelta(days=1 if month == prior_month else 7)
            ):
                continue
            try:
                payload = await self.client.usage(self.account, self.meter, month.strftime("%Y%m"))
            except GasAuthError:
                break
            except GasError:
                LOGGER.debug("深圳燃气 %s 的日用量查询暂不可用", month.strftime("%Y-%m"))
                continue
            for day, row in daily_usage(payload).items():
                if day > today or day.replace(day=1) != month:
                    continue
                reading = row["reading"]
                if reading is not None and reading >= 0:
                    self.readings[day.isoformat()] = reading
                volume = row["usage"]
                if day < today and volume is not None and volume >= 0:
                    result[day.isoformat()] = volume
            self.checked[month] = today
        return result

"""Convert mini-program data to fields exposed by Home Assistant."""

from datetime import date
from math import isfinite
from zoneinfo import ZoneInfo

SHENZHEN = ZoneInfo("Asia/Shanghai")


def mapping(value):
    return value if isinstance(value, dict) else {}


def records(value):
    return tuple(row for row in value if isinstance(row, dict)) if isinstance(value, list) else ()


def scalar(value):
    return value if isinstance(value, (str, int, float)) and value != "" else None


def number(value):
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if isfinite(result) else None


def daily_usage(*months):
    readings = {}
    for month in months:
        for row in records(month.get("datas")):
            try:
                day = date.fromisoformat(str(row.get("readingDate")))
            except ValueError:
                continue
            readings[day] = {
                "date": day.isoformat(),
                "usage": number(row.get("readingSum")),
                "reading": number(row.get("readingData")),
            }
    return readings


def bills(payload):
    result = []
    for row in records(payload.get("billList")):
        fields = mapping(row.get("dataParams"))
        detail = fields.get("mxList")
        segments = (detail,) if isinstance(detail, dict) else records(detail)
        result.append({
            "month": scalar(row.get("showMonth") or fields.get("fMonth")),
            "period": scalar(row.get("bsegPeriod") or fields.get("bsegPeriod")),
            "amount": number(row.get("calcAmt", fields.get("calcAmt"))),
            "usage": number(row.get("msrQty")),
            "due_date": scalar(row.get("wyjDt")),
            "paid_status": scalar(fields.get("payoffFlg")),
            "amount_remaining": number(fields.get("remainAmt")),
            "segments": [str(item["bsegId"]) for item in segments if item.get("bsegId")],
        })
    result.sort(key=lambda bill: (str(bill["month"] or ""), str(bill["period"] or "")), reverse=True)
    return result


def bill_lines(payload):
    return [
        {
            "description": scalar(row.get("descrOnBill")),
            "tier": number(row.get("curStair")),
            "usage": number(row.get("calcGas")),
            "amount": number(row.get("calcAmt")),
        }
        for row in records(payload.get("list"))
    ]

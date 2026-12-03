"""Read-only client for the Shenzhen Gas mini program."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from time import monotonic
from urllib.parse import quote

from aiohttp import BasicAuth, ClientError, ClientSession

BASE_URL = "https://wechat.szgas.com.cn"
API = "/api/handle"
REFERER = "https://servicewechat.com/wx6188bb06271804e1/356/page-frame.html"


class GasError(Exception):
    """The upstream request could not be completed."""


class GasAuthError(GasError):
    """The user session could not be validated."""


@dataclass(frozen=True, slots=True)
class Account:
    number: str
    prepaid: str
    meter_flag: str

    @classmethod
    def from_record(cls, record: dict) -> Account:
        return cls(str(record["ccbCustNo"]), str(record.get("isPrePaid") or ""),
                   str(record.get("xcxMtrFlg") or ""))


class GasClient:
    def __init__(self, session: ClientSession, code_id: str, channel_id: str) -> None:
        self.session = session
        self._code_id = code_id
        self._channel_id = channel_id
        self._token = ""
        self._expiry = 0.0
        self._lock = asyncio.Lock()

    async def _exchange(self, method: str, path: str, headers: dict, **kwargs):
        try:
            async with asyncio.timeout(20), self.session.request(
                method, BASE_URL + path, headers=headers, allow_redirects=False, **kwargs
            ) as response:
                if response.status != 200:
                    return response.status, {}
                payload = await response.json(content_type=None)
        except (ClientError, TimeoutError, ValueError):
            raise GasError("无法读取深圳燃气服务的响应") from None
        if not isinstance(payload, dict):
            raise GasError("深圳燃气返回了无法识别的数据")
        return 200, payload

    async def _access_token(self, rejected: str | None = None) -> str:
        async with self._lock:
            if self._token and self._token != rejected and monotonic() < self._expiry:
                return self._token
            status, payload = await self._exchange(
                "POST", "/api/auth/oauth/token",
                {"ChannelTye": "WX_XCX", "Referer": REFERER},
                auth=BasicAuth("test", "test"),
                data={"grant_type": "client_credentials", "scope": "server"},
            )
            token = payload.get("access_token")
            if status != 200 or not isinstance(token, str) or not token:
                raise GasError("深圳燃气平台令牌申请失败")
            lifetime = payload.get("expires_in")
            self._expiry = monotonic() + max(1, lifetime - 60 if isinstance(lifetime, int) else 60)
            self._token = token
            return token

    async def _query(self, method: str, path: str, **kwargs) -> dict:
        token = await self._access_token()
        for attempt in range(2):
            status, payload = await self._exchange(method, path, {
                "Authorization": f"bearer {token}",
                "ChannelTye": "WX_XCX",
                "Content-Type": "application/json",
                "accountChannelId": self._channel_id,
                "CodeId": self._code_id,
                "Referer": REFERER,
            }, **kwargs)
            if status == 200 and str(payload.get("code")) == "0":
                data = payload.get("data")
                if data is None or isinstance(data, dict):
                    return data or {}
                raise GasError("深圳燃气返回了无法识别的查询结果")
            message = str(payload.get("msg") or payload.get("errCodeDes") or "").lower()
            auth_failure = (
                status in (401, 403)
                or str(payload.get("code")) in ("401", "403")
                or any(word in message for word in ("token", "未登录", "登录失效", "unauthorized"))
            )
            if not auth_failure:
                raise GasError(f"深圳燃气查询失败（HTTP {status}）")
            if attempt == 0:
                token = await self._access_token(rejected=token)
        raise GasAuthError("深圳燃气会话校验失败")

    async def accounts(self) -> dict[str, Account]:
        accounts = {}
        page = 1
        while True:
            data = await self._query("POST", "/api/newcis/frbindingport/receiveBandingAcctIdList",
                json={"accountChannelId": int(self._channel_id), "pageNum": page,
                      "pageSize": 100, "areaId": "", "type": ""})
            records = data.get("records")
            if not isinstance(records, list):
                raise GasError("深圳燃气返回了无法识别的户号列表")
            for row in records:
                if isinstance(row, dict) and row.get("ccbCustNo"):
                    account = Account.from_record(row)
                    accounts[account.number] = account
            pages = data.get("pages")
            if not isinstance(pages, int) or page >= pages or not records:
                return accounts
            page += 1

    async def meters(self, account: str) -> tuple[str, ...]:
        data = await self._query("GET", f"{API}/fraccounthouseinfo/queryAccountInfo/{quote(account, safe='')}")
        return tuple(dict.fromkeys(
            str(row["mph"]) for row in data.get("cbfsInfoList") or []
            if isinstance(row, dict) and row.get("mph")
        ))

    async def usage(self, account: str, meter: str, month: str) -> dict:
        return await self._query("GET", f"{API}/network/queryDayData",
            params={"ccbCustNo": account, "mph": meter, "yearMonth": month})

    async def meter_status(self, account: str, meter: str) -> dict:
        return await self._query("GET", f"{API}/network/valveStatus",
            params={"ccbCustNo": account, "mph": meter})

    async def balance(self, account: Account) -> dict:
        return await self._query("POST", f"{API}/gasThings/getInternetOfThings",
            json={"ccbCustNo": account.number, "isPrePaid": account.prepaid,
                  "xcxMtrFlg": account.meter_flag})

    async def bills(self, account: str) -> dict:
        return await self._query("POST", f"{API}/gasBill/getUserBillDataInfo", json={"acct": account})

    async def arrears(self, account: str) -> dict:
        return await self._query("POST", f"{API}/gasBill/getTotalArrears", json={"ccbCustNo": account})

    async def bill_detail(self, account: str, segment: str) -> dict:
        return await self._query("GET", f"{API}/gasBill/getBsegCalcLnList",
            params={"ccbCustNo": account, "bsegId": segment})

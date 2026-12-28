"""微信小程序登录：``wx.login`` 的 code 换取稳定的用户标识。

生产环境配置 ``WECHAT_APPID`` / ``WECHAT_SECRET`` 后走官方
``jscode2session``；未配置时进入本地开发模式，用 code 的哈希生成用户标识，
方便在没有小程序密钥的情况下跑通前后端联调。
"""

from __future__ import annotations

import hashlib
import hmac
import base64
import binascii
import json
import os
import time

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field


class WechatLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, description="wx.login 返回的临时登录凭证")
    nickname: str | None = Field(default=None, description="用户昵称，仅用于展示")
    deviceId: str | None = Field(
        default=None, description="本地生成的设备标识，仅开发模式用于稳定 userId"
    )


def _user_id(key: str) -> str:
    return "wx_" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


async def exchange(code: str, device_id: str | None = None) -> dict:
    """把一次性 code 换成用户标识；不向前端暴露 openid。"""
    appid = os.environ.get("WECHAT_APPID", "").strip()
    secret = os.environ.get("WECHAT_SECRET", "").strip()
    if not appid or not secret:
        if os.environ.get("SONGBO_ENV", "").lower() == "production":
            raise HTTPException(status_code=503, detail="微信登录配置不完整")
        # 开发模式没有 openid，用设备标识保证同一台设备反复登录得到同一个 userId。
        return {"userId": _user_id(device_id or code), "mode": "dev"}

    import httpx

    try:
        async with httpx.AsyncClient(timeout=8) as client:
            response = await client.get(
                "https://api.weixin.qq.com/sns/jscode2session",
                params={
                    "appid": appid,
                    "secret": secret,
                    "js_code": code,
                    "grant_type": "authorization_code",
                },
            )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="无法连接微信登录服务") from exc

    data = response.json()
    if data.get("errcode"):
        raise HTTPException(
            status_code=400,
            detail=f"微信登录失败：{data.get('errmsg', '未知错误')}",
        )
    open_id = data.get("openid")
    if not open_id:
        raise HTTPException(status_code=502, detail="微信登录失败：未返回 openid")
    return {"userId": _user_id(open_id), "mode": "wechat"}


def _signing_secret() -> bytes:
    secret = os.environ.get("SONGBO_AUTH_SECRET", "").strip()
    if not secret:
        if (os.environ.get("SONGBO_ENV", "").lower() == "production"
                or os.environ.get("WECHAT_APPID") or os.environ.get("WECHAT_SECRET")):
            raise RuntimeError("生产环境必须配置 SONGBO_AUTH_SECRET")
        secret = "songbo-local-development-only"
    return secret.encode("utf-8")


def issue_token(user_id: str, now: float | None = None) -> str:
    """签发登录令牌；``now`` 可注入，供 mock/测试做可复现的时间基准。"""
    payload = {"sub": user_id, "exp": int(now if now is not None else time.time()) + 30 * 86400}
    body = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode()).rstrip(b"=").decode()
    signature = hmac.new(_signing_secret(), body.encode(), hashlib.sha256).hexdigest()
    return f"{body}.{signature}"


def user_from_authorization(authorization: str | None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="请先登录")
    try:
        body, signature = authorization[7:].split(".", 1)
        expected = hmac.new(_signing_secret(), body.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected):
            raise ValueError("bad signature")
        payload = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        if not isinstance(payload.get("sub"), str) or int(payload["exp"]) <= time.time():
            raise ValueError("expired")
        return payload["sub"]
    except (ValueError, KeyError, TypeError, binascii.Error, UnicodeError):
        raise HTTPException(status_code=401, detail="登录已失效，请重新登录") from None

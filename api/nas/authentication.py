from functools import wraps
from typing import Annotated, Callable

import requests
from fastapi import Depends, Request

from api.config import Settings
from api.nas.models import (
    SynoApiInfoResponse,
    SynoApiLoginResponse,
    SynoApiLogoutResponse,
    SynoApiVersions,
)
from api.utils.cache import cache
from api.utils.local_tls import local_request


def nas_post(params: dict) -> requests.Response:
    # DSM accepts form data. Keep passwords and session IDs out of URLs.
    response = local_request(
        "POST", Settings.NAS_API_BASE, Settings.NAS_CA, data=params
    )
    response.raise_for_status()
    return response


@cache("nas:versions", response_model=SynoApiVersions, ttl=60 * 60 * 24 * 7)
async def retrieve_api_versions(*args, **kwargs) -> SynoApiVersions:
    params = {
        "api": "SYNO.API.Info",
        "version": 1,
        "method": "query",
        "query": "SYNO.API.Auth,SYNO.FileStation.,SYNO.Core.System,SYNO.Core.System.Utilization",
    }

    r = nas_post(params)

    ds_api_info = SynoApiInfoResponse(**r.json())
    results = SynoApiVersions(
        ds_auth_api_version=ds_api_info.data["SYNO.API.Auth"].maxVersion,
        ds_filestation_api_version=ds_api_info.data["SYNO.FileStation.List"].maxVersion,
        ds_core_system_api_version=ds_api_info.data["SYNO.Core.System"].maxVersion,
        ds_utilization_api_version=ds_api_info.data[
            "SYNO.Core.System.Utilization"
        ].maxVersion,
    )
    return results


def _nas_login(ds_auth_api_version: str) -> str:
    params = {
        "api": "SYNO.API.Auth",
        "version": ds_auth_api_version,
        "method": "login",
        "account": Settings.NAS_API_USERNAME,
        "passwd": Settings.NAS_API_PASSWORD,
        "format": "sid",
        "client": "browser",
        "enable_device_token": "no",
        "logintype": "local",
        "rememberme": 0,
        "session": "webui",
    }
    r = nas_post(params)
    data = SynoApiLoginResponse(**r.json())
    return data.data.sid


def _nas_logout(ds_auth_api_version: str, sid: str) -> None:
    params = {
        "api": "SYNO.API.Auth",
        "version": ds_auth_api_version,
        "method": "logout",
        "sid": sid,
    }
    r = nas_post(params)
    SynoApiLogoutResponse(**r.json())


async def _nas_session(request: Request):
    versions = await retrieve_api_versions(request)
    sid = _nas_login(versions.ds_auth_api_version)
    try:
        yield sid, versions.ds_filestation_api_version
    finally:
        _nas_logout(versions.ds_auth_api_version, sid)


def nas_session(func: Callable) -> Callable:
    @wraps(func)
    async def wrapper(request: Request, *args, **kwargs):
        versions = await retrieve_api_versions(request)
        sid = _nas_login(versions.ds_auth_api_version)
        try:
            return await func(
                request=request,
                sid=sid,
                versions=versions,
                *args,
                **kwargs,
            )
        finally:
            _nas_logout(versions.ds_auth_api_version, sid)

    return wrapper


NasSessionDependency = Annotated[tuple[str, str], Depends(_nas_session)]

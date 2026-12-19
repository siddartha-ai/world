"""Operator authentication for ``/api/v1/admin`` routes.

A single bearer token from ``ADMIN_API_TOKEN``, compared in constant time. With
no token configured the admin routes answer 404, so their existence is not
advertised.
"""

import hmac
from typing import Annotated

from fastapi import Header

from worldnexus.api.dependencies import SettingsDep
from worldnexus.core.errors import AppError


class AdminDisabledError(AppError):
    status_code = 404
    title = "Not Found"
    code = "not_found"


class AdminUnauthorizedError(AppError):
    status_code = 401
    title = "Unauthorized"
    code = "unauthorized"


def require_admin(
    settings: SettingsDep,
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    token = settings.admin_api_token
    if token is None:
        raise AdminDisabledError("The admin API is disabled (ADMIN_API_TOKEN is not set).")
    scheme, _, value = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not hmac.compare_digest(
        value.strip().encode(), token.get_secret_value().encode()
    ):
        raise AdminUnauthorizedError("A valid admin bearer token is required.")

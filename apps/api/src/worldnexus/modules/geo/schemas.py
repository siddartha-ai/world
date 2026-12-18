"""Geo module DTOs for the HTTP API."""

from pydantic import BaseModel, Field


class CountryOut(BaseModel):
    """An ISO 3166-1 country."""

    code: str = Field(description="ISO 3166-1 alpha-2 code", examples=["IN"])
    alpha3: str = Field(description="ISO 3166-1 alpha-3 code", examples=["IND"])
    name: str

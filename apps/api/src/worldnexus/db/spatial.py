"""WGS 84 point helpers for PostGIS ``geography`` columns (SRID 4326).

Arguments are always named ``lat``/``lon``; WKT and GeoJSON order is lon, lat.
"""

import math

from geoalchemy2 import WKTElement

WGS84_SRID = 4326


def validate_lat_lon(*, lat: float, lon: float) -> None:
    """Raise ValueError unless ``lat``/``lon`` are finite WGS 84 degrees."""
    if not (math.isfinite(lat) and -90.0 <= lat <= 90.0):
        msg = f"lat must be between -90 and 90, got {lat!r}"
        raise ValueError(msg)
    if not (math.isfinite(lon) and -180.0 <= lon <= 180.0):
        msg = f"lon must be between -180 and 180, got {lon!r}"
        raise ValueError(msg)


def geography_point(*, lat: float, lon: float) -> WKTElement:
    """An EWKT point suitable for assigning to a ``Geography('POINT', 4326)`` column."""
    validate_lat_lon(lat=lat, lon=lon)
    return WKTElement(f"SRID={WGS84_SRID};POINT({lon!r} {lat!r})", extended=True)

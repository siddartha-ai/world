"""From an orbit in inertial space to places on the Earth. Pure functions.

NASA publishes the station's trajectory in EME2000: axes fixed to the mean
equator and equinox of the year 2000. Two rotations bring it to the ground:
precession (the Earth's axis has drifted by about 0.4 degrees since then) and
the Earth's daily turn. Nutation, polar motion and UT1-UTC are left out; they
move the result by less than a kilometre, well under a pixel on the globe.

Formulas: Vallado, *Fundamentals of Astrodynamics and Applications* (IAU 1976
precession, IAU 1982 sidereal time), WGS 84 ellipsoid.
"""

import math
from bisect import bisect_right
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Final

from worldnexus.modules.live.schemas import StateVector, TrackPoint

type Vector = tuple[float, float, float]

_J2000: Final = datetime(2000, 1, 1, 12, tzinfo=UTC)
_ARCSECOND: Final = math.radians(1 / 3600)
_EARTH_RADIUS_KM: Final = 6378.137
_FLATTENING: Final = 1 / 298.257223563


def _rotate_z(v: Vector, angle: float) -> Vector:
    """``v`` seen from axes turned by ``angle`` around z."""
    c, s = math.cos(angle), math.sin(angle)
    return (c * v[0] + s * v[1], -s * v[0] + c * v[1], v[2])


def _rotate_y(v: Vector, angle: float) -> Vector:
    c, s = math.cos(angle), math.sin(angle)
    return (c * v[0] - s * v[2], v[1], s * v[0] + c * v[2])


def earth_fixed(position: Vector, at: datetime) -> Vector:
    """An EME2000 position in axes that turn with the Earth (x at 0 E on the equator)."""
    days = (at - _J2000).total_seconds() / 86_400
    t = days / 36_525
    zeta = (2306.2181 * t + 0.30188 * t**2 + 0.017998 * t**3) * _ARCSECOND
    theta = (2004.3109 * t - 0.42665 * t**2 - 0.041833 * t**3) * _ARCSECOND
    z = (2306.2181 * t + 1.09468 * t**2 + 0.018203 * t**3) * _ARCSECOND
    of_date = _rotate_z(_rotate_y(_rotate_z(position, -zeta), theta), -z)
    sidereal = math.radians(
        (280.46061837 + 360.98564736629 * days + 0.000387933 * t**2 - t**3 / 38_710_000) % 360
    )
    return _rotate_z(of_date, sidereal)


def ground_point(position: Vector, at: datetime) -> TrackPoint:
    """The place below an EME2000 position, and the height above it (WGS 84)."""
    x, y, z = earth_fixed(position, at)
    e2 = _FLATTENING * (2 - _FLATTENING)
    across = math.hypot(x, y)
    lat = math.atan2(z, across * (1 - e2))
    for _ in range(5):
        n = _EARTH_RADIUS_KM / math.sqrt(1 - e2 * math.sin(lat) ** 2)
        lat = math.atan2(z + n * e2 * math.sin(lat), across)
    n = _EARTH_RADIUS_KM / math.sqrt(1 - e2 * math.sin(lat) ** 2)
    altitude = across * math.cos(lat) + z * math.sin(lat) - n * (1 - e2 * math.sin(lat) ** 2)
    return TrackPoint(
        at=at,
        lat=round(math.degrees(lat), 4),
        lon=round(math.degrees(math.atan2(y, x)), 4),
        altitude_km=round(altitude, 1),
    )


def position_at(states: Sequence[StateVector], at: datetime) -> Vector | None:
    """The position at a moment between two published states (cubic Hermite), else None."""
    after = bisect_right(states, at, key=lambda state: state.at)
    if after == len(states) and states and states[-1].at == at:
        return states[-1].position
    if after == 0 or after == len(states):
        return None
    a, b = states[after - 1], states[after]
    span = (b.at - a.at).total_seconds()
    s = (at - a.at).total_seconds() / span
    weights = (
        2 * s**3 - 3 * s**2 + 1,
        (s**3 - 2 * s**2 + s) * span,
        -2 * s**3 + 3 * s**2,
        (s**3 - s**2) * span,
    )

    def axis(i: int) -> float:
        values = (a.position[i], a.velocity[i], b.position[i], b.velocity[i])
        return sum(w * v for w, v in zip(weights, values, strict=True))

    return (axis(0), axis(1), axis(2))

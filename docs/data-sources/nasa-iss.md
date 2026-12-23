# NASA space station trajectory

| Field | Value |
|---|---|
| Owner / publisher | NASA Johnson Space Center |
| Homepage | <https://spotthestation.nasa.gov/> |
| Endpoint(s) used | `https://nasa-public-data.s3.amazonaws.com/iss-coords/current/ISS_OEM/ISS.OEM_J2K_EPH.txt` (CCSDS Orbit Ephemeris Message, text form) |
| Domain / module | live layers (`modules/live/connectors/nasa_iss.py`), slug `nasa-iss` |
| License | Public domain (U.S. Government work): the [dataset page](https://data.nasa.gov/dataset/iss-coords-2022-02-20) lists it as `us-pd` |
| Terms of use | [Dataset page](https://data.nasa.gov/dataset/iss-coords-2022-02-20). Reviewed 2026-12-23. NASA logos are not used and no endorsement is implied |
| Storage permitted? | Yes (public domain) |
| Redistribution / display permitted? | Yes |
| Attribution required | Not required. WorldNexus shows "Space station trajectory: NASA" |
| Authentication | None |
| Environment variables | `PROVIDER_NASA_ISS_ENABLED`, `_POLL_INTERVAL_SECONDS`, `_TIMEOUT_SECONDS`, `_MAX_RETRIES`, `_RATE_LIMITS` |
| Access model | `open` (no account) |
| Rate limits | None published. WorldNexus budget: 4 requests a minute, 48 a day |
| Polling interval | 6 hours (NASA updates the file a few times a week) |
| Raw payload retention | None: 2 hours back and 48 hours ahead are kept in Redis, and they expire |
| Source type (ADR-0027) | `official`: the operator's own trajectory |
| Reviewed by / date | WorldNexus maintainers (Claude, for the project owner), 2026-12-23 |

## Mapping

The file gives position and velocity every four minutes for about two weeks, in
an inertial frame (J2000). `modules/live/orbit.py` turns them into latitude,
longitude and height: Hermite interpolation between the vectors, precession,
the Earth's rotation, then the WGS 84 ellipsoid. A test compares the result with
the equator crossings NASA prints in the same file (they agree to about 0.0001°).

The connector refuses a file for another object, center, frame or time system.

## Notes

- The path is a **prediction**. It does not include a maneuver that NASA had not
  planned when it published the file.
- Nutation and the difference between UTC and UT1 are left out: well under 0.01°
  and 0.01°, far below what the globe can show.
- **Fixture:** a real file recorded on 2026-12-23
  (`apps/api/tests/fixtures/nasa-iss/README.md`).

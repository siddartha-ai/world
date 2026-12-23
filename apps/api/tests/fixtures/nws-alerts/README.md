# Fixture: US National Weather Service alerts (`nws-alerts`)

**Recorded real responses** (ADR-0010), used by `tests/unit/connectors/test_nws_alerts.py`.

| File | Requested URL | Captured (UTC) | Checks |
|---|---|---|---|
| `active.excerpt.json` | `https://api.weather.gov/alerts/active?status=actual&message_type=alert,update&severity=Extreme,Severe` | 2026-12-23 22:58 | The downloaded file was 1,714,673 bytes, MD5 `61058782a71b94ee3125834a31979c4d`. **Excerpt**: 7 of its 317 alerts, each unmodified: tornado watch 742 from three offices, and a blizzard, flood, severe thunderstorm and special marine warning |
| `expired.excerpt.json` | `https://api.weather.gov/alerts?status=actual&event=Tornado%20Warning&limit=100` | 2026-12-23 23:06 | The downloaded file was 634,416 bytes, MD5 `c58afff0cb6229666c33072aa3314793`. **Excerpt**: 1 of its 100 alerts, unmodified: the message that ended a tornado warning |

Both were re-indented when the excerpt was saved; no value was changed. US
Government work, public domain.

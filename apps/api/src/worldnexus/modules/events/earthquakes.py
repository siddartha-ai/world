"""What a seismic network reported about an earthquake, from the event's attributes."""

from collections.abc import Mapping

from worldnexus.modules.events.attributes import integer_or_none, number_or_none, text_or_none
from worldnexus.modules.events.read_schemas import EarthquakeDetails


def earthquake_details(attributes: Mapping[str, object]) -> EarthquakeDetails:
    tsunami = attributes.get("tsunami_flag")
    return EarthquakeDetails(
        magnitude=number_or_none(attributes.get("magnitude")),
        magnitude_type=text_or_none(attributes.get("magnitude_type")),
        depth_km=number_or_none(attributes.get("depth_km")),
        review_status=text_or_none(attributes.get("review_status")),
        tsunami_flag=tsunami if isinstance(tsunami, bool) else None,
        felt_reports=integer_or_none(attributes.get("felt_reports")),
        significance=integer_or_none(attributes.get("significance")),
        pager_alert=text_or_none(attributes.get("pager_alert")),
        mmi=number_or_none(attributes.get("mmi")),
        cdi=number_or_none(attributes.get("cdi")),
    )


def measured_earthquake(attributes: Mapping[str, object]) -> EarthquakeDetails | None:
    """The details, or None when the source measured neither magnitude nor depth
    (a news report of an earthquake, for example)."""
    details = earthquake_details(attributes)
    return None if details.magnitude is None and details.depth_km is None else details

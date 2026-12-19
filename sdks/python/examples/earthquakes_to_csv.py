"""Write every stored earthquake of magnitude 5+ from the last 30 days to CSV,
following cursors page by page.

    python examples/earthquakes_to_csv.py > quakes.csv
"""

import csv
import sys
from datetime import UTC, datetime, timedelta

from worldnexus_sdk import WorldNexus


def main() -> None:
    writer = csv.writer(sys.stdout)
    writer.writerow(["occurred_at", "magnitude", "depth_km", "title", "source", "id"])
    since = datetime.now(UTC) - timedelta(days=30)
    with WorldNexus() as client:
        for quake in client.earthquakes.iter(min_magnitude=5, since=since, max_items=5000):
            writer.writerow(
                [
                    quake.occurred_at.isoformat(),
                    quake.earthquake.magnitude,
                    quake.earthquake.depth_km,
                    quake.title,
                    quake.source.attribution if quake.source else "",
                    quake.id,
                ]
            )


if __name__ == "__main__":
    main()

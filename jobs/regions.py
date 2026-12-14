"""The three regions the search is split into, plus "other" for everything else."""

from __future__ import annotations

import re

UAE, EUROPE, JORDAN, OTHER = "uae", "europe", "jordan", "other"

CHOICES = [
    (UAE, "Dubai / UAE"),
    (EUROPE, "Europe"),
    (JORDAN, "Jordan"),
    (OTHER, "Other / remote"),
]

PLACES = {
    UAE: ["dubai", "abu dhabi", "sharjah", "ajman", "uae", "u.a.e", "united arab emirates", "emirates"],
    JORDAN: ["jordan", "amman", "irbid", "zarqa", "aqaba"],
    EUROPE: [
        "europe", "eu", "emea", "germany", "berlin", "munich", "hamburg", "frankfurt", "cologne",
        "stuttgart", "netherlands", "amsterdam", "rotterdam", "the hague", "utrecht", "eindhoven",
        "belgium", "brussels", "antwerp", "france", "paris", "lyon", "spain", "madrid", "barcelona",
        "portugal", "lisbon", "porto", "italy", "milan", "rome", "ireland", "dublin", "sweden",
        "stockholm", "denmark", "copenhagen", "norway", "oslo", "finland", "helsinki", "poland",
        "warsaw", "krakow", "czech", "prague", "austria", "vienna", "switzerland", "zurich", "geneva",
        "luxembourg", "estonia", "tallinn", "lithuania", "vilnius", "latvia", "riga", "hungary",
        "budapest", "romania", "bucharest", "greece", "athens", "cyprus", "malta", "united kingdom",
        "uk", "england", "london", "manchester", "edinburgh",
    ],
}


def _mentions(text: str, region: str) -> bool:
    return any(re.search(rf"(?<![a-z]){re.escape(p)}(?![a-z])", text) for p in PLACES[region])


def detect(location: str, text: str = "") -> str:
    """Region from the stated location first, then from the start of the post."""
    for source in (location.lower(), text[:800].lower()):
        if not source.strip():
            continue
        # Order matters: "EMEA" posts that name Dubai are Dubai roles.
        for region in (UAE, JORDAN, EUROPE):
            if _mentions(source, region):
                return region
    return OTHER


def label(region: str) -> str:
    return dict(CHOICES).get(region, region)

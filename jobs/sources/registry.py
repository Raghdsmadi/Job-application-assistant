from .adzuna import Adzuna
from .arbeitnow import Arbeitnow
from .jooble import Jooble
from .remotive import Remotive

ALL_SOURCES = [Jooble(), Adzuna(), Arbeitnow(), Remotive()]
LABELS = {s.name: s.label for s in ALL_SOURCES}


def enabled_sources():
    return [s for s in ALL_SOURCES if s.is_configured()]

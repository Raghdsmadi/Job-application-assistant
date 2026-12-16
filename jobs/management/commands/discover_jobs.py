"""Find new jobs from the configured sources. Schedule it daily (e.g. a PythonAnywhere task)."""

from django.core.management.base import BaseCommand

from jobs.services import discovery
from jobs.sources import enabled_sources


class Command(BaseCommand):
    help = "Search the job sources, save new jobs and fit-check them."

    def add_arguments(self, parser):
        parser.add_argument("--llm", action="store_true", help="Also run the LLM fit check on new jobs.")

    def handle(self, *args, **options):
        names = ", ".join(s.label for s in enabled_sources())
        self.stdout.write(f"Sources: {names}")
        report = discovery.run(use_llm=options["llm"])
        self.stdout.write(self.style.SUCCESS(f"Found {report.found}, added {report.added}, matches {report.matches}."))
        for error in report.errors:
            self.stdout.write(self.style.WARNING(error))

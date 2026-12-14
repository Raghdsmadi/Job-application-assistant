"""Job intake: turn a pasted post or a URL into title / company / location / text."""

from __future__ import annotations

import re
from dataclasses import dataclass

import requests
from bs4 import BeautifulSoup

from . import llm

USER_AGENT = "Mozilla/5.0 (compatible; job-application-assistant/0.1)"


class FetchError(Exception):
    pass


@dataclass
class ParsedJob:
    title: str = ""
    company: str = ""
    location: str = ""
    description: str = ""


def fetch_url(url: str, timeout: int = 15) -> ParsedJob:
    """Download a job page and pull out its readable text.

    Many job boards (LinkedIn in particular) block or require sign-in for automated
    requests; in that case the user pastes the text instead.
    """
    try:
        resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=timeout)
        resp.raise_for_status()
    except requests.RequestException as exc:
        raise FetchError(f"Could not download the page ({exc}). Paste the job text instead.") from exc

    soup = BeautifulSoup(resp.text, "html.parser")
    for tag in soup(["script", "style", "noscript", "header", "footer", "nav", "svg", "form"]):
        tag.decompose()
    og_title = soup.find("meta", property="og:title")
    title = (og_title.get("content") if og_title else "") or (soup.title.string if soup.title else "")
    main = soup.find("main") or soup.find("article") or soup.body or soup
    text = re.sub(r"\n{3,}", "\n\n", main.get_text("\n", strip=True))
    if len(text) < 200:
        raise FetchError("The page had almost no readable text (it may need a sign-in). Paste the job text instead.")
    return ParsedJob(title=(title or "").strip()[:200], description=text[:20000])


EXTRACT_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "company": {"type": "string"},
        "location": {"type": "string", "description": "City/country and remote/hybrid/onsite, as stated"},
    },
    "required": ["title", "company", "location"],
    "additionalProperties": False,
}


def extract_fields(text: str, hint_title: str = "") -> ParsedJob:
    """Fill title / company / location from the post text: LLM if available, else simple heuristics."""
    if llm.is_enabled():
        try:
            data = llm.structured_call(
                "Extract the job title, hiring company and location exactly as stated in the job post. "
                "Use an empty string for anything not stated.",
                f"Page title: {hint_title}\n\n{text[:12000]}",
                EXTRACT_SCHEMA,
                max_tokens=2000,
            )
            return ParsedJob(data["title"], data["company"], data["location"], text)
        except llm.LLMUnavailable:
            pass
    return ParsedJob(*_heuristic_fields(text, hint_title), description=text)


def _heuristic_fields(text: str, hint_title: str) -> tuple[str, str, str]:
    title = company = location = ""
    if hint_title:
        # Common page-title shapes: "Title at Company", "Title - Company | Board".
        m = re.match(r"(.+?)\s+(?:at|@)\s+(.+?)(?:\s+[|\-–]\s+.*)?$", hint_title)
        if m:
            title, company = m.group(1), m.group(2)
        else:
            title = re.split(r"\s+[|\-–]\s+", hint_title)[0]
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not title and lines:
        title = lines[0][:200]
    for label, target in (("company", "company"), ("location", "location")):
        m = re.search(rf"^{label}\s*[:\-]\s*(.+)$", text, re.I | re.M)
        if m:
            if target == "company":
                company = m.group(1).strip()
            else:
                location = m.group(1).strip()
    return title[:200], company[:200], location[:200]

"""Refresh the Oboro AI Hugging Face catalog in the organization profile."""

import json
import re
import time
from html import escape
from pathlib import Path
from urllib.error import URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

HUB_URL = "https://huggingface.co"
OWNER = "oboro-ai"
README = Path(__file__).resolve().parents[2] / "profile" / "README.md"
START = "<!-- HF_ALL_TIME_DOWNLOADS:START -->"
END = "<!-- HF_ALL_TIME_DOWNLOADS:END -->"


def fetch_page(url: str) -> tuple[list[dict[str, object]], str | None]:
    """Fetch one public Hub API page and its next-page URL."""
    request = Request(url, headers={"Accept": "application/json"})

    for attempt in range(3):
        try:
            with urlopen(request, timeout=20) as response:
                next_page = re.search(r'<([^>]+)>;\s*rel="next"', response.headers.get("Link", ""))
                return json.load(response), next_page[1] if next_page else None
        except (URLError, TimeoutError):
            if attempt == 2:
                raise
            time.sleep(2**attempt)

    raise RuntimeError(f"Unable to retrieve {url}")


def fetch_downloads(kind: str) -> dict[str, int]:
    """Collect all-time downloads by repository ID across all catalog pages."""
    query = urlencode({"author": OWNER, "expand": "downloadsAllTime", "limit": 100})
    url: str | None = f"{HUB_URL}/api/{kind}?{query}"
    counts: dict[str, int] = {}

    while url:
        repositories, next_url = fetch_page(url)
        for repository in repositories:
            repo_id = repository.get("id")
            count = repository.get("downloadsAllTime")

            if not isinstance(repo_id, str) or not repo_id.startswith(f"{OWNER}/"):
                raise ValueError(f"Unexpected Hugging Face repository: {repo_id!r}")
            if type(count) is not int or count < 0:
                raise ValueError(f"Missing or invalid downloadsAllTime for {repo_id}")

            counts[repo_id] = count
        url = next_url

    return counts


def render_group(kind: str, counts: dict[str, int]) -> str:
    """Render one catalog group in the profile's centered layout."""
    base_url = f"{HUB_URL}/datasets" if kind == "datasets" else HUB_URL
    links = []

    for repo_id, count in sorted(counts.items()):
        name = escape(repo_id.split("/", 1)[1])
        url = f"{base_url}/{quote(repo_id)}"
        unit = "download" if count == 1 else "downloads"
        links.append(f'  <a href="{url}">{name}</a> ({count:,} {unit})')

    body = "\n  ·\n".join(links)
    return f'<p align="center">\n  <strong>{kind.title()}:</strong>\n{body}\n</p>'


def main() -> None:
    """Replace the generated catalog after all download counts are available."""
    original = README.read_text(encoding="utf-8")
    if original.count(START) != 1 or original.count(END) != 1 or original.index(START) > original.index(END):
        raise ValueError("Expected one ordered Hugging Face statistics block")

    groups = []
    total = 0

    for kind in ("models", "datasets"):
        counts = fetch_downloads(kind)
        if counts:
            groups.append(render_group(kind, counts))
            total += sum(counts.values())
        print(f"{kind.title()}: {len(counts)} repositories")

    groups.append(f'<p align="center"><strong>All-time downloads: {total:,}</strong></p>')
    before, remainder = original.split(START, 1)
    _, after = remainder.split(END, 1)
    block = "\n\n".join([START, *groups, END])
    updated = before + block + after

    if updated != original:
        README.write_text(updated, encoding="utf-8")

    print(f"Total model and dataset downloads: {total:,}")


if __name__ == "__main__":
    main()

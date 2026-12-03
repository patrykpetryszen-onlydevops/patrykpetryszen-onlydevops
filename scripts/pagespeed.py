#!/usr/bin/env python3
"""Refresh the Lighthouse badges for onlydevops.pl.

Queries the Google PageSpeed Insights API and writes into badges/:
  * one shields.io endpoint-badge JSON file per displayed score
  * pagespeed.json, a summary with the scores, Core Web Vitals and run time

Standard library only. Exits non-zero on any API or parsing problem, so a
failed run never replaces good badges with broken ones.
"""

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

SITE_URL = "https://onlydevops.pl"
API_URL = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"
STRATEGIES = ("mobile", "desktop")
CATEGORIES = ("performance", "accessibility", "seo")
# (badge file, label, strategy, category)
BADGES = (
    ("pagespeed-mobile.json", "PageSpeed mobile", "mobile", "performance"),
    ("pagespeed-desktop.json", "PageSpeed desktop", "desktop", "performance"),
    ("pagespeed-accessibility.json", "Accessibility", "mobile", "accessibility"),
    ("pagespeed-seo.json", "SEO", "mobile", "seo"),
)
# (summary key, Lighthouse audit, decimals)
VITALS = (
    ("first_contentful_paint_ms", "first-contentful-paint", 0),
    ("largest_contentful_paint_ms", "largest-contentful-paint", 0),
    ("total_blocking_time_ms", "total-blocking-time", 0),
    ("cumulative_layout_shift", "cumulative-layout-shift", 3),
)
BADGES_DIR = Path(__file__).resolve().parent.parent / "badges"


def fetch(strategy, api_key):
    """Run Lighthouse on SITE_URL for one strategy and return the PSI response."""
    params = [("url", SITE_URL), ("strategy", strategy), ("key", api_key)]
    params += [("category", category) for category in CATEGORIES]
    request = urllib.request.Request(
        f"{API_URL}?{urllib.parse.urlencode(params)}",
        headers={"Accept": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=180) as response:
        return json.load(response)


def scores(response, strategy):
    """Return category scores (0-100) and Core Web Vitals for one run."""
    result = response["lighthouseResult"]
    runtime_error = result.get("runtimeError")
    if runtime_error:
        raise RuntimeError(f"{strategy}: {runtime_error.get('code')} - {runtime_error.get('message')}")
    run = {}
    for category in CATEGORIES:
        score = result["categories"][category]["score"]
        if score is None:
            raise RuntimeError(f"{strategy}: no {category} score was returned")
        run[category] = round(score * 100)
    for key, audit, decimals in VITALS:
        value = result["audits"][audit]["numericValue"]
        run[key] = round(value) if decimals == 0 else round(value, decimals)
    return run


def badge_color(score):
    """Lighthouse rating: 90+ good, 50-89 needs improvement, below 50 poor."""
    if score >= 90:
        return "green"
    if score >= 50:
        return "orange"
    return "red"


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")


def main():
    api_key = os.environ.get("PSI_API_KEY")
    if not api_key:
        sys.exit("PSI_API_KEY is not set.")

    try:
        runs = {strategy: scores(fetch(strategy, api_key), strategy) for strategy in STRATEGIES}
    except urllib.error.HTTPError as error:
        body = error.read().decode(errors="replace")[:500]
        sys.exit(f"PageSpeed Insights API returned HTTP {error.code}: {body}")
    except (urllib.error.URLError, RuntimeError, KeyError, ValueError) as error:
        sys.exit(f"PageSpeed Insights request failed: {error}")

    BADGES_DIR.mkdir(exist_ok=True)
    for filename, label, strategy, category in BADGES:
        score = runs[strategy][category]
        write_json(BADGES_DIR / filename, {
            "schemaVersion": 1,
            "label": label,
            "message": f"{score}/100",
            "color": badge_color(score),
        })
    write_json(BADGES_DIR / "pagespeed.json", {
        "url": SITE_URL,
        "measured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        **runs,
    })
    print(json.dumps(runs, indent=2))


if __name__ == "__main__":
    main()

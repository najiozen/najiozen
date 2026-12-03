#!/usr/bin/env python3
"""Render metrics/languages.svg from the language byte counts of every repository
owned by the token's user (private ones included).

Privacy rules (the profile repo is public, and so are its Actions logs):
  * no repository name, URL or description is ever printed or written,
  * errors report only the HTTP status code and a generic message,
  * the token is never printed.

Standard library only.
"""
import http.client
import json
import os
import sys
import urllib.error
import urllib.request
from html import escape
from pathlib import Path

API = "https://api.github.com"
OUT = Path(__file__).resolve().parent.parent / "metrics" / "languages.svg"
TOP = 8
MIN_SHARE = 0.01  # below 1% goes to "Other"; integer percentages hide small weekly shifts
# The profile repo itself would add its own script language to the chart.
SELF_REPO = os.environ.get("GITHUB_REPOSITORY") or "najiozen/najiozen"

# GitHub linguist colours (github-linguist/linguist, languages.yml).
COLORS = {
    "TypeScript": "#3178c6", "JavaScript": "#f1e05a", "Rust": "#dea584",
    "Python": "#3572A5", "Go": "#00ADD8", "Shell": "#89e051", "HTML": "#e34c26",
    "CSS": "#663399", "SCSS": "#c6538c", "Vue": "#41b883", "Svelte": "#ff3e00",
    "Astro": "#ff5a03", "Java": "#b07219", "Kotlin": "#A97BFF", "Swift": "#F05138",
    "C": "#555555", "C++": "#f34b7d", "C#": "#178600", "Ruby": "#701516",
    "PHP": "#4F5D95", "Dart": "#00B4AB", "Lua": "#000080", "Zig": "#ec915c",
    "Nix": "#7e7eff", "Dockerfile": "#384d54", "Makefile": "#427819",
    "PowerShell": "#012456", "SQL": "#e38c00", "PLpgSQL": "#336790",
    "TSQL": "#e38c00", "MDX": "#fcb32c", "Jupyter Notebook": "#DA5B0B",
    "Elixir": "#6e4a7e", "Haskell": "#5e5086", "OCaml": "#ef7a08",
    "Scala": "#c22d40", "Clojure": "#db5855", "Perl": "#0298c3", "R": "#198CE7",
    "Objective-C": "#438eff", "HCL": "#844FBA", "Batchfile": "#C1F12E",
    "WebAssembly": "#04133b", "Solidity": "#AA6746", "GLSL": "#5686a5",
    "Handlebars": "#f7931e", "Less": "#1d365d", "Groovy": "#4298b8",
}
OTHER_COLOR = "#6e7681"
FALLBACK = "#8b949e"


def fail(message: str) -> None:
    print(f"error: {message}", file=sys.stderr)
    sys.exit(1)


def get(path: str, token: str):
    req = urllib.request.Request(API + path, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "profile-language-stats",
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as exc:
        # Status code only: the URL and body may contain repository names.
        fail(f"GitHub API returned HTTP {exc.code}")
    except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError):
        fail("network error while calling the GitHub API")
    except ValueError:
        fail("GitHub API returned an unreadable response")


def owned_repos(token: str):
    page = 1
    while True:
        batch = get(f"/user/repos?affiliation=owner&visibility=all&per_page=100&page={page}", token)
        if not isinstance(batch, list):
            fail("unexpected response while listing repositories")
        yield from batch
        if len(batch) < 100:
            return
        page += 1


def collect(token: str):
    totals: dict[str, int] = {}
    saw_private = False
    for repo in owned_repos(token):
        if repo.get("fork") or repo.get("archived"):
            continue
        full_name = repo.get("full_name")
        if not full_name or full_name.lower() == SELF_REPO.lower():
            continue
        if repo.get("private") is True:
            saw_private = True
        langs = get(f"/repos/{full_name}/languages", token)
        if not isinstance(langs, dict):
            fail("unexpected response while reading languages")
        for name, size in langs.items():
            if isinstance(size, int) and size > 0:
                totals[name] = totals.get(name, 0) + size
    return totals, saw_private


def rows_from(totals: dict[str, int]):
    total = sum(totals.values())
    ranked = sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))
    shown = [(name, size) for name, size in ranked if size / total >= MIN_SHARE][:TOP]
    rows = [(name, size / total, COLORS.get(name, FALLBACK)) for name, size in shown]
    rest = total - sum(size for _, size in shown)
    if rest:
        rows.append(("Other", rest / total, OTHER_COLOR))
    return rows


def pct(share: float) -> str:
    value = round(share * 100)
    return "<1%" if value < 1 else f"{value}%"


def render(rows) -> str:
    width, row_h, top = 840, 30, 112
    bar_x, bar_w = 210, 520
    height = top + row_h * len(rows) + 46
    font = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="Language distribution across all repositories">',
        f"  <style>text {{ font-family: {font}; font-size: 16px; fill: #c9d1d9; }} "
        ".prompt { fill: #3fb950; } .muted { fill: #8b949e; }</style>",
        f'  <rect x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="12" fill="#0d1117" stroke="#30363d"/>',
        f'  <path d="M1 43H{width - 1}" stroke="#30363d"/>',
        '  <circle cx="23" cy="23" r="6" fill="#ff5f56"/>',
        '  <circle cx="43" cy="23" r="6" fill="#ffbd2e"/>',
        '  <circle cx="63" cy="23" r="6" fill="#27c93f"/>',
        f'  <text x="{width // 2}" y="29" text-anchor="middle" class="muted">naji@dev: ~/stats</text>',
        '  <text x="24" y="80" xml:space="preserve"><tspan class="prompt">~ $ </tspan><tspan>langs --all</tspan></text>',
    ]
    for i, (name, share, color) in enumerate(rows):
        y = top + i * row_h
        fill_w = max(2.0, round(bar_w * share, 1))
        out += [
            f'  <circle cx="30" cy="{y - 5}" r="5" fill="{color}"/>',
            f'  <text x="44" y="{y}">{escape(name)}</text>',
            f'  <rect x="{bar_x}" y="{y - 11}" width="{bar_w}" height="10" rx="5" fill="#161b22"/>',
            f'  <rect x="{bar_x}" y="{y - 11}" width="{fill_w}" height="10" rx="5" fill="{color}"/>',
            f'  <text x="{width - 24}" y="{y}" text-anchor="end" class="muted">{escape(pct(share))}</text>',
        ]
    out.append(f'  <text x="24" y="{height - 22}" xml:space="preserve"><tspan class="prompt">~ $ </tspan></text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def run() -> None:
    token = os.environ.get("METRICS_TOKEN", "").strip()
    if not token:
        fail("METRICS_TOKEN is not set")
    totals, saw_private = collect(token)
    if not saw_private:
        # Token scope is probably wrong (e.g. only public repos selected); a public-only
        # chart would be silently misleading, so keep the existing svg.
        fail("no private repositories visible to the token")
    if not totals:
        fail("no language data found; leaving the existing svg unchanged")
    rows = rows_from(totals)
    tmp = OUT.with_suffix(".svg.tmp")
    tmp.write_text(render(rows), encoding="utf-8")
    tmp.replace(OUT)
    print("ok")
    for name, share, _ in rows:
        print(f"  {name:<20} {pct(share):>4}")


def main() -> None:
    try:
        run()
    except SystemExit:
        raise
    except Exception:
        # No traceback: it could carry a URL, and URLs carry repository names.
        fail("unexpected error")


if __name__ == "__main__":
    main()

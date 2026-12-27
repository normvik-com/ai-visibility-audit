#!/usr/bin/env python3
"""Zero-dependency AI visibility audit for a site.

Checks:
  * robots.txt exists and is readable;
  * explicit, public-allowing groups for search AI crawlers
    (OAI-SearchBot, ChatGPT-User, PerplexityBot, Claude-SearchBot);
  * explicit groups for training crawlers
    (GPTBot, Google-Extended, ClaudeBot, CCBot, Bytespider);
  * search and training crawlers are separated into different groups;
  * /llms.txt, /llms-full.txt and /ai.txt return 200 and are non-empty;
  * an HTML page exposes <link rel="alternate" type="text/markdown">;
  * the home page has valid JSON-LD;
  * the home page has server-rendered text without JavaScript.

Usage:
    python3 audit.py https://normvik.com
    python3 audit.py https://example.com --json

Requires Python 3.9+ and standard library only.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import urllib.error
import urllib.request
from urllib.parse import urljoin, urlparse

UA = "NormvikAIVisibilityAudit/1.0 (+https://normvik.com/tools/ai-visibility-generator/)"
SEARCH_BOTS = ["OAI-SearchBot", "ChatGPT-User", "PerplexityBot", "Claude-SearchBot"]
TRAIN_BOTS = ["GPTBot", "Google-Extended", "ClaudeBot", "CCBot", "Bytespider"]
MARKDOWN_CHECK_PATHS = ["", "tools/", "resources/srs-guide/"]


def fetch(url: str, timeout: int = 20) -> tuple[int, str, bytes]:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return response.status, response.headers.get("Content-Type", ""), response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, (exc.headers.get("Content-Type", "") if exc.headers else ""), b""
    except Exception:
        return 0, "", b""


def parse_robots(text: str) -> list[tuple[list[str], list[tuple[str, str]]]]:
    groups: list[tuple[list[str], list[tuple[str, str]]]] = []
    agents: list[str] = []
    rules: list[tuple[str, str]] = []
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        key, value = (part.strip() for part in line.split(":", 1))
        key = key.lower()
        if key == "user-agent":
            if rules:
                groups.append((agents, rules))
                agents = []
                rules = []
            agents.append(value.lower())
        elif key in ("allow", "disallow"):
            rules.append((key, value))
    if agents or rules:
        groups.append((agents, rules))
    return groups


def agent_public_access(groups, agent: str) -> tuple[bool, bool]:
    """Return (explicitly_present, allowed_at_root)."""
    rules: list[tuple[str, str]] = []
    present = False
    for agents, group_rules in groups:
        if agent.lower() in agents:
            present = True
            rules.extend(group_rules)
    if not present:
        return False, False
    matches = []
    for kind, path in rules:
        if not path:
            matches.append((0, "allow" if kind == "allow" else "disallow"))
        elif "/".startswith(path) or path == "/":
            matches.append((len(path), kind))
    if not matches:
        return True, True
    # Longest path wins; Allow wins on an equal-length tie.
    best = max(matches, key=lambda item: (item[0], 1 if item[1] == "allow" else 0))
    return True, best[1] == "allow"


def find_markdown_alternate(page: str) -> bool:
    for tag in re.findall(r"<link\b[^>]*>", page, flags=re.IGNORECASE | re.DOTALL):
        if re.search(r"rel\s*=\s*[\"'][^\"']*alternate", tag, re.IGNORECASE) and re.search(
            r"type\s*=\s*[\"']text/markdown", tag, re.IGNORECASE
        ):
            return True
    return False


def jsonld_valid(page: str) -> tuple[bool, int]:
    blocks = re.findall(
        r"<script[^>]*type\s*=\s*[\"']application/ld\+json[\"'][^>]*>(.*?)</script>",
        page,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if not blocks:
        return False, 0
    valid = 0
    for block in blocks:
        try:
            data = json.loads(block.strip())
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and data.get("@type"):
            valid += 1
        elif isinstance(data, list) and any(isinstance(item, dict) and item.get("@type") for item in data):
            valid += 1
    return valid > 0, len(blocks)


def visible_text(page: str) -> str:
    page = re.sub(r"<script\b.*?</script>", " ", page, flags=re.IGNORECASE | re.DOTALL)
    page = re.sub(r"<style\b.*?</style>", " ", page, flags=re.IGNORECASE | re.DOTALL)
    page = re.sub(r"<[^>]+>", " ", page)
    return re.sub(r"\s+", " ", html.unescape(page)).strip()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="site root, for example https://normvik.com")
    parser.add_argument("--timeout", type=int, default=20)
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON")
    args = parser.parse_args()

    root = args.url if args.url.endswith("/") else args.url + "/"
    parsed = urlparse(root)
    if parsed.scheme not in ("http", "https"):
        print("URL must start with http:// or https://", file=sys.stderr)
        return 2
    base = f"{parsed.scheme}://{parsed.netloc}/"

    results: list[tuple[str, bool, str]] = []

    # robots.txt
    robots_status, _, robots_raw = fetch(urljoin(base, "robots.txt"), args.timeout)
    robots_text = robots_raw.decode("utf-8", "replace")
    robots_ok = robots_status == 200 and bool(robots_text.strip())
    results.append(("robots.txt is reachable", robots_ok, f"HTTP {robots_status}"))
    groups = parse_robots(robots_text) if robots_ok else []

    present_search = []
    allowed_search = []
    for bot in SEARCH_BOTS:
        present, allowed = agent_public_access(groups, bot)
        present_search.append(present)
        allowed_search.append(allowed)
    results.append(
        (
            "search AI crawlers are explicit and allowed",
            all(present_search) and all(allowed_search),
            ", ".join(
                f"{bot}={'ok' if allowed else 'missing/blocked'}"
                for bot, allowed in zip(SEARCH_BOTS, allowed_search)
            ),
        )
    )

    present_train = [agent_public_access(groups, bot)[0] for bot in TRAIN_BOTS]
    results.append(
        (
            "training crawlers are explicitly documented",
            all(present_train),
            ", ".join(f"{bot}={'ok' if ok else 'missing'}" for bot, ok in zip(TRAIN_BOTS, present_train)),
        )
    )

    mixed = any(
        any(bot.lower() in agents for bot in SEARCH_BOTS)
        and any(bot.lower() in agents for bot in TRAIN_BOTS)
        for agents, _ in groups
    )
    results.append(
        (
            "search and training crawlers are separated",
            bool(groups) and not mixed and all(present_search) and all(present_train),
            "one or more groups mix search and training crawlers" if mixed else "separate groups",
        )
    )

    # AI-readable files
    for path in ("llms.txt", "llms-full.txt", "ai.txt"):
        status, _, body = fetch(urljoin(base, path), args.timeout)
        text = body.decode("utf-8", "replace").strip()
        results.append((f"{path} returns 200 and is non-empty", status == 200 and bool(text), f"HTTP {status}, {len(text)} chars"))

    # Markdown alternate link on a representative page
    markdown_ok = False
    markdown_page = ""
    for path in MARKDOWN_CHECK_PATHS:
        page_url = urljoin(base, path)
        status, _, body = fetch(page_url, args.timeout)
        if status == 200 and find_markdown_alternate(body.decode("utf-8", "replace")):
            markdown_ok = True
            markdown_page = page_url
            break
    results.append(
        (
            "markdown alternate link is exposed",
            markdown_ok,
            markdown_page or "checked " + ", ".join(urljoin(base, p) for p in MARKDOWN_CHECK_PATHS),
        )
    )

    # Homepage: JSON-LD and server-rendered text
    home_status, _, home_raw = fetch(base, args.timeout)
    home = home_raw.decode("utf-8", "replace")
    ld_ok, ld_count = jsonld_valid(home)
    results.append(("valid JSON-LD is present on the home page", home_status == 200 and ld_ok, f"HTTP {home_status}, {ld_count} JSON-LD block(s), {1 if ld_ok else 0} valid"))

    body_len = len(visible_text(home))
    results.append(("home page has server-rendered text (no JS)", home_status == 200 and body_len >= 500, f"{body_len} visible chars"))

    passed = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    score = round(passed / total * 100) if total else 0

    if args.json:
        print(
            json.dumps(
                {
                    "url": root,
                    "passed": passed,
                    "total": total,
                    "score": score,
                    "checks": [{"name": name, "pass": ok, "detail": detail} for name, ok, detail in results],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(f"AI visibility audit — {root}")
        print("=" * 60)
        for name, ok, detail in results:
            print(f"[{'PASS' if ok else 'FAIL'}] {name}")
            print(f"       {detail}")
        print("=" * 60)
        print(f"{passed}/{total} checks passed — {score}%")

    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())

# AI visibility audit

**A zero-dependency Python CLI to audit robots.txt, llms.txt, llms-full.txt, ai.txt and Markdown availability for AI search crawlers — by Normvik.**

> **Need to generate robots.txt, llms.txt and ai.txt without writing by hand? Use the browser generator → https://normvik.com/tools/ai-visibility-generator/**
>
> Method and context: [AI search visibility](https://normvik.com/services/ai-search-visibility/) · [Normvik tools](https://normvik.com/tools/)

The audit is read-only and standard-library only: no `pip install`, no account, no cookies.

## What it checks

1. `robots.txt` is reachable and parseable.
2. Search AI crawlers are **explicitly allowed**: `OAI-SearchBot`, `ChatGPT-User`, `PerplexityBot`, `Claude-SearchBot`.
3. Training crawlers are **explicitly documented** in separate groups: `GPTBot`, `Google-Extended`, `ClaudeBot`, `CCBot`, `Bytespider`.
4. Search and training crawlers are not mixed into one group.
5. `llms.txt`, `llms-full.txt` and `ai.txt` return 200 and are non-empty.
6. A site page exposes `<link rel="alternate" type="text/markdown">` (checked on the root, `/tools/` and the SRS guide).
7. The home page has valid JSON-LD.
8. The home page has substantive server-rendered text without JavaScript.

## Usage

```sh
python3 audit.py https://normvik.com
python3 audit.py https://normvik.com --json
```

Exit code is `0` when all checks pass and `1` when any check fails. No external dependencies; Python 3.9+.

Example output:

```text
AI visibility audit — https://normvik.com/
============================================================
[PASS] robots.txt is reachable
       HTTP 200
...
10/10 checks passed — 100%
```

## Examples

- [`examples/robots.txt`](examples/robots.txt) — separate search and training crawler groups.
- [`examples/llms.txt`](examples/llms.txt) — a minimal `llms.txt` starting point.
- [`examples/ai.txt`](examples/ai.txt) — a human-readable AI access and citation policy.

## Notes

- `robots.txt` is advisory; search engines may ignore it. A policy still needs business approval.
- Disallowing training crawlers while allowing search crawlers is a legitimate choice; this tool checks that the two classes are stated separately, not that training must be allowed.
- Server-rendered text is checked from raw HTML because many AI crawlers do not execute JavaScript.
- JSON-LD validity is structural; it checks that blocks parse and have `@type`, not that every schema.org property is correct.

## License

MIT — see [LICENSE](LICENSE).

Normvik · https://normvik.com/ · https://github.com/normvik-com

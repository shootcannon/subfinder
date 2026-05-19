# Subdomain Finder

A pure-crawling subdomain discovery tool written in Python. It enumerates
subdomains of a target root domain by recursively crawling its public web
content and extracting any hostnames it encounters. No third-party APIs, no
DNS brute-forcing, and no wordlist guessing are used.

---

## Table of Contents

- [Overview](#overview)
- [How It Works](#how-it-works)
- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Usage](#usage)
- [Command-Line Options](#command-line-options)
- [Output Format](#output-format)
- [Examples](#examples)
- [Limitations](#limitations)
- [Notes](#notes)
- [Disclaimer](#disclaimer)
- [License](#license)

---

## Overview

Most subdomain finders rely on one of two strategies:

1. Querying third-party data sources (certificate transparency logs, passive
   DNS providers, search engine APIs).
2. Brute-forcing a wordlist against DNS or virtual-host headers.

This tool deliberately uses **neither**. Instead, it performs a focused
breadth-first crawl starting from the target's homepage, parses every fetched
resource (HTML, JavaScript, JSON, XML, plain text), and extracts any hostname
that matches the target root domain. Every newly discovered subdomain is then
queued as an additional crawl seed, producing a self-expanding discovery loop.

The result is a list of subdomains that are **actually referenced somewhere on
the target's own web surface** — making the findings inherently relevant and
free of false positives caused by guessing.

---

## How It Works

1. **Seeding.** The crawler starts from four canonical entry points:
   `https://target`, `http://target`, `https://www.target`, and
   `http://www.target`.
2. **Fetching.** Each URL in the queue is requested with a realistic browser
   User-Agent. Redirects are followed, and the final landing host is recorded.
3. **Parsing.** Responses are parsed with BeautifulSoup to extract URLs from
   common attributes: `a[href]`, `link[href]`, `script[src]`, `img[src]`,
   `iframe[src]`, `form[action]`, `source[src]`, `video[src]`, `audio[src]`,
   `object[data]`, `embed[src]`, and `area[href]`.
4. **Regex sweep.** In addition to structured parsing, the raw response body
   is scanned with two regular expressions: one for absolute URLs and one for
   bare hostnames. This captures references embedded inside inline scripts,
   JSON payloads, comments, and minified bundles.
5. **Filtering.** Every extracted host is checked against the target root
   domain. Only hosts equal to the root or ending with `.root` are accepted.
6. **Expansion.** Each newly accepted subdomain is automatically enqueued as a
   fresh crawl seed, allowing the crawler to walk between subdomains within
   the same organization.
7. **Termination.** The crawler stops when the queue is empty or the
   configured maximum page count is reached.

---

## Features

- Pure crawling. No external APIs, no wordlists, no DNS brute-force.
- Recursive expansion. Newly found subdomains are crawled in turn.
- Robust extraction. Parses HTML attributes and sweeps raw bodies with regex
  to catch URLs hidden in JavaScript bundles and JSON.
- Streaming output. Subdomains are printed the moment they are discovered.
- Configurable scope. Maximum page count, request timeout, and same-host-only
  mode are exposed as flags.
- Optional file output. Results can be saved to a sorted, deduplicated list.
- Graceful interruption. `Ctrl+C` cleanly stops the crawl and reports totals.

---

## Requirements

- Python 3.8 or newer
- `requests`
- `beautifulsoup4`

---

## Installation

Clone or download the repository, then install the dependencies:

```bash
pip install requests beautifulsoup4
```

Or, if you prefer a virtual environment:

```bash
python -m venv venv
source venv/bin/activate     # On Windows: venv\Scripts\activate
pip install requests beautifulsoup4
```

---

## Usage

Basic invocation:

```bash
python main.py example.com
```

The target may be given as a bare domain (`example.com`), with a scheme
(`https://example.com`), or with a `www.` prefix; the input is normalized
internally.

---

## Command-Line Options

| Flag                     | Description                                                                 | Default |
|--------------------------|-----------------------------------------------------------------------------|---------|
| `domain`                 | The root domain to enumerate (positional, required).                        | -       |
| `-n`, `--max-pages`      | Maximum number of pages the crawler is allowed to fetch.                    | `200`   |
| `-t`, `--timeout`        | HTTP request timeout in seconds.                                            | `10`    |
| `-o`, `--output FILE`    | Write the final deduplicated, sorted list of subdomains to `FILE`.          | -       |
| `--same-host-only`       | Restrict link-following to the current host. Reduces coverage; faster runs. | off     |
| `-q`, `--quiet`          | Suppress progress logging on stderr.                                        | off     |

---

## Output Format

The tool prints two types of lines:

- **Subdomains** are printed to **stdout** with the prefix `[SUBDOMAIN]`,
  one per line, in the order they are discovered. Example:

  ```
  [SUBDOMAIN] api.example.com
  [SUBDOMAIN] blog.example.com
  ```

- **Progress messages** are printed to **stderr** with the prefix `[crawl ...]`
  and contain only the hostname currently being fetched. These are diagnostic
  output and can be silenced with `-q`.

This separation lets you pipe the subdomain list cleanly while still watching
progress in the terminal:

```bash
python main.py example.com 2>/dev/null | tee results.txt
```

---

## Examples

Crawl up to 500 pages and save the results:

```bash
python main.py example.com -n 500 -o subdomains.txt
```

Run silently and save only the final list:

```bash
python main.py example.com -q -o subdomains.txt
```

Stay strictly on the same host (no jumping between subdomains):

```bash
python main.py example.com --same-host-only
```

Pipe the clean list of subdomains into another tool:

```bash
python main.py example.com -q | sort -u > subdomains.txt
```

---

## Limitations

- **Coverage depends on what is publicly linked.** If a subdomain is never
  referenced anywhere on the target's reachable web surface, this tool will
  not find it. That is a deliberate trade-off for the no-API, no-guessing
  design.
- **JavaScript is not executed.** Hostnames built dynamically at runtime
  (e.g., string concatenation in single-page applications) may be missed
  unless the literal string appears in the bundled source.
- **Authentication walls block coverage.** Pages behind logins, paywalls, or
  IP restrictions cannot be crawled.
- **Robots.txt and rate limits are not honored automatically.** Operators are
  responsible for respecting the target's policies.

---

## Notes

> **Note 1.** This is a crawling tool, not a brute-forcer. The output is
> always a subset of what other techniques (such as certificate transparency
> or DNS enumeration) might find. The advantage is precision: every result
> is grounded in evidence found on the target itself.

> **Note 2.** The crawler issues real HTTP requests to the target. On slow
> or unstable connections, increase `--timeout`. On large targets, increase
> `--max-pages` so the crawler does not stop prematurely.

> **Note 3.** When `--same-host-only` is enabled, the crawler will still
> **record** subdomains it sees on other hosts, but it will not follow
> links into them. This is useful when you want a quick inventory without
> a long-running crawl.

> **Note 4.** All output is streamed. If the program is interrupted with
> `Ctrl+C`, every subdomain printed before the interrupt is already valid
> and can be safely used.

> **Note 5.** The `[SUBDOMAIN]` prefix on stdout is intentional. It makes
> it trivial to filter results with `grep '^\[SUBDOMAIN\]' results.log`
> when the output is mixed with logs.

> **Note 6.** No data is sent anywhere except to the target domain itself.
> The tool performs no telemetry, no analytics, and no third-party calls.

---

## Disclaimer

This tool is provided strictly for legitimate purposes, including but not
limited to authorized security assessments, asset inventory of systems you
own or operate, bug bounty engagements within the program's defined scope,
and academic research. Running this tool against systems for which you do
not have explicit, documented permission may violate computer-misuse laws
in your jurisdiction. The authors and contributors accept no liability for
misuse. You are solely responsible for ensuring that your use of this tool
is lawful.

---
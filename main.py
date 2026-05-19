import argparse
import re
import sys
from collections import deque
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}

URL_REGEX = re.compile(
    r"https?://[a-zA-Z0-9.\-_]+(?:/[^\s\"'<>()]*)?",
    re.IGNORECASE,
)

HOST_REGEX = re.compile(
    r"(?:[a-zA-Z0-9](?:[a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?\.)+"
    r"[a-zA-Z0-9](?:[a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?"
)


def normalize_domain(domain: str) -> str:
    domain = domain.strip().lower()
    if domain.startswith("http://") or domain.startswith("https://"):
        domain = urlparse(domain).netloc
    if domain.startswith("www."):
        domain = domain[4:]
    return domain


def is_subdomain_of(host: str, root: str) -> bool:
    host = host.lower().strip(".")
    return host == root or host.endswith("." + root)


def extract_links(html: str, base_url: str) -> set:
    links = set()
    try:
        soup = BeautifulSoup(html, "html.parser")
    except Exception:
        soup = None

    if soup:
        attrs = [
            ("a", "href"),
            ("link", "href"),
            ("script", "src"),
            ("img", "src"),
            ("iframe", "src"),
            ("form", "action"),
            ("source", "src"),
            ("video", "src"),
            ("audio", "src"),
            ("object", "data"),
            ("embed", "src"),
            ("area", "href"),
        ]
        for tag, attr in attrs:
            for el in soup.find_all(tag):
                val = el.get(attr)
                if val:
                    links.add(urljoin(base_url, val.strip()))

    for match in URL_REGEX.findall(html):
        links.add(match)

    return links


def extract_hosts(text: str) -> set:
    hosts = set()
    for match in HOST_REGEX.findall(text):
        hosts.add(match.lower().strip("."))
    return hosts


class SubdomainCrawler:
    def __init__(self, root_domain, max_pages=200, timeout=10,
                 same_host_only=False, verbose=True):
        self.root = normalize_domain(root_domain)
        self.max_pages = max_pages
        self.timeout = timeout
        self.same_host_only = same_host_only
        self.verbose = verbose

        self.visited = set()
        self.queue = deque()
        self.subdomains = set()
        self.session = requests.Session()
        self.session.headers.update(HEADERS)

    def log(self, msg):
        if self.verbose:
            print(msg, file=sys.stderr)

    def add_seed(self, url):
        self.queue.append(url)

    def record_host(self, host):
        if is_subdomain_of(host, self.root) and host not in self.subdomains:
            self.subdomains.add(host)
            print(f"[SUBDOMAIN] {host}", flush=True)
            if host != self.root:
                for scheme in ("https", "http"):
                    seed = f"{scheme}://{host}/"
                    if seed not in self.visited:
                        self.queue.append(seed)

    def crawl(self):
        while self.queue and len(self.visited) < self.max_pages:
            url = self.queue.popleft()
            if url in self.visited:
                continue
            self.visited.add(url)

            parsed = urlparse(url)
            host = parsed.netloc.lower()
            if not is_subdomain_of(host, self.root):
                continue

            self.record_host(host)
            self.log(f"[crawl {len(self.visited)}/{self.max_pages}] {host}")

            try:
                resp = self.session.get(url, timeout=self.timeout, allow_redirects=True)
            except requests.RequestException as e:
                self.log(f"[!] error: {e}")
                continue

            final_host = urlparse(str(resp.url)).netloc.lower()
            self.record_host(final_host)

            if resp.status_code >= 400:
                continue

            ctype = resp.headers.get("Content-Type", "").lower()
            text = resp.text

            for h in extract_hosts(text):
                self.record_host(h)

            if "html" in ctype or "xml" in ctype or ctype == "":
                links = extract_links(text, str(resp.url))
            else:
                links = set(URL_REGEX.findall(text))

            for link in links:
                p = urlparse(link)
                if p.scheme not in ("http", "https"):
                    continue
                lhost = p.netloc.lower()
                if not lhost:
                    continue
                self.record_host(lhost)
                if is_subdomain_of(lhost, self.root):
                    if self.same_host_only and lhost != host:
                        continue
                    norm = p._replace(fragment="").geturl()
                    if norm not in self.visited:
                        self.queue.append(norm)


def main():
    parser = argparse.ArgumentParser(
        description="Pure-crawling subdomain finder (no API, no wordlist guessing)."
    )
    parser.add_argument("domain", help="Target root domain (e.g. example.com)")
    parser.add_argument("-n", "--max-pages", type=int, default=200,
                        help="Maximum pages to crawl (default: 200)")
    parser.add_argument("-t", "--timeout", type=int, default=10,
                        help="HTTP request timeout in seconds (default: 10)")
    parser.add_argument("-o", "--output", help="Write found subdomains to a file")
    parser.add_argument("--same-host-only", action="store_true",
                        help="Only follow links on the same host (less coverage)")
    parser.add_argument("-q", "--quiet", action="store_true",
                        help="Suppress progress logs")
    args = parser.parse_args()

    root = normalize_domain(args.domain)
    crawler = SubdomainCrawler(
        root_domain=root,
        max_pages=args.max_pages,
        timeout=args.timeout,
        same_host_only=args.same_host_only,
        verbose=not args.quiet,
    )

    for scheme in ("https", "http"):
        for prefix in ("", "www."):
            crawler.add_seed(f"{scheme}://{prefix}{root}/")

    try:
        crawler.crawl()
    except KeyboardInterrupt:
        print("\n[!] Interrupted by user", file=sys.stderr)

    print(f"\n[=] Done. Found {len(crawler.subdomains)} unique hosts under {root}",
          file=sys.stderr)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            for sd in sorted(crawler.subdomains):
                f.write(sd + "\n")
        print(f"[=] Saved to {args.output}", file=sys.stderr)


if __name__ == "__main__":
    main()

"""How every command that fetches from someone else's server behaves.

The user agent is not built in: whoever runs a fetch sets SEMA_USER_AGENT, in the environment or
in ml/.env, and it must say how to reach them (an email address or a URL). Requests then carry the
name of the person making them, so a collection that sees them can get in touch instead of
guessing, and nobody's downloads go out under someone else's name.

Each host is asked one request at a time, at most one a second (longer if its robots.txt sets a
Crawl-delay), and nothing its robots.txt disallows for this user agent is fetched.
"""

from __future__ import annotations

import os
import re
import threading
import time
from pathlib import Path
from urllib import robotparser
from urllib.parse import urlparse

import httpx

ENV = "SEMA_USER_AGENT"
DELAY = 1.0                 # seconds between requests to one host
_CONTACT = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+|https?://\S+")


def _dotenv(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    pairs = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        name, sep, value = line.partition("=")
        if sep and not name.strip().startswith("#"):
            pairs[name.strip()] = value.strip().strip("'\"")
    return pairs


def user_agent(env_file: Path = Path(".env")) -> str:
    """The runner's own user agent, or a stop with how to set one."""
    agent = os.environ.get(ENV) or _dotenv(env_file).get(ENV, "")
    if not agent:
        raise SystemExit(
            f"Set {ENV} before fetching anything, in the environment or in ml/.env, e.g.\n"
            f"    {ENV}='my-coin-project/1.0 (coin photo research; me@example.com)'\n"
            "Every request carries it, so the collections you fetch from can reach you.")
    if not _CONTACT.search(agent):
        raise SystemExit(f"{ENV} must include an email address or a URL, so the collections "
                         "you fetch from can reach you.")
    return agent


class Hosts:
    """robots.txt and spacing, per host. Safe to share between threads."""

    def __init__(self, client: httpx.Client, agent: str, delay: float = DELAY) -> None:
        self._client, self._agent, self._delay = client, agent, delay
        self._lock = threading.Lock()
        self._host_locks: dict[str, threading.Lock] = {}
        self._robots: dict[str, robotparser.RobotFileParser | None] = {}
        self._next: dict[str, float] = {}

    def _for(self, host: str) -> threading.Lock:
        with self._lock:
            return self._host_locks.setdefault(host, threading.Lock())

    def _rules(self, url: str) -> robotparser.RobotFileParser | None:
        parts = urlparse(url)
        host = parts.netloc
        if host not in self._robots:
            rules = robotparser.RobotFileParser()
            try:
                response = self._client.get(f"{parts.scheme}://{host}/robots.txt")
                if response.status_code in (401, 403):
                    rules.disallow_all = True
                elif response.status_code == 200:
                    rules.parse(response.text.splitlines())
                else:                   # no robots.txt: nothing is disallowed
                    rules = None
            except httpx.HTTPError:
                rules = None
            self._robots[host] = rules
            self._next[host] = time.monotonic() + self._spacing(host)
        return self._robots[host]

    def _spacing(self, host: str) -> float:
        rules = self._robots.get(host)
        crawl_delay = rules.crawl_delay(self._agent) if rules else None
        return max(self._delay, float(crawl_delay or 0))

    def allowed(self, url: str) -> bool:
        with self._for(urlparse(url).netloc):
            rules = self._rules(url)
        return rules is None or rules.can_fetch(self._agent, url)

    def get(self, url: str, headers: dict | None = None) -> httpx.Response:
        """One request, after the host's last one has had its spacing."""
        host = urlparse(url).netloc
        with self._for(host):
            self._rules(url)
            wait = self._next.get(host, 0.0) - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            try:
                return self._client.get(url, headers=headers)
            finally:
                self._next[host] = time.monotonic() + self._spacing(host)

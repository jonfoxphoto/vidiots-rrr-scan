#!/usr/bin/env python3
"""
RRR @ Vidiots ticket watcher.

Checks the Vidiots Coming Soon page and the RRR movie page. When RRR shows up
with online ticket links (/purchase/...), it pings you on Discord
(and optionally emails you). It remembers which
showtimes it has already told you about (state.json) so you only get one email
per new showtime.

Uses only the Python standard library.

Environment variables (set as GitHub Actions secrets):
  DISCORD_WEBHOOK_URL  Discord webhook to post alerts to
  DISCORD_USER_ID      your Discord user ID, to @mention you (e.g. 619599907577135107)
  -- optional email backup (only used if SMTP_HOST and MAIL_TO are set) --
  SMTP_HOST   e.g. smtp.gmail.com
  SMTP_PORT   e.g. 465 (SSL) or 587 (STARTTLS)
  SMTP_USER   login for the SMTP server
  SMTP_PASS   password / app password
  MAIL_TO     where to send alerts
  MAIL_FROM   optional; defaults to SMTP_USER
  TEST_EMAIL  if "true", send a test email and exit
"""

import json
import os
import re
import smtplib
import ssl
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from html import unescape
from pathlib import Path
from urllib.parse import urljoin

BASE = "https://vidiotsfoundation.org"
COMING_SOON_URL = f"{BASE}/coming-soon/"
MOVIE_URL = f"{BASE}/movies/rrr/"
STATE_FILE = Path(__file__).with_name("state.json")
HEARTBEAT_DAYS = 30  # keeps the GitHub schedule from being auto-disabled

ANCHOR_RE = re.compile(r"<a\b[^>]*?href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", re.I | re.S)
TAG_RE = re.compile(r"<[^>]+>")


def fetch(url: str) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (personal RRR showtime watcher; checks every 10 min)",
            "Accept": "text/html",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8", errors="replace")


def text_of(fragment: str) -> str:
    return re.sub(r"\s+", " ", unescape(TAG_RE.sub(" ", fragment))).strip()


def anchors(html: str):
    """Yield (start_index, absolute_href, link_text) for every <a href>."""
    for m in ANCHOR_RE.finditer(html):
        yield m.start(), urljoin(BASE, unescape(m.group(1))), text_of(m.group(2))


def is_rrr_link(href: str) -> bool:
    return href.split("?")[0].split("#")[0].rstrip("/").endswith("/movies/rrr")


def purchase_links(fragment: str):
    return {href: label for _, href, label in anchors(fragment) if "/purchase/" in href}


def rrr_block_on_coming_soon(html: str):
    """Return the chunk of the Coming Soon page belonging to RRR, or None.

    Each movie block starts with links to /movies/<slug>/. We take everything
    from the first RRR link up to the first link to a *different* movie.
    """
    links = list(anchors(html))
    start = next((pos for pos, href, _ in links if is_rrr_link(href)), None)
    if start is None:
        return None
    end = len(html)
    for pos, href, _ in links:
        if pos > start and "/movies/" in href and not is_rrr_link(href):
            end = pos
            break
    return html[start:end]


def load_state() -> dict:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text() or "{}")
    return {}


def save_state(state: dict) -> None:
    STATE_FILE.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")


def send_email(subject: str, body: str) -> None:
    host = os.environ["SMTP_HOST"]
    port = int(os.environ.get("SMTP_PORT") or "465")
    user = os.environ["SMTP_USER"]
    password = os.environ["SMTP_PASS"]
    to = os.environ["MAIL_TO"]
    sender = os.environ.get("MAIL_FROM") or user

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to
    msg.set_content(body)

    ctx = ssl.create_default_context()
    if port == 465:
        with smtplib.SMTP_SSL(host, port, context=ctx, timeout=30) as s:
            s.login(user, password)
            s.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=30) as s:
            s.starttls(context=ctx)
            s.login(user, password)
            s.send_message(msg)
    print(f"Email sent: {subject}")


def send_discord(subject: str, body: str) -> None:
    url = os.environ["DISCORD_WEBHOOK_URL"]
    user_id = os.environ.get("DISCORD_USER_ID", "").strip()
    mention = f"<@{user_id}> " if user_id else ""
    content = f"{mention}**{subject}**\n{body}"[:2000]  # Discord message limit
    payload = {
        "content": content,
        "allowed_mentions": {"users": [user_id] if user_id else []},
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "User-Agent": "DiscordBot (https://github.com, 1.0) rrr-watch",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        print(f"Discord message sent ({resp.status}): {subject}")


def notify(subject: str, body: str) -> None:
    """Send via Discord (if configured) and email (if configured)."""
    sent = False
    if os.environ.get("DISCORD_WEBHOOK_URL"):
        send_discord(subject, body)
        sent = True
    if os.environ.get("SMTP_HOST") and os.environ.get("MAIL_TO"):
        send_email(subject, body)
        sent = True
    if not sent:
        raise RuntimeError("No notifier configured: set DISCORD_WEBHOOK_URL (and/or SMTP_* + MAIL_TO).")


def check(coming_soon_html: str, movie_html: str, state: dict):
    """Pure decision logic. Returns (emails_to_send, new_state)."""
    state = dict(state)
    notified = set(state.get("notified_purchase_links", []))
    emails = []

    block = rrr_block_on_coming_soon(coming_soon_html)
    listed = block is not None

    tickets = {}
    if block:
        tickets.update(purchase_links(block))
    tickets.update(purchase_links(movie_html))  # showtime buttons on the RRR page itself

    new = {h: l for h, l in tickets.items() if h not in notified}

    if new:
        lines = "\n".join(f"  • {label or 'Showtime'} → {href}" for href, label in sorted(new.items()))
        emails.append((
            "🎟️ RRR tickets are on sale at Vidiots!",
            "RRR is back on the Vidiots schedule and online tickets are available.\n\n"
            f"New showtimes:\n{lines}\n\n"
            f"Movie page: {MOVIE_URL}\nComing Soon: {COMING_SOON_URL}\n\n"
            "These sell out fast — go!\n",
        ))
        notified |= set(new)
    elif listed and not tickets and not state.get("listed_without_tickets_notified"):
        # Listed but no online tickets yet (or walk-up only). Heads-up, once.
        emails.append((
            "👀 RRR just appeared on Vidiots' Coming Soon page",
            "RRR is listed on the Coming Soon page, but no online ticket links are up yet "
            "(it may be walk-up only, or tickets haven't opened). "
            "You'll get another email the moment ticket links appear.\n\n"
            f"Coming Soon: {COMING_SOON_URL}\nMovie page: {MOVIE_URL}\n",
        ))
        state["listed_without_tickets_notified"] = True

    if not listed and not tickets:
        # RRR's run is over; reset so its next return triggers a fresh heads-up.
        state["listed_without_tickets_notified"] = False

    state["notified_purchase_links"] = sorted(notified)
    state["rrr_listed"] = listed
    state["current_purchase_links"] = sorted(tickets)
    return emails, state


def main() -> int:
    if os.environ.get("TEST_EMAIL", "").lower() == "true":
        notify("✅ RRR watcher test",
               "Your Vidiots RRR watcher is set up and can reach you.\n")
        return 0

    state = load_state()
    coming_soon = fetch(COMING_SOON_URL)
    movie = fetch(MOVIE_URL)

    emails, new_state = check(coming_soon, movie, state)
    for subject, body in emails:
        notify(subject, body)

    # Heartbeat: touch state at least monthly so GitHub keeps the schedule alive.
    now = datetime.now(timezone.utc)
    last = state.get("heartbeat")
    if not last or now - datetime.fromisoformat(last) > timedelta(days=HEARTBEAT_DAYS):
        new_state["heartbeat"] = now.isoformat(timespec="seconds")
    else:
        new_state["heartbeat"] = last

    print(f"RRR listed: {new_state['rrr_listed']}; "
          f"ticket links: {len(new_state['current_purchase_links'])}; "
          f"emails sent: {len(emails)}")

    if new_state != state:  # only commit when something changed
        save_state(new_state)
    return 0


if __name__ == "__main__":
    sys.exit(main())

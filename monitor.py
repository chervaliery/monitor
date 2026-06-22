#!/usr/bin/env python3
"""Minimal heartbeat monitor: monitored hosts ping /ping/<key>; a server cron
runs `check` to flag silent hosts and email via Mailjet. CLI manages systems."""
import sqlite3, secrets, time, argparse, sys, requests
from flask import Flask, abort
import config

app = Flask(__name__)


def db():
    c = sqlite3.connect(config.DB_PATH)
    c.row_factory = sqlite3.Row
    return c


def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS systems(
            name TEXT PRIMARY KEY, api_key TEXT UNIQUE,
            last_seen INTEGER, status TEXT DEFAULT 'up');
        CREATE TABLE IF NOT EXISTS events(
            id INTEGER PRIMARY KEY, name TEXT, kind TEXT, ts INTEGER);
        """)


@app.route("/ping/<key>")
def ping(key):
    with db() as c:
        cur = c.execute("UPDATE systems SET last_seen=? WHERE api_key=?",
                        (int(time.time()), key))
    if cur.rowcount == 0:
        abort(404)
    return "ok\n"


def send_mail(subject, text):
    # ponytail: no retry/queue; a lost Mailjet call drops one transition alert.
    r = requests.post(
        "https://api.mailjet.com/v3.1/send",
        auth=(config.MJ_API_KEY, config.MJ_SECRET),
        json={"Messages": [{
            "From": {"Email": config.MAIL_FROM},
            "To": [{"Email": config.MAIL_TO}],
            "Subject": subject,
            "TextPart": text,
        }]},
        timeout=15,
    )
    r.raise_for_status()


def check(send=send_mail):
    """Flip stale up->down and recovered down->up, log each transition, mail it."""
    now = int(time.time())
    thr = config.THRESHOLD_MIN * 60
    with db() as c:
        for s in c.execute("SELECT name, last_seen, status FROM systems").fetchall():
            stale = now - s["last_seen"] > thr
            if stale and s["status"] == "up":
                new = "down"
            elif not stale and s["status"] == "down":
                new = "up"
            else:
                continue
            c.execute("UPDATE systems SET status=? WHERE name=?", (new, s["name"]))
            c.execute("INSERT INTO events(name, kind, ts) VALUES(?,?,?)",
                      (s["name"], new, now))
            silent = (now - s["last_seen"]) // 60
            subject = ("DOWN: %s" % s["name"]) if new == "down" else ("RECOVERED: %s" % s["name"])
            body = ("%s is %s. Last poll %d min ago (threshold %d min)."
                    % (s["name"], new.upper(), silent, config.THRESHOLD_MIN))
            send(subject, body)


def register(name):
    key = secrets.token_urlsafe(32)
    with db() as c:
        c.execute("INSERT INTO systems(name, api_key, last_seen, status) VALUES(?,?,?,'up')",
                  (name, key, int(time.time())))  # grace: counts as just-seen
    print("Registered %s\nAPI key: %s\nPing URL: /ping/%s" % (name, key, key))


def remove(name):
    with db() as c:
        if c.execute("DELETE FROM systems WHERE name=?", (name,)).rowcount == 0:
            sys.exit("no such system: %s" % name)
    print("Removed %s" % name)


def listing():
    now = int(time.time())
    with db() as c:
        rows = c.execute("SELECT name, last_seen, status FROM systems ORDER BY name").fetchall()
        for s in rows:
            print("%-20s %-5s last poll %d min ago" %
                  (s["name"], s["status"], (now - s["last_seen"]) // 60))
        if not rows:
            print("(no systems registered)")


def _demo():
    """Self-check: up->down->up fires exactly one event each, mailer stubbed."""
    config.DB_PATH = ":memory:"
    global db
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    db = lambda: conn  # noqa: E731  single shared in-memory conn for the test
    init_db()
    sent = []
    now = int(time.time())
    conn.execute("INSERT INTO systems(name,api_key,last_seen,status) VALUES('h','k',?,'up')",
                 (now - config.THRESHOLD_MIN * 60 - 1,))  # already stale
    check(send=lambda s, b: sent.append(s))
    conn.execute("UPDATE systems SET last_seen=? WHERE name='h'", (now,))  # back
    check(send=lambda s, b: sent.append(s))
    check(send=lambda s, b: sent.append(s))  # no change -> no mail
    kinds = [r["kind"] for r in conn.execute("SELECT kind FROM events ORDER BY id")]
    assert kinds == ["down", "up"], kinds
    assert len(sent) == 2 and sent[0].startswith("DOWN") and sent[1].startswith("RECOVERED"), sent
    print("demo ok")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="heartbeat monitor admin")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("register").add_argument("name")
    sub.add_parser("remove").add_argument("name")
    sub.add_parser("list")
    sub.add_parser("check")
    sub.add_parser("demo")
    a = p.parse_args()
    if a.cmd != "demo":
        init_db()
    {"register": lambda: register(a.name), "remove": lambda: remove(a.name),
     "list": listing, "check": check, "demo": _demo}[a.cmd]()

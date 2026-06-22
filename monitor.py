#!/usr/bin/env python3
"""Minimal heartbeat monitor: monitored hosts ping /ping/<key>; a server cron
runs `check` to flag silent hosts and email via Mailjet. CLI manages systems."""
import secrets, time, argparse, sys, requests, pymysql
from flask import Flask, abort
import config

app = Flask(__name__)


def db():
    # ponytail: one connection per call; add a pool only if load ever shows up.
    return pymysql.connect(
        host=config.DB_HOST, user=config.DB_USER, password=config.DB_PASS,
        database=config.DB_NAME, cursorclass=pymysql.cursors.DictCursor,
        autocommit=True)


def init_db():
    c = db()
    with c.cursor() as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS systems(
            name VARCHAR(64) PRIMARY KEY, api_key VARCHAR(64) UNIQUE,
            last_seen BIGINT, status VARCHAR(8) DEFAULT 'up')""")
        cur.execute("""CREATE TABLE IF NOT EXISTS events(
            id BIGINT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(64), kind VARCHAR(8), ts BIGINT)""")
    c.close()


@app.route("/ping/<key>")
def ping(key):
    c = db()
    with c.cursor() as cur:
        n = cur.execute("UPDATE systems SET last_seen=%s WHERE api_key=%s",
                        (int(time.time()), key))
    c.close()
    if n == 0:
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


def _transition(stale, status):
    """The whole decision: returns the new status, or None if nothing changes."""
    if stale and status == "up":
        return "down"
    if not stale and status == "down":
        return "up"
    return None


def check(send=send_mail):
    """Flip stale up->down and recovered down->up, log each transition, mail it."""
    now = int(time.time())
    thr = config.THRESHOLD_MIN * 60
    c = db()
    with c.cursor() as cur:
        cur.execute("SELECT name, last_seen, status FROM systems")
        for s in cur.fetchall():
            new = _transition(now - s["last_seen"] > thr, s["status"])
            if new is None:
                continue
            cur.execute("UPDATE systems SET status=%s WHERE name=%s", (new, s["name"]))
            cur.execute("INSERT INTO events(name, kind, ts) VALUES(%s,%s,%s)",
                        (s["name"], new, now))
            silent = (now - s["last_seen"]) // 60
            subject = ("DOWN: %s" if new == "down" else "RECOVERED: %s") % s["name"]
            send(subject, "%s is %s. Last poll %d min ago (threshold %d min)."
                 % (s["name"], new.upper(), silent, config.THRESHOLD_MIN))
    c.close()


def register(name):
    key = secrets.token_urlsafe(32)
    c = db()
    with c.cursor() as cur:
        cur.execute("INSERT INTO systems(name, api_key, last_seen, status) "
                    "VALUES(%s,%s,%s,'up')", (name, key, int(time.time())))
    c.close()
    url = "%s/ping/%s" % (config.SERVER_NAME.rstrip("/"), key)
    print("Registered %s\nPing URL: %s\n\nCron on the monitored host (every 5 min):\n"
          "*/5 * * * * curl -fsS -A monitor/%s %s >/dev/null" % (name, url, name, url))


def remove(name):
    c = db()
    with c.cursor() as cur:
        n = cur.execute("DELETE FROM systems WHERE name=%s", (name,))
    c.close()
    if n == 0:
        sys.exit("no such system: %s" % name)
    print("Removed %s" % name)


def listing():
    now = int(time.time())
    c = db()
    with c.cursor() as cur:
        cur.execute("SELECT name, last_seen, status FROM systems ORDER BY name")
        rows = cur.fetchall()
    c.close()
    for s in rows:
        print("%-20s %-5s last poll %d min ago" %
              (s["name"], s["status"], (now - s["last_seen"]) // 60))
    if not rows:
        print("(no systems registered)")


def _demo():
    """Self-check: the transition decision, no DB needed."""
    assert _transition(True, "up") == "down"
    assert _transition(False, "down") == "up"
    assert _transition(False, "up") is None       # healthy, stays up
    assert _transition(True, "down") is None       # still silent, already down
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

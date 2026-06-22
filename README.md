# monitor — minimal heartbeat / dead man's switch

Monitored hosts ping this server on a cron. If a host goes silent for
`THRESHOLD_MIN` minutes the server logs the event and emails you via Mailjet;
it emails again when the host comes back. Management is CLI-only — no web GUI.

## Install (on the server)

```sh
git clone <repo> /var/www/monitor && cd /var/www/monitor
python3 -m venv venv
venv/bin/pip install -r requirements.txt
cp config.example.py config.py        # then edit it
```

Create the MariaDB database and user (tables are created on first run):

```sql
CREATE DATABASE monitor;
CREATE USER 'monitor'@'localhost' IDENTIFIED BY 'change-me';
GRANT ALL PRIVILEGES ON monitor.* TO 'monitor'@'localhost';
```

Edit `config.py`: `SERVER_NAME` (public base URL), the `DB_*` credentials,
Mailjet API key/secret, `MAIL_FROM` (a Mailjet-validated sender), `MAIL_TO`,
and `THRESHOLD_MIN`.

## Register a monitored system

```sh
venv/bin/python monitor.py register myhost
```

This prints the full ping URL and a ready-to-paste cron line, e.g.:

```
Registered myhost
Ping URL: https://monitor.example.com/ping/THE_API_KEY

Cron on the monitored host (every 5 min):
*/5 * * * * curl -fsS -A monitor/myhost https://monitor.example.com/ping/THE_API_KEY >/dev/null
```

Paste that cron line into the monitored host's crontab. `THRESHOLD_MIN` must be
larger than the ping interval (default: ping every 5 min, threshold 10).

Other admin commands: `list`, `remove <name>`, `check`, `demo` (self-test).

## On the server — the detector cron

The app only records pings. This second cron is what actually notices silence
and sends mail. Run it every minute:

```cron
* * * * * cd /var/www/monitor && venv/bin/python monitor.py check
```

## Apache2 + mod_wsgi reverse proxy

```sh
sudo apt install libapache2-mod-wsgi-py3 && sudo a2enmod wsgi
```

```apache
<VirtualHost *:443>
    ServerName monitor.example.com
    # ... your SSL cert directives ...

    WSGIDaemonProcess monitor python-home=/var/www/monitor/venv user=www-data group=www-data
    WSGIProcessGroup monitor
    WSGIScriptAlias / /var/www/monitor/monitor.wsgi
    <Directory /var/www/monitor>
        Require all granted
    </Directory>
</VirtualHost>
```

Both the WSGI process (`www-data`) and the cron user read the same `config.py`,
so they share one MariaDB. HTTPS is terminated by Apache — keep API keys off
plain HTTP.

## How it works

- MariaDB (`DB_*` in config): `systems` (name, api_key, last_seen, status) and
  `events` (transition log). PyMySQL, no ORM.
- A fresh `register` sets `last_seen = now`, so a not-yet-pinged host gets one
  grace window before it can be marked down.
- `check` flips `up→down` when silent past threshold and `down→up` when a poll
  returns, logging and emailing exactly once per transition.

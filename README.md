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

Edit `config.py`: Mailjet API key/secret, `MAIL_FROM` (a Mailjet-validated
sender), `MAIL_TO`, `DB_PATH` (absolute), and `THRESHOLD_MIN`.

## Register a monitored system

```sh
venv/bin/python monitor.py register myhost
# prints the API key and ping path — copy the key, it is only shown here
```

Other admin commands: `list`, `remove <name>`, `check`, `demo` (self-test).

## On the monitored host — the heartbeat cron

`THRESHOLD_MIN` must be larger than this interval. Example: ping every 5 min,
threshold 10.

```cron
*/5 * * * * curl -fsS https://monitor.example.com/ping/THE_API_KEY >/dev/null
```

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

`www-data` must be able to read/write `DB_PATH` (and the cron user must use the
same path). HTTPS is terminated by Apache — keep API keys off plain HTTP.

## How it works

- SQLite (`DB_PATH`): `systems` (name, api_key, last_seen, status) and `events`
  (transition log). Stdlib `sqlite3`, no ORM.
- A fresh `register` sets `last_seen = now`, so a not-yet-pinged host gets one
  grace window before it can be marked down.
- `check` flips `up→down` when silent past threshold and `down→up` when a poll
  returns, logging and emailing exactly once per transition.

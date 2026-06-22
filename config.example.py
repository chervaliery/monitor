# Copy to config.py and fill in. config.py is gitignored.
DB_PATH = "/var/www/monitor/monitor.db"   # absolute so cron and wsgi agree

MJ_API_KEY = "your-mailjet-api-key"
MJ_SECRET = "your-mailjet-secret-key"
MAIL_FROM = "monitor@example.com"     # must be a Mailjet-validated sender
MAIL_TO = "you@example.com"

THRESHOLD_MIN = 10                    # alert if no poll for this many minutes; must exceed ping interval

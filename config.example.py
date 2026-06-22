# Copy to config.py and fill in. config.py is gitignored.
SERVER_NAME = "https://monitor.example.com"   # public base URL, used in ping URLs

DB_HOST = "localhost"
DB_USER = "monitor"
DB_PASS = "change-me"
DB_NAME = "monitor"

MJ_API_KEY = "your-mailjet-api-key"
MJ_SECRET = "your-mailjet-secret-key"
MAIL_FROM = "monitor@example.com"     # must be a Mailjet-validated sender
MAIL_TO = "you@example.com"

THRESHOLD_MIN = 10                    # alert if no poll for this many minutes; must exceed ping interval

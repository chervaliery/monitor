import sys
sys.path.insert(0, "/var/www/monitor")   # so `import monitor` and `import config` resolve
from monitor import app as application, init_db
init_db()

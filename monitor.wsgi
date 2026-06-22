import sys
sys.path.insert(0, "/srv/monitor")   # so `import monitor` and `import config` resolve
from monitor import app as application, init_db
init_db()

"""
Production-grade WSGI server runner for Windows using Waitress.
Executes multi-threaded HTTP serving for Jasbee Classes on 127.0.0.1:8000.
"""

import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

# Redirect stdout/stderr to log file if running under pythonw (where stdout is None)
logs_dir = BASE_DIR / "logs"
logs_dir.mkdir(exist_ok=True)
log_file_path = logs_dir / "server.log"

if sys.stdout is None or sys.stderr is None:
    log_file = open(log_file_path, "a", encoding="utf-8")
    sys.stdout = log_file
    sys.stderr = log_file

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "jasbee_classes.settings")

try:
    import django
    django.setup()
    from django.core.wsgi import get_wsgi_application
    from waitress import serve
    
    application = get_wsgi_application()
    host = os.environ.get("JASBEE_HOST", "127.0.0.1")
    port = int(os.environ.get("JASBEE_PORT", "8000"))
    
    print(f"[{django.utils.timezone.now()}] Starting Jasbee Classes on http://{host}:{port}...", flush=True)
    serve(application, host=host, port=port, threads=8, _quiet=False)
except Exception as e:
    import traceback
    err_file = logs_dir / "server_startup_error.log"
    with open(err_file, "a", encoding="utf-8") as f:
        f.write(f"Server Startup Failure at {os.environ.get('DJANGO_SETTINGS_MODULE')}:\n")
        traceback.print_exc(file=f)
    sys.exit(1)

#!/usr/bin/env python3
"""Small preview/VPS server with a daily refresh worker (Python 3.9+).
Use a reverse proxy/TLS and service supervisor on a production VPS.
"""
import argparse, datetime as dt, http.server, json, subprocess, sys, threading, time
from pathlib import Path
from urllib.parse import urlsplit, unquote
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parents[1]
TZ=ZoneInfo("Asia/Ho_Chi_Minh")
def scheduled_refresh():
    now=dt.datetime.now(TZ)
    target=now.replace(hour=7,minute=0,second=0,microsecond=0)
    try:
        current=json.loads((ROOT/"assets/snapshot.json").read_text())
        snapshot_day=dt.datetime.fromtimestamp(current["updated"],TZ).date()
    except Exception:
        snapshot_day=None
    if now>=target and snapshot_day!=now.date():
        subprocess.run([sys.executable,str(ROOT/"scripts/refresh.py")],check=False)
    while True:
        now=dt.datetime.now(TZ)
        target=now.replace(hour=7,minute=0,second=0,microsecond=0)
        if now>=target:target+=dt.timedelta(days=1)
        time.sleep(max(1,(target-now).total_seconds()))
        subprocess.run([sys.executable,str(ROOT/"scripts/refresh.py")],check=False)
class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self,*args,**kwargs):super().__init__(*args,directory=str(ROOT),**kwargs)
    def authorized(self):
        path=unquote(urlsplit(self.path).path)
        if ".." in path or "\\" in path:
            self.send_error(403);return False
        if path not in ("/","/index.html") and not path.startswith("/assets/"):
            self.send_error(404);return False
        return True
    def do_GET(self):
        if self.authorized():super().do_GET()
    def do_HEAD(self):
        if self.authorized():super().do_HEAD()
    def list_directory(self,path):
        self.send_error(403)
        return None
    def end_headers(self):
        self.send_header("Cache-Control","no-cache")
        self.send_header("X-Content-Type-Options","nosniff")
        super().end_headers()
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--port",type=int,default=8000)
    p.add_argument("--bind",default="127.0.0.1")
    p.add_argument("--no-refresh",action="store_true")
    args=p.parse_args()
    if not args.no_refresh:threading.Thread(target=scheduled_refresh,daemon=True).start()
    print(f"PlayPulse running on http://{args.bind}:{args.port}; daily refresh at 07:00 ICT.",flush=True)
    http.server.ThreadingHTTPServer((args.bind,args.port),Handler).serve_forever()

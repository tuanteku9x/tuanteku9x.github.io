#!/usr/bin/env python3
"""Fetch public, unauthenticated rankings and persist one daily snapshot.
Run with Python 3.9+; no third-party dependencies.
"""
from __future__ import annotations
import argparse, datetime as dt, json, os, re, sys, tempfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import URLError
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[1]
ASSETS=ROOT/"assets"
NAMES=("Top games","Rising games","New games","Top creators")
TZ=ZoneInfo("Asia/Ho_Chi_Minh")

class RankingsParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.rows={x:[] for x in NAMES};self.row=None;self.stack=[];self.group=None;self.field=None
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="a" and a.get("data-list") in NAMES and a.get("data-item"):
            self.row={"list":a["data-list"],"id":a["data-item"],"lm_b":"","lm_small":"","lv_b":"","lv_small":""};self.stack=[];self.group=None;self.field=None
        elif self.row is not None:
            if tag in ("img","br","input","hr","meta","link","source","wbr"):return
            self.stack.append((tag,self.group,self.field))
            if tag=="span":
                classes=a.get("class","").split()
                if "lm" in classes:self.group="lm";self.field=None
                elif "lv" in classes:self.group="lv";self.field=None
            if tag in ("b","small") and self.group:self.field=self.group+"_"+tag
    def handle_endtag(self,tag):
        if self.row is None:return
        if tag=="a":
            self.rows[self.row["list"]].append(self.row)
            self.row=None;self.stack=[];self.group=None;self.field=None;return
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:
                _,self.group,self.field=self.stack[i];self.stack=self.stack[:i];break
    def handle_data(self,data):
        if self.row is not None and self.field:self.row[self.field]+=data
def number(value):
    m=re.search(r"[\d,]+(?:\.\d+)?",value or "")
    if not m:return None
    n=m[0].replace(",","")
    return float(n) if "." in n else int(n)

def transform(page,stats,discover):
    parser=RankingsParser();parser.feed(page)
    if not all(parser.rows[n] for n in NAMES):
        raise ValueError("Source homepage structure changed or ranking lists absent")
    if not all(isinstance(stats.get(k),int) and stats[k]>=0 for k in ("games","creators","total","updated")):
        raise ValueError("Stats response missing required fields")
    if not discover.get("genres") or not discover.get("periods") or not discover.get("updated"):
        raise ValueError("Discover response missing required fields")
    if abs(int(stats["updated"])-int(discover["updated"]))>86400:
        raise ValueError("Source stats and discovery data are from inconsistent dates")
    if min(int(stats["updated"]),int(discover["updated"])) > int(dt.datetime.now(dt.timezone.utc).timestamp())+3600:
        raise ValueError("Source timestamp is unexpectedly in the future")
    games={};creators={};lists={}
    def add(x,**extra):
        g=games.setdefault(x["id"],{"id":x["id"]})
        g.update({k:v for k,v in x.items() if k not in ("image","href","owner","gain") and v is not None})
        g.update({k:v for k,v in extra.items() if v is not None})
        return g
    for name in NAMES:
        ids=[]
        for row in parser.rows[name]:
            b=row["lm_b"].strip();sm=row["lm_small"].strip();v=row["lv_b"].strip();vs=row["lv_small"].strip();id=row["id"]
            if not b or number(v) is None:raise ValueError("Source contains malformed ranking rows")
            if name=="Top creators":creators[id]={"id":id,"name":b,"games":number(sm),"gain":number(v)}
            else:
                extra={"rising":number(v),"gain":number(vs)} if name=="Rising games" else {"gain":number(v),"new":name=="New games"}
                add({"id":id,"name":b,"handle":sm.removeprefix("by ")},**extra)
            ids.append(id)
        lists[name]=ids
    for group in discover.get("featured",[]):
        for g in group.get("games",[]):
            x=add(g);x.setdefault("collections",[])
            if group["name"] not in x["collections"]:x["collections"].append(group["name"])
    for genre in discover["genres"]:
        for top in [genre.get("top")]+[v.get("top") for v in genre.get("windows",{}).values()]:
            if not top:continue
            g=add(top);g.setdefault("genres",[])
            if genre["name"] not in g["genres"]:g["genres"].append(genre["name"])
        for period,win in genre.get("windows",{}).items():
            if win.get("top"):
                g=games[win["top"]["id"]];g.setdefault("periodGains",{})[period]=win["top"].get("gain")
                if period=="1440" and "gain" not in g:g["gain"]=win["top"].get("gain")
        for top in [genre.get("top")]+[v.get("top") for v in genre.get("windows",{}).values()]:
            if top:
                for key in ("href","image","owner"):top.pop(key,None)
    handles={c["name"].lower():c for c in creators.values()}
    for g in games.values():
        handle=g.get("handle") or "Unknown"
        if handle.lower() not in handles:
            c={"id":"handle:"+handle.lower(),"name":handle};creators[c["id"]]=c;handles[handle.lower()]=c
        g["creatorId"]=handles[handle.lower()]["id"]
    return {"schema":1,"source":"AstroRanks public snapshot","stats":stats,"lists":lists,"games":list(games.values()),"creators":list(creators.values()),"genres":discover["genres"],"periods":discover["periods"],"updated":min(stats["updated"],discover["updated"])}

def pull(url):
    request=Request(url,headers={"User-Agent":"PlayPulseDailySnapshot/1.0 (daily public data refresh)","Accept":"application/json,text/html;q=0.9,*/*;q=0.1"})
    with urlopen(request,timeout=25) as response:
        raw=response.read(12*1024*1024+1)
        if len(raw)>12*1024*1024:raise ValueError("Source response exceeds 12 MB")
        return raw.decode("utf-8")
def atomic(path,content):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".refresh-",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:f.write(content+"\n")
        os.chmod(tmp,0o644)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def publish(snapshot):
    current=ASSETS/"snapshot.json"
    old=json.loads(current.read_text()) if current.exists() else None
    if old and snapshot["updated"]<old["updated"]:raise ValueError("Source snapshot is older than the published version; no files replaced")
    day=dt.datetime.fromtimestamp(snapshot["updated"],TZ).date().isoformat()
    historypath=ASSETS/"history"/(day+".json")
    # History entry is keyed by the source's actual observation day, not run time.
    atomic(historypath,json.dumps(snapshot,ensure_ascii=False,separators=(",",":")))
    history=[]
    for file in sorted((ASSETS/"history").glob("????-??-??.json")):
        h=json.loads(file.read_text()); st=h["stats"]
        history.append({"date":file.stem,"updated":h["updated"],"total":st["total"],"games":st["games"],"creators":st["creators"]})
    # JSON and JS versions support both server hosting and opening index.html locally.
    packed=json.dumps(snapshot,ensure_ascii=False,separators=(",",":"))
    packedhist=json.dumps(history,ensure_ascii=False,separators=(",",":"))
    atomic(ASSETS/"history.js","window.PLAYPULSE_HISTORY="+packedhist+";")
    atomic(ASSETS/"history.json",packedhist)
    atomic(ASSETS/"snapshot.json",packed)
    atomic(ASSETS/"snapshot.js","window.PLAYPULSE_SNAPSHOT="+packed+";")
    print(f"Published {day}: {len(snapshot['games'])} observed games, {len(snapshot['creators'])} creators; {len(history)} saved day(s).")
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--source",default="https://astroranks.com",help="Base URL of authorized public source")
    p.add_argument("--fixture",type=Path,help="Offline validation: directory with index.html, api/stats.html, api/discover.html")
    p.add_argument("--dry-run",action="store_true",help="Validate without replacing published data")
    args=p.parse_args()
    try:
        if args.fixture:
            page=(args.fixture/"index.html").read_text(encoding="utf-8")
            stats=json.loads((args.fixture/"api/stats.html").read_text())
            discover=json.loads((args.fixture/"api/discover.html").read_text())
        else:
            base=args.source.rstrip("/")
            if not base.startswith("https://"):raise ValueError("Use an HTTPS source")
            page=pull(base+"/")
            stats=json.loads(pull(base+"/api/stats"))
            discover=json.loads(pull(base+"/api/discover"))
        snap=transform(page,stats,discover)
        if args.dry_run:
            print(f"Validated {len(snap['games'])} games, {len(snap['creators'])} creators and {len(snap['genres'])} genres.")
        else:publish(snap)
    except (OSError,URLError,ValueError,KeyError,TypeError,json.JSONDecodeError) as e:
        print(f"Refresh failed; previous snapshot retained: {e}",file=sys.stderr)
        sys.exit(1)
if __name__=="__main__":main()

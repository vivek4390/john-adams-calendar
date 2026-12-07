"""Generate a public school-only iCalendar feed. No credentials needed."""
import datetime as dt
import hashlib
import re
import sys
from pathlib import Path
from urllib.request import Request, urlopen
from icalendar import Calendar, Event

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "calendar.ics"
SOURCES = {
    "district": "https://thrillshare-cmsv2.services.thrillshare.com/api/v4/o/3614/cms/events/generate_ical?filter_ids=&section_ids=",
    "school": "https://thrillshare-cmsv2.services.thrillshare.com/api/v4/o/3616/cms/events/generate_ical?filter_ids=&section_ids=",
}
def get(url):
    with urlopen(Request(url, headers={"User-Agent": "JohnAdamsCalendar/1.0"}), timeout=35) as r:
        return r.read()

def datekey(e):
    v=e.get("DTSTART")
    if v is None: return ""
    d=v.dt
    if isinstance(d,dt.datetime): return d.date().isoformat()
    return d.isoformat()

def normalize(s):
    return re.sub(r"[^a-z0-9 ]","",str(s).lower()).strip()

def main():
    base=Calendar.from_ical((ROOT/"district-baseline.ics").read_bytes())
    result=Calendar()
    result.add("prodid","-//John Adams School Calendar//EN")
    result.add("version","2.0")
    result.add("calscale","GREGORIAN")
    result.add("x-wr-calname","John Adams School")
    result.add("x-wr-timezone","America/New_York")
    seen=set()
    zones=set()
    def add(e, source):
        title=str(e.get("SUMMARY","School event"))
        key=(str(e.get("DTSTART")),str(e.get("DTEND")),normalize(title),str(e.get("RECURRENCE-ID","")))
        if key in seen: return
        seen.add(key)
        if source != "baseline":
            if re.search(r"no school|school closed|school closure|recess",title,re.I): prefix="🔴 "
            elif re.search(r"early dismissal|early closing|half.day",title,re.I): prefix="🟠 "
            else: prefix="🏫 "
            e["SUMMARY"]=prefix+title
            old_uid=str(e.get("UID",""))
            e["UID"]=hashlib.sha256((source+":"+old_uid).encode()).hexdigest()+"@john-adams-calendar"
        # Public calendar should not propagate attendee addresses or organizer details.
        for p in ("ATTENDEE","ORGANIZER","CONTACT","ATTACH"):
            e.pop(p,None)
        for c in list(e.subcomponents):
            if c.name=="VALARM": e.subcomponents.remove(c)
        result.add_component(e)
    for e in base.walk("VEVENT"): add(e,"baseline")
    # Fetch both sources before replacing the published feed. Fail closed if a source is unavailable.
    for source,url in SOURCES.items():
        c=Calendar.from_ical(get(url))
        if c.name!="VCALENDAR": raise ValueError("Invalid calendar: "+source)
        for z in c.walk("VTIMEZONE"):
            k=str(z.get("TZID"))
            if k not in zones:
                zones.add(k); result.add_component(z)
        for e in c.walk("VEVENT"):
            if str(e.get("STATUS","")).upper()=="CANCELLED": continue
            if e.get("DTSTART") is None: continue
            add(e,source)
        print(source, len(c.walk("VEVENT")), "events")
    data=result.to_ical()
    assert Calendar.from_ical(data).walk("VEVENT")
    OUT.write_bytes(data)
    print("Published",len(result.walk("VEVENT")),"events")
if __name__=="__main__":
    main()

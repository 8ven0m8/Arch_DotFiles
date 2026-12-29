#!/usr/bin/python3
"""Usage: events.py DAYS_BACK DAYS_AHEAD

Prints the calendar events around today as JSON, from the calendars that GNOME Calendar
uses (including Google ones added in GNOME's Online Accounts).

It runs apart from the panel, so slow or broken calendars can't hold that up.
"""
import json
import os
import sys
import threading
import time

import gi

gi.require_version("ECal", "2.0")
gi.require_version("EDataServer", "1.2")
from gi.repository import ECal, EDataServer, GLib, ICalGLib  # noqa: E402

PATIENCE = 20  # seconds for all calendars together
DONT_WAIT = 0xFFFFFFFF  # use what is stored here; it syncs with the internet by itself


def read(source, since, until, found, done):
    """Add the events of one calendar to found, and its id to done if that worked."""
    def add(comp, start, end, *_):
        whole_day = start.is_date()
        zone = start.get_timezone() or ICalGLib.Timezone.get_utc_timezone()
        begin, finish = (t.as_timet_with_zone(zone) for t in (start, end))
        if whole_day:  # a date, whatever the time zone
            begin, finish = (int(time.mktime((t.get_year(), t.get_month(), t.get_day(), 0, 0, 0, 0, 0, -1)))
                             for t in (start, end))
            finish = max(finish, begin + 86400)
        if finish > since:
            found.append({"title": comp.get_summary() or "(no title)", "start": begin, "end": finish,
                          "whole_day": whole_day})
        return True

    try:
        client = ECal.Client.connect_sync(source, ECal.ClientSourceType.EVENTS, DONT_WAIT, None)
        client.generate_instances_sync(since, until, None, add)
        done.append(source.get_uid())
    except GLib.Error as e:
        print(source.get_display_name(), e.message, file=sys.stderr)


def main():
    back, ahead = int(sys.argv[1]), int(sys.argv[2])
    registry = EDataServer.SourceRegistry.new_sync(None)
    today = int(time.mktime((*time.localtime()[:3], 0, 0, 0, 0, 0, -1)))
    span = today - back * 86400, today + (ahead + 1) * 86400
    found, done, jobs, online = [], [], [], False
    for source in registry.list_enabled(EDataServer.SOURCE_EXTENSION_CALENDAR):
        backend = source.get_extension(EDataServer.SOURCE_EXTENSION_CALENDAR).get_backend_name()
        if backend in ("contacts", "weather"):
            continue
        online = online or backend not in ("local", "")
        # All at the same time: an online calendar takes a second or two to open.
        jobs.append(threading.Thread(target=read, args=(source, *span, found, done), daemon=True))
        jobs[-1].start()
    deadline = time.time() + PATIENCE
    for job in jobs:
        job.join(max(deadline - time.time(), 0))
    if jobs and not done:
        print("no calendar could be read", file=sys.stderr)
        os._exit(1)
    print(json.dumps({"events": sorted(found, key=lambda e: (e["start"], e["title"])), "online": online}), flush=True)
    os._exit(0)  # without waiting for a calendar that hangs


if __name__ == "__main__":
    main()

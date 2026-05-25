#!/usr/bin/env python3
"""
CalDAV Calendar Manager for Nextcloud.
List, create, modify, and delete calendar events.

Usage:
  python3 caldav_manager.py list [--calendar NAME] [--days N]
  python3 caldav_manager.py create --calendar NAME --summary "Evento" 
      --start "2026-06-01 09:00" --end "2026-06-01 17:00" [--desc "..."]
  python3 caldav_manager.py create --calendar NAME --summary "Turno" 
      --start "2026-06-01" --end "2026-06-07" --allday [--desc "..."]
  python3 caldav_manager.py modify --uid UID [--summary "Nuevo"] [--start ...] [--end ...]
  python3 caldav_manager.py delete --uid UID
  python3 caldav_manager.py calendars

Requires environment variables:
  CALDAV_URL  - e.g. https://host/remote.php/dav/
  CALDAV_USER - Nextcloud username
  CALDAV_PASS - Nextcloud password (use app password recommended)
"""

import argparse
import os
import sys
from datetime import datetime, timedelta, timezone
from typing import Optional

import caldav
from caldav import DAVClient
from icalendar import Calendar, Event


def get_client() -> DAVClient:
    url = os.getenv("CALDAV_URL", "").strip()
    user = os.getenv("CALDAV_USER", "").strip()
    password = os.getenv("CALDAV_PASS", "").strip()

    if not url or not user or not password:
        print("Error: Set CALDAV_URL, CALDAV_USER, and CALDAV_PASS environment variables.",
              file=sys.stderr)
        sys.exit(1)

    return caldav.DAVClient(url=url, username=user, password=password)


def get_calendar(client: DAVClient, name: str) -> caldav.Calendar:
    principal = client.principal()
    for cal in principal.calendars():
        if cal.name.lower() == name.lower():
            return cal
    # Try partial match
    for cal in principal.calendars():
        if name.lower() in cal.name.lower():
            return cal
    print(f"Error: Calendar '{name}' not found.", file=sys.stderr)
    available = [cal.name for cal in principal.calendars()]
    print(f"Available: {', '.join(available)}", file=sys.stderr)
    sys.exit(1)


def parse_datetime(s: str, is_end: bool = False) -> datetime:
    """Parse 'YYYY-MM-DD HH:MM', 'YYYY-MM-DD', or ISO formats."""
    s = s.strip()
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        pass
    # Try YYYY-MM-DD
    try:
        dt = datetime.strptime(s, "%Y-%m-%d")
        if is_end:
            dt = dt.replace(hour=23, minute=59, second=59)
        return dt
    except ValueError:
        pass
    # Try YYYY-MM-DD HH:MM
    try:
        return datetime.strptime(s, "%Y-%m-%d %H:%M")
    except ValueError:
        pass
    print(f"Error: Cannot parse date '{s}'. Use YYYY-MM-DD or 'YYYY-MM-DD HH:MM'.", file=sys.stderr)
    sys.exit(1)


def cmd_calendars(client: DAVClient) -> None:
    principal = client.principal()
    for cal in principal.calendars():
        components = cal.get_supported_components() if hasattr(cal, 'get_supported_components') else ['N/A']
        print(f"  {cal.name}")
        print(f"    URL:        {cal.url}")
        print(f"    Components: {', '.join(components)}")
        print()


def cmd_list(client: DAVClient, args: argparse.Namespace) -> None:
    calendar = get_calendar(client, args.calendar)
    days = args.days or 30
    start = datetime.now(timezone.utc)
    end = start + timedelta(days=days)

    events = calendar.search(start=start, end=end, event=True, expand=False)
    print(f"Events in '{calendar.name}' ({start.strftime('%Y-%m-%d')} → {end.strftime('%Y-%m-%d')}): {len(events)}")
    print()

    sorted_events = []
    for ev in events:
        vi = ev.vobject_instance
        if vi is None:
            continue
        vevent = vi.vevent
        dtstart = vevent.dtstart.value if hasattr(vevent, 'dtstart') else None
        sorted_events.append((dtstart, ev))

    # Normalize to datetime for sorting (all-day events come as date objects)
    def _normalize(dt_val):
        if dt_val is None:
            return datetime.max.replace(tzinfo=timezone.utc)
        if isinstance(dt_val, datetime):
            if dt_val.tzinfo is None:
                return dt_val.replace(tzinfo=timezone.utc)
            return dt_val.astimezone(timezone.utc)
        # It's a date -> convert to midnight datetime
        return datetime.combine(dt_val, datetime.min.time()).replace(tzinfo=timezone.utc)
    sorted_events.sort(key=lambda x: _normalize(x[0]))

    for dtstart, ev in sorted_events:
        vi = ev.vobject_instance
        vevent = vi.vevent

        uid = str(vevent.uid.value) if hasattr(vevent, 'uid') else 'N/A'
        summary = str(vevent.summary.value) if hasattr(vevent, 'summary') else '(no title)'

        dtstart_val = vevent.dtstart.value if hasattr(vevent, 'dtstart') else None
        dtend_val = vevent.dtend.value if hasattr(vevent, 'dtend') else None

        fmt = '%Y-%m-%d %H:%M'
        s_str = dtstart_val.strftime(fmt) if hasattr(dtstart_val, 'strftime') else str(dtstart_val)
        e_str = dtend_val.strftime(fmt) if hasattr(dtend_val, 'strftime') else str(dtend_val)

        desc = str(vevent.description.value) if hasattr(vevent, 'description') else ''
        loc = str(vevent.location.value) if hasattr(vevent, 'location') else ''

        print(f"  [{uid[:8]}...] {summary}")
        print(f"    {s_str} → {e_str}")
        if desc:
            print(f"    Desc: {desc}")
        if loc:
            print(f"    Loc:  {loc}")
        print()


def cmd_create(client: DAVClient, args: argparse.Namespace) -> None:
    calendar = get_calendar(client, args.calendar)

    start = parse_datetime(args.start)
    end = parse_datetime(args.end, is_end=True)

    cal = Calendar()
    cal.add('prodid', '-//OpenClaw CalDAV Manager//')
    cal.add('version', '2.0')

    event = Event()
    event.add('summary', args.summary)
    event.add('dtstart', start)
    event.add('dtend', end)

    if args.allday:
        # All-day events: date format, not datetime
        event['dtstart'] = start.date()
        event['dtend'] = (end + timedelta(days=1)).date()  # inclusive end

    if args.desc:
        event.add('description', args.desc)
    if args.location:
        event.add('location', args.location)

    cal.add_component(event)

    try:
        result = calendar.save_event(cal.to_ical().decode('utf-8'))
    except Exception as e:
        print(f"Error creating event: {e}", file=sys.stderr)
        sys.exit(1)

    print(f"✅ Event created: '{args.summary}'")
    if hasattr(result, 'url'):
        print(f"   URL: {result.url}")
    event_type = "all-day" if args.allday else "timed"
    print(f"   {start} → {end} ({event_type})")
    print(f"   Calendar: {calendar.name}")


def cmd_modify(client: DAVClient, args: argparse.Namespace) -> None:
    # Find event by UID
    principal = client.principal()
    found = None
    found_cal = None

    for cal in principal.calendars():
        try:
            events = cal.events()
            for ev in events:
                vi = ev.vobject_instance
                if vi is None:
                    continue
                vevent = vi.vevent
                uid = str(vevent.uid.value) if hasattr(vevent, 'uid') else ''
                if uid == args.uid:
                    found = ev
                    found_cal = cal
                    break
        except Exception:
            continue
        if found:
            break

    if not found:
        print(f"Error: Event with UID '{args.uid}' not found.", file=sys.stderr)
        sys.exit(1)

    vi = found.vobject_instance
    vevent = vi.vevent

    old_summary = str(vevent.summary.value) if hasattr(vevent, 'summary') else ''

    if args.summary:
        vevent.summary.value = args.summary
    if args.start:
        vevent.dtstart.value = parse_datetime(args.start)
    if args.end:
        vevent.dtend.value = parse_datetime(args.end)
    if args.desc is not None:
        if hasattr(vevent, 'description'):
            vevent.description.value = args.desc
        else:
            vevent.add('description', args.desc)
    if args.location is not None:
        if hasattr(vevent, 'location'):
            vevent.location.value = args.location
        else:
            vevent.add('location', args.location)

    try:
        found.save()
    except Exception as e:
        print(f"Error updating event: {e}", file=sys.stderr)
        sys.exit(1)

    new_summary = args.summary or old_summary
    print(f"✅ Event updated: '{new_summary}' (UID: {args.uid})")


def cmd_delete(client: DAVClient, args: argparse.Namespace) -> None:
    principal = client.principal()
    found = None

    for cal in principal.calendars():
        try:
            events = cal.events()
            for ev in events:
                vi = ev.vobject_instance
                if vi is None:
                    continue
                vevent = vi.vevent
                uid = str(vevent.uid.value) if hasattr(vevent, 'uid') else ''
                if uid == args.uid:
                    found = ev
                    break
        except Exception:
            continue
        if found:
            break

    if not found:
        print(f"Error: Event with UID '{args.uid}' not found.", file=sys.stderr)
        sys.exit(1)

    summary = "unknown"
    vi = found.vobject_instance
    if vi and hasattr(vi.vevent, 'summary'):
        summary = str(vi.vevent.summary.value)

    try:
        found.delete()
    except Exception as e:
        print(f"Error deleting event: {e}", file=sys.stderr)
        sys.exit(1)

    print(f"✅ Event deleted: '{summary}' (UID: {args.uid})")


def main():
    parser = argparse.ArgumentParser(description="CalDAV Calendar Manager for Nextcloud")
    sub = parser.add_subparsers(dest="command", help="Command")

    # calendars
    sub.add_parser("calendars", help="List available calendars")

    # list
    p_list = sub.add_parser("list", help="List events in a calendar")
    p_list.add_argument("--calendar", "-c", default="Horarios", help="Calendar name (default: Horarios)")
    p_list.add_argument("--days", "-d", type=int, default=30, help="Days ahead to list (default: 30)")

    # create
    p_create = sub.add_parser("create", help="Create a new event")
    p_create.add_argument("--calendar", "-c", default="Horarios", help="Calendar name (default: Horarios)")
    p_create.add_argument("--summary", "-s", required=True, help="Event summary/title")
    p_create.add_argument("--start", required=True, help="Start date/time (YYYY-MM-DD or YYYY-MM-DD HH:MM)")
    p_create.add_argument("--end", required=True, help="End date/time (YYYY-MM-DD or YYYY-MM-DD HH:MM)")
    p_create.add_argument("--desc", "-d", help="Description")
    p_create.add_argument("--location", "-l", help="Location")
    p_create.add_argument("--allday", action="store_true", help="All-day event")

    # modify
    p_modify = sub.add_parser("modify", help="Modify an existing event by UID")
    p_modify.add_argument("--uid", "-u", required=True, help="Event UID")
    p_modify.add_argument("--summary", "-s", help="New summary/title")
    p_modify.add_argument("--start", help="New start date/time")
    p_modify.add_argument("--end", help="New end date/time")
    p_modify.add_argument("--desc", "-d", default=None, help="New description")
    p_modify.add_argument("--location", "-l", default=None, help="New location")

    # delete
    p_delete = sub.add_parser("delete", help="Delete an event by UID")
    p_delete.add_argument("--uid", "-u", required=True, help="Event UID to delete")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    client = get_client()

    if args.command == "calendars":
        cmd_calendars(client)
    elif args.command == "list":
        cmd_list(client, args)
    elif args.command == "create":
        cmd_create(client, args)
    elif args.command == "modify":
        cmd_modify(client, args)
    elif args.command == "delete":
        cmd_delete(client, args)


if __name__ == "__main__":
    main()

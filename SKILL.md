---
name: calendar-manager
description: Manage Nextcloud/CalDAV calendars — list calendars, view events, create/modify/delete events with timed or all-day support.
metadata: {"clawdbot":{"emoji":"📅","requires":{"python_libs":["caldav","icalendar"],"env":["CALDAV_URL","CALDAV_USER","CALDAV_PASS"]}}}
---

# CalDAV Manager

Manage Nextcloud calendars via CalDAV. List, create, modify, and delete events.

## Environment

```bash
export CALDAV_URL="https://your-nextcloud/remote.php/dav/"
export CALDAV_USER="username"
export CALDAV_PASS="app-password"
```

## Commands

### List calendars

```bash
python3 scripts/caldav_manager.py calendars
```

### List events

```bash
# Default: Horarios calendar, next 30 days
python3 scripts/caldav_manager.py list
# Custom calendar and range
python3 scripts/caldav_manager.py list -c "Personal" -d 60
```

### Create events

```bash
# Timed event
python3 scripts/caldav_manager.py create -c Horarios \
  -s "Mañanas" --start "2026-06-01 07:00" --end "2026-06-01 15:00"

# Multi-day timed event block
python3 scripts/caldav_manager.py create -c Horarios \
  -s "Mañanas" --start "2026-06-01 07:00" --end "2026-06-07 15:00"

# All-day event (multi-day)
python3 scripts/caldav_manager.py create -c Horarios \
  -s "Libre" --start "2026-06-01" --end "2026-06-07" --allday

# Vacations with description
python3 scripts/caldav_manager.py create -c Horarios \
  -s "Ortigueira" --start "2026-07-06" --end "2026-07-12" --allday \
  -d "Vacaciones en Ortigueira"
```

### Modify events

```bash
python3 scripts/caldav_manager.py modify --uid <event-uid> -s "Noches"
```

### Delete events

```bash
python3 scripts/caldav_manager.py delete --uid <event-uid>
```

## Notes

- UIDs are shown truncated (first 8 chars) in `list` — use full UID for `modify`/`delete`
- All-day events use date format (`YYYY-MM-DD`), timed events use `YYYY-MM-DD HH:MM`
- Requires `caldav` and `icalendar` Python packages

## Dependencies

```bash
pip install caldav icalendar
```

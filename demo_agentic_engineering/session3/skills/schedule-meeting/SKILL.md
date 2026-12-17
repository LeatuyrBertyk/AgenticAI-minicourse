---
name: schedule-meeting
description: Book a meeting in the team calendar. Use when the user asks to schedule, book or set up a meeting with named people. Do not use to move or cancel an existing meeting.
---

# Schedule a meeting

## Workflow
1. Resolve every attendee name with `find_contact`. If a name matches 0 or 2+ people, ask the user.
2. Call `check_free_slots` for all attendees on the requested day.
3. Call `create_event` ONCE with an `idempotency_key` = `<date>-<title>`.
4. Before replying, run `scripts/verify_event.py <idempotency_key>`: exactly one event must exist.

## Output
Reply with: title, date, start-end time, attendees. One line each.

## Never
- Never create an event outside 08:00-18:00.
- Never invite people outside the contact list.

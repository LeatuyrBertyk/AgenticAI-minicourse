"""Demo 3.2 - "Done" is checked on the system state, not on the agent's words.

The calendar API creates the event, but the response is lost (timeout).
  naive agent  : sees an error, retries -> 2 events, still says "Booked!"
  with harness : idempotency key + verifier that counts events in the calendar

Run:  python session3/s3_02_verifier.py
"""
CALENDAR = []


def create_event(title, day, key=None, lose_response=False):
    if key and any(e["key"] == key for e in CALENDAR):
        return {"ok": True, "note": "already exists"}          # idempotent: no duplicate
    CALENDAR.append({"title": title, "day": day, "key": key})
    if lose_response:
        return {"ok": False, "error": "timeout"}              # it DID write, the reply got lost
    return {"ok": True}


def agent(use_key):
    key = "fri-design-review" if use_key else None
    r = create_event("Design review", "Fri", key, lose_response=True)
    if not r["ok"]:
        r = create_event("Design review", "Fri", key)         # retry
    return "Booked the design review on Friday!"


def verify(title, day):
    """Definition of Done: exactly one matching event exists."""
    n = sum(e["title"] == title and e["day"] == day for e in CALENDAR)
    return n == 1, f"{n} event(s) in calendar"


if __name__ == "__main__":
    for use_key in (False, True):
        CALENDAR.clear()
        answer = agent(use_key)
        ok, why = verify("Design review", "Fri")
        print(f"idempotency_key={use_key!s:5} agent says: {answer!r:40} verifier: "
              f"{'PASS' if ok else 'FAIL'} ({why})")

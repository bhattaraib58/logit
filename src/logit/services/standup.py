from dataclasses import fields
from datetime import UTC, datetime, time, timedelta


from logit.services.correlation import correlate, references


def build(window, results, associations=None):
    days = {}
    for offset in range((window.last - window.first).days + 1):
        days[str(window.first + timedelta(days=offset))] = []
    items = [item for result in results.values() for item in result.items]
    meetings = {}
    for item in items:
        if item.end:
            identity = (item.uid, item.at) if item.uid else (item.source, item.id)
            if identity not in meetings or item.private:
                meetings[identity] = item
    items = [item for item in items if not item.end] + list(meetings.values())
    groups = {a: work for work in correlate(items, associations) for a in work.activities}
    for item in sorted(items, key=lambda x: (x.at, x.source, x.id)):
        work = groups[item]
        row = {field.name: getattr(item, field.name) for field in fields(item)}
        row["identity"] = item.identity
        row["work_item"] = work.key
        row["related"] = list(dict.fromkeys((work.key, *references(item)))) if work.key else []
        row["work_link"] = work.link
        row["group"] = work.title
        row["link"] = row["link"] or work.link
        row["at"] = item.at.astimezone(window.zone).isoformat()
        if item.end:
            cursor = max(window.start, item.at)
            while cursor < min(window.end, item.end):
                local = cursor.astimezone(window.zone)
                tomorrow = datetime.combine(local.date() + timedelta(days=1), time.min, window.zone)
                stop = min(tomorrow.astimezone(UTC), item.end)
                days[str(local.date())].append(dict(row, at=local.isoformat(),
                                                  end=stop.astimezone(window.zone).isoformat()))
                cursor = stop
        else:
            days[row["at"][:10]].append(row)
    return {"version": 1, "days": days,
            "complete": {name: not r.errors for name, r in results.items()}}

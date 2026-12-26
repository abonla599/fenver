"""Wall-calendar schedules and fixed elapsed periods, with explicit time zones."""
import calendar
from datetime import datetime, timedelta, timezone
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

RULES = frozenset(("once", "periodic", "daily", "weekdays", "weekly", "monthly"))
_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_+.-]*(?:/[A-Za-z0-9_+.-]+)*$")


def zone_for(name):
    if not isinstance(name, str) or len(name) > 80 or not _NAME.fullmatch(name) or ".." in name:
        raise ValueError("invalid time zone")
    if name in ("UTC", "Etc/UTC"):
        return timezone.utc
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError:
        # Windows may lack a system IANA database. The locked dateutil package
        # contains an IANA zonefile: lookup only its named members, never paths
        # or arbitrary POSIX strings. If absent, refuse rather than guess.
        from dateutil.zoneinfo import get_zonefile_instance
        zone = get_zonefile_instance().get(name)
        if zone is None:
            raise ValueError("time zone unavailable")
        return zone


def _wall_instant(naive, tz, preferred_fold):
    """Choose a real local time. On a DST gap, advance to first valid minute."""
    for minutes in range(181):
        wall = naive + timedelta(minutes=minutes)
        candidates = []
        for fold in (0, 1):
            aware = wall.replace(tzinfo=tz, fold=fold)
            stamp = aware.astimezone(timezone.utc)
            if stamp.astimezone(tz).replace(tzinfo=None) == wall:
                candidates.append((fold, stamp))
        if candidates:
            return next((stamp for fold, stamp in candidates if fold == preferred_fold),
                        candidates[0][1])
    # A whole civil day can disappear (zone rule change); do not invent it.
    return None


def next_due(anchor, rule, tz_name, interval, after):
    """Next grid occurrence strictly after 'after', skipping missed intervals."""
    anchor = anchor.astimezone(timezone.utc)
    after = after.astimezone(timezone.utc)
    if after < anchor:
        return anchor
    if rule == "once":
        return None
    if rule == "periodic":
        period = timedelta(minutes=interval)
        return anchor + (int((after - anchor) // period) + 1) * period
    tz = zone_for(tz_name)
    local_anchor, local_after = anchor.astimezone(tz), after.astimezone(tz)
    original_time = local_anchor.time().replace(tzinfo=None)

    def by_date(day):
        return _wall_instant(datetime.combine(day, original_time), tz, local_anchor.fold)

    if rule == "monthly":
        year, month = local_after.year, local_after.month
        for i in range(14):
            next_month = month - 1 + i
            yy, mm = year + next_month // 12, next_month % 12 + 1
            day = local_anchor.date().replace(year=yy, month=mm,
                                              day=min(local_anchor.day, calendar.monthrange(yy, mm)[1]))
            candidate = by_date(day)
            if candidate is not None and candidate > after and candidate >= anchor:
                return candidate
    elif rule in ("daily", "weekdays", "weekly"):
        for offset in range(15):
            day = local_after.date() + timedelta(days=offset)
            if rule == "weekdays" and day.weekday() >= 5:
                continue
            if rule == "weekly" and day.weekday() != local_anchor.weekday():
                continue
            candidate = by_date(day)
            if candidate is not None and candidate > after and candidate >= anchor:
                return candidate
    raise ValueError("no valid recurrence for configured time zone")

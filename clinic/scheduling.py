import datetime
from zoneinfo import ZoneInfo

from clinic.models import TimeOff, WeeklySchedule

KATHMANDU = ZoneInfo("Asia/Kathmandu")


def slots_for(doctor, local_date):
    """Return the bookable slot start times of a doctor on one Kathmandu date.

    The result is a sorted list of aware datetimes in Asia/Kathmandu.
    It is empty when the day is inside a time off range.
    It runs at most 2 queries, however many blocks the day has.
    """
    on_leave = TimeOff.objects.filter(
        doctor=doctor,
        first_date__lte=local_date,
        last_date__gte=local_date,
    ).exists()
    if on_leave:
        return []

    blocks = WeeklySchedule.objects.filter(doctor=doctor, weekday=local_date.weekday())

    slots = []
    for block in blocks:
        step = datetime.timedelta(minutes=block.slot_minutes)
        start = datetime.datetime.combine(local_date, block.start_time, tzinfo=KATHMANDU)
        end = datetime.datetime.combine(local_date, block.end_time, tzinfo=KATHMANDU)
        while start + step <= end:
            slots.append(start)
            start += step
    return sorted(slots)

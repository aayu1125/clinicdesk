import datetime

import pytest

from clinic.scheduling import KATHMANDU, slots_for
from clinic.tests.factories import DoctorFactory, TimeOffFactory, WeeklyScheduleFactory

pytestmark = pytest.mark.django_db

MONDAY = datetime.date(2027, 1, 4)
TUESDAY = datetime.date(2027, 1, 5)


def at(hour, minute=0):
    return datetime.time(hour, minute)


def clock(slots):
    return [slot.strftime("%H:%M") for slot in slots]


def test_one_block_gives_slots_in_kathmandu_time():
    doctor = DoctorFactory()
    WeeklyScheduleFactory(doctor=doctor, start_time=at(9), end_time=at(12), slot_minutes=30)
    slots = slots_for(doctor, MONDAY)
    assert clock(slots) == ["09:00", "09:30", "10:00", "10:30", "11:00", "11:30"]
    assert all(slot.tzinfo is KATHMANDU for slot in slots)


def test_nine_o_clock_in_kathmandu_is_0315_utc():
    doctor = DoctorFactory()
    WeeklyScheduleFactory(doctor=doctor, start_time=at(9), end_time=at(10))
    first = slots_for(doctor, MONDAY)[0]
    assert first.astimezone(datetime.UTC) == datetime.datetime(
        2027, 1, 4, 3, 15, tzinfo=datetime.UTC
    )


def test_two_blocks_in_one_day_are_merged_and_sorted():
    doctor = DoctorFactory()
    WeeklyScheduleFactory(doctor=doctor, start_time=at(14), end_time=at(17))
    WeeklyScheduleFactory(doctor=doctor, start_time=at(9), end_time=at(12))
    slots = slots_for(doctor, MONDAY)
    assert len(slots) == 12
    assert slots == sorted(slots)
    assert clock(slots)[0] == "09:00"
    assert clock(slots)[5] == "11:30"
    assert clock(slots)[6] == "14:00"
    assert clock(slots)[-1] == "16:30"


@pytest.mark.parametrize(("slot_minutes", "count"), [(10, 6), (15, 4), (20, 3), (30, 2)])
def test_slot_length_decides_the_number_of_slots(slot_minutes, count):
    doctor = DoctorFactory()
    WeeklyScheduleFactory(
        doctor=doctor, start_time=at(9), end_time=at(10), slot_minutes=slot_minutes
    )
    assert len(slots_for(doctor, MONDAY)) == count


def test_a_day_without_a_block_has_no_slots():
    doctor = DoctorFactory()
    WeeklyScheduleFactory(doctor=doctor)
    assert slots_for(doctor, TUESDAY) == []


def test_blocks_of_another_doctor_are_ignored():
    doctor = DoctorFactory()
    WeeklyScheduleFactory()
    assert slots_for(doctor, MONDAY) == []


@pytest.mark.parametrize(
    ("day", "is_empty"),
    [
        pytest.param(datetime.date(2026, 12, 28), False, id="day-before-range"),
        pytest.param(datetime.date(2027, 1, 4), True, id="first-day"),
        pytest.param(datetime.date(2027, 1, 11), True, id="last-day"),
        pytest.param(datetime.date(2027, 1, 18), False, id="day-after-range"),
    ],
)
def test_time_off_removes_all_slots_on_its_days(day, is_empty):
    doctor = DoctorFactory()
    WeeklyScheduleFactory(doctor=doctor)
    TimeOffFactory(
        doctor=doctor,
        first_date=datetime.date(2027, 1, 4),
        last_date=datetime.date(2027, 1, 11),
    )
    assert (slots_for(doctor, day) == []) is is_empty


def test_slots_for_runs_at_most_two_queries(django_assert_max_num_queries):
    doctor = DoctorFactory()
    for start, end in [(9, 10), (11, 12), (14, 15)]:
        WeeklyScheduleFactory(doctor=doctor, start_time=at(start), end_time=at(end))
    with django_assert_max_num_queries(2):
        slots = slots_for(doctor, MONDAY)
    assert len(slots) == 6

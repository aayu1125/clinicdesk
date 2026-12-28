import datetime

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from clinic.tests.factories import DoctorFactory, TimeOffFactory, WeeklyScheduleFactory

pytestmark = pytest.mark.django_db


def at(hour, minute=0):
    return datetime.time(hour, minute)


@pytest.mark.parametrize(
    ("start", "end", "overlaps"),
    [
        pytest.param(at(8), at(9, 30), False, id="before"),
        pytest.param(at(13), at(14), False, id="after"),
        pytest.param(at(9), at(10), False, id="touching-start"),
        pytest.param(at(12), at(13), False, id="touching-end"),
        pytest.param(at(9, 30), at(10, 30), True, id="overlaps-start"),
        pytest.param(at(11, 30), at(12, 30), True, id="overlaps-end"),
        pytest.param(at(10, 30), at(11, 30), True, id="inside"),
        pytest.param(at(9), at(13), True, id="around"),
        pytest.param(at(10), at(12), True, id="equal"),
    ],
)
def test_overlap_is_refused_and_touching_is_allowed(start, end, overlaps):
    existing = WeeklyScheduleFactory(start_time=at(10), end_time=at(12))
    new = WeeklyScheduleFactory.build(
        doctor=existing.doctor,
        weekday=existing.weekday,
        start_time=start,
        end_time=end,
    )
    if overlaps:
        with pytest.raises(ValidationError) as error:
            new.full_clean()
        assert "start_time" in error.value.message_dict
    else:
        new.full_clean()


def test_saving_the_same_row_again_does_not_clash_with_itself():
    block = WeeklyScheduleFactory(start_time=at(10), end_time=at(12))
    block.full_clean()
    block.end_time = at(11, 30)
    block.full_clean()
    block.save()


def test_same_hours_on_another_weekday_or_for_another_doctor_are_allowed():
    existing = WeeklyScheduleFactory(start_time=at(10), end_time=at(12))
    other_day = WeeklyScheduleFactory.build(
        doctor=existing.doctor, weekday=1, start_time=at(10), end_time=at(12)
    )
    other_doctor = WeeklyScheduleFactory.build(
        doctor=DoctorFactory(), weekday=existing.weekday, start_time=at(10), end_time=at(12)
    )
    other_day.full_clean()
    other_doctor.full_clean()


@pytest.mark.parametrize(
    ("end", "slot_minutes"),
    [(at(9, 50), 30), (at(10, 10), 15), (at(9, 25), 10)],
)
def test_block_length_must_be_a_whole_number_of_slots(end, slot_minutes):
    block = WeeklyScheduleFactory.build(
        doctor=DoctorFactory(), start_time=at(9), end_time=end, slot_minutes=slot_minutes
    )
    with pytest.raises(ValidationError) as error:
        block.full_clean()
    assert "slot_minutes" in error.value.message_dict


@pytest.mark.parametrize("slot_minutes", [10, 15, 20, 30])
def test_block_with_whole_slots_is_allowed(slot_minutes):
    block = WeeklyScheduleFactory.build(
        doctor=DoctorFactory(), start_time=at(9), end_time=at(10), slot_minutes=slot_minutes
    )
    block.full_clean()


@pytest.mark.parametrize(
    ("start", "end"),
    [
        pytest.param(at(10), at(9), id="end-before-start"),
        pytest.param(at(10), at(10), id="end-equals-start"),
        pytest.param(at(5, 30), at(9), id="starts-before-06"),
        pytest.param(at(20), at(21, 30), id="ends-after-21"),
    ],
)
def test_bad_hours_are_refused_by_database(start, end):
    with pytest.raises(IntegrityError), transaction.atomic():
        WeeklyScheduleFactory(start_time=start, end_time=end)


def test_slot_length_outside_the_list_is_refused_by_database():
    with pytest.raises(IntegrityError), transaction.atomic():
        WeeklyScheduleFactory(slot_minutes=25)


def test_hours_exactly_06_to_21_are_allowed():
    WeeklyScheduleFactory(start_time=at(6), end_time=at(21))


def test_time_off_last_date_before_first_is_refused_by_database():
    with pytest.raises(IntegrityError), transaction.atomic():
        TimeOffFactory(first_date=datetime.date(2027, 1, 6), last_date=datetime.date(2027, 1, 5))


def test_time_off_last_date_before_first_fails_full_clean():
    time_off = TimeOffFactory.build(
        doctor=DoctorFactory(),
        first_date=datetime.date(2027, 1, 6),
        last_date=datetime.date(2027, 1, 5),
    )
    with pytest.raises(ValidationError) as error:
        time_off.full_clean()
    assert "last_date" in error.value.message_dict


def test_time_off_for_a_single_day_is_allowed():
    day = datetime.date(2027, 1, 6)
    TimeOffFactory(first_date=day, last_date=day).full_clean()

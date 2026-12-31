"""Fill the database with believable fake data: python manage.py seed_demo.

Why it is built this way
------------------------
* Everything is made in memory first and written with bulk_create, a few thousand rows per
  query, so the number of queries depends on the number of batches and not on the number of
  patients or appointments.
* Appointments are cut from the slot grid (doctor, day, slot), so a doctor can never be booked
  twice at the same time. A patient is only given a slot that does not overlap another
  appointment of the same patient. Nothing here catches database errors to skip bad rows:
  if a constraint is broken, the whole run fails and rolls back.
* One password is hashed once and the hash is reused for every demo user.
* The same --seed (and the same --today) always gives the same data.
"""

import datetime
import random
import time
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone

from clinic.models import Appointment, Department, Doctor, Patient, TimeOff, WeeklySchedule
from clinic.scheduling import KATHMANDU, block_slots

DEMO_DOMAIN = "demo.clinicdesk.test"
DEMO_PASSWORD = "demo-pass"  # noqa: S105  (a public demo password, never a real secret)
NMC_START = 50000
FILL_RATE = 0.6
MAX_PATIENT_TRIES = 50
PATIENTS_WITH_LOGIN = 0.1

DEPARTMENTS = [
    "General Medicine",
    "Paediatrics",
    "Gynaecology",
    "Orthopaedics",
    "Dermatology",
    "ENT",
    "Cardiology",
    "Ophthalmology",
    "Dental",
    "Psychiatry",
]

# Nepal's working week is Sunday to Friday (Python: Monday is 0, Sunday is 6).
WORKING_WEEKDAYS = (6, 0, 1, 2, 3, 4)

# Two blocks per working day: (start, end) as (hour, minute) pairs, all inside 06:00-21:00.
DAY_PATTERNS = [
    ((8, 0), (13, 0), (14, 0), (19, 0)),
    ((8, 0), (12, 30), (13, 30), (18, 30)),
    ((9, 0), (13, 0), (14, 0), (19, 0)),
]
SLOT_CHOICES = (10, 10, 15, 15, 20)

FEES = (300, 400, 500, 600, 800, 1000, 1500)

REASONS = [
    "Fever and cough",
    "Follow-up visit",
    "Blood pressure check",
    "Skin rash",
    "Back pain",
    "Headache",
    "Stomach ache",
    "Vaccination",
    "Routine check-up",
    "Lab report review",
    "Ear pain",
    "Eye irritation",
]

PAST_STATUSES = (
    (Appointment.Status.COMPLETED, 0.80),
    (Appointment.Status.NO_SHOW, 0.10),
    (Appointment.Status.CANCELLED, 0.10),
)
FUTURE_STATUSES = (
    (Appointment.Status.BOOKED, 0.5),
    (Appointment.Status.CONFIRMED, 0.5),
)


def pick_status(rng, choices):
    """A weighted choice that draws exactly one random number."""
    roll = rng.random()
    total = 0.0
    for status, weight in choices:
        total += weight
        if roll < total:
            return status
    return choices[-1][0]


class Command(BaseCommand):
    help = (
        "Fill the database with fake departments, doctors, patients and appointments. "
        "Only runs when DEBUG is True. --clear first deletes ALL clinic data and the demo users."
    )

    def add_arguments(self, parser):
        parser.add_argument("--doctors", type=int, default=30)
        parser.add_argument("--patients", type=int, default=10000)
        parser.add_argument(
            "--days",
            type=int,
            default=60,
            help="Days of appointments, about half in the past and half in the future.",
        )
        parser.add_argument("--seed", type=int, default=42)
        parser.add_argument(
            "--clear",
            action="store_true",
            help="Delete all clinic data and the demo users before seeding.",
        )
        parser.add_argument("--batch-size", type=int, default=2000)
        parser.add_argument(
            "--today",
            type=datetime.date.fromisoformat,
            help="Treat this date (YYYY-MM-DD, noon) as now. Makes a run fully repeatable.",
        )

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_demo only runs when DEBUG is True.")
        for name in ("doctors", "patients", "days", "batch_size"):
            if options[name] < 1:
                raise CommandError(f"--{name.replace('_', '-')} must be at least 1.")

        # Imported here so production, which never installs Faker, can still load the module.
        from faker import Faker

        started = time.perf_counter()
        self.user_model = get_user_model()
        self.batch_size = options["batch_size"]
        self.rng = random.Random(options["seed"])  # noqa: S311  (fake data, not security)
        Faker.seed(options["seed"])
        self.fake = Faker()

        if options["today"]:
            self.now = datetime.datetime.combine(
                options["today"], datetime.time(12, 0), tzinfo=KATHMANDU
            )
        else:
            self.now = timezone.now()

        with transaction.atomic():
            if options["clear"]:
                self.clear()
            elif self.user_model.objects.filter(email__endswith=f"@{DEMO_DOMAIN}").exists():
                raise CommandError("Demo data already exists. Run again with --clear.")

            self.password_hash = make_password(DEMO_PASSWORD)  # hashed once, reused everywhere
            departments = self.make_departments()
            doctors, schedules, time_off = self.make_doctors(
                options["doctors"], departments, options["days"]
            )
            patients = self.make_patients(options["patients"])
            counts = self.make_appointments(doctors, schedules, time_off, patients, options["days"])

        elapsed = time.perf_counter() - started
        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded in {elapsed:.1f} s: "
                f"{len(departments)} departments, {len(doctors)} doctors, "
                f"{len(patients)} patients, {counts['total']} appointments."
            )
        )
        self.stdout.write(
            "  Appointments by status: "
            + ", ".join(f"{status}={n}" for status, n in sorted(counts["by_status"].items()))
        )
        self.stdout.write(f"  Demo password for all demo users: {DEMO_PASSWORD}")

    # -- clearing ---------------------------------------------------------------------------

    def clear(self):
        deleted = {}
        # _raw_delete sends one DELETE per table. The normal delete() loads the rows and removes
        # them in chunks of 100. The order matters: appointments first, then what they point to.
        for model in (Appointment, TimeOff, WeeklySchedule, Doctor, Patient, Department):
            deleted[model.__name__] = model.objects.all()._raw_delete(using=connection.alias)
        deleted["User"] = self.user_model.objects.filter(
            email__endswith=f"@{DEMO_DOMAIN}"
        ).delete()[0]
        with connection.cursor() as cursor:
            # Start the record numbers at 1 again, so the same seed gives the same data.
            cursor.execute("ALTER SEQUENCE clinic_patient_record_seq RESTART WITH 1")
        self.stdout.write("Cleared: " + ", ".join(f"{k}={v}" for k, v in deleted.items()))

    # -- building the data ----------------------------------------------------------------

    def new_users(self, rows):
        """rows: (email, full_name, is_staff). One bulk_create, one shared password hash."""
        users = [
            self.user_model(
                email=email,
                full_name=full_name,
                password=self.password_hash,
                is_staff=is_staff,
            )
            for email, full_name, is_staff in rows
        ]
        return self.user_model.objects.bulk_create(users, batch_size=self.batch_size)

    def make_departments(self):
        departments = [
            Department(name=name, slug=name.lower().replace(" ", "-")) for name in DEPARTMENTS
        ]
        return Department.objects.bulk_create(departments, batch_size=self.batch_size)

    def make_doctors(self, count, departments, days):
        rng = self.rng
        users = self.new_users(
            (f"doctor{i + 1}@{DEMO_DOMAIN}", f"Dr. {self.fake.name()}", False) for i in range(count)
        )
        # Doctors are spread over the departments in turn, so every department has someone.
        doctors = [
            Doctor(
                user=user,
                department=departments[i % len(departments)],
                nmc_number=str(NMC_START + i),
                consultation_fee=Decimal(rng.choice(FEES)),
                bio=self.fake.sentence(nb_words=12),
            )
            for i, user in enumerate(users)
        ]
        doctors = Doctor.objects.bulk_create(doctors, batch_size=self.batch_size)

        schedules = []
        for doctor in doctors:
            s1, e1, s2, e2 = rng.choice(DAY_PATTERNS)
            slot_minutes = rng.choice(SLOT_CHOICES)
            for weekday in WORKING_WEEKDAYS:
                for start, end in ((s1, e1), (s2, e2)):
                    schedules.append(
                        WeeklySchedule(
                            doctor=doctor,
                            weekday=weekday,
                            start_time=datetime.time(*start),
                            end_time=datetime.time(*end),
                            slot_minutes=slot_minutes,
                        )
                    )
        schedules = WeeklySchedule.objects.bulk_create(schedules, batch_size=self.batch_size)

        first_day = self.now.astimezone(KATHMANDU).date() - datetime.timedelta(days=days // 2)
        time_off = []
        for doctor in doctors:
            for _ in range(rng.choice((0, 0, 1, 2))):
                first = first_day + datetime.timedelta(days=rng.randrange(days))
                last = first + datetime.timedelta(days=rng.randrange(1, 6))
                time_off.append(
                    TimeOff(doctor=doctor, first_date=first, last_date=last, reason="Leave")
                )
        time_off = TimeOff.objects.bulk_create(time_off, batch_size=self.batch_size)
        return doctors, schedules, time_off

    def make_patients(self, count):
        rng = self.rng
        today = self.now.astimezone(KATHMANDU).date()

        # Most patients have no login: only the first few get a user account.
        with_login = max(1, int(count * PATIENTS_WITH_LOGIN))

        phones = set()
        rows = []
        for _ in range(count):
            while True:
                phone = f"9{rng.choice('78')}{rng.randrange(10**8):08d}"
                if phone not in phones:
                    phones.add(phone)
                    break
            rows.append(
                (
                    self.fake.name(),
                    phone,
                    today - datetime.timedelta(days=rng.randrange(365, 365 * 90)),
                    rng.choice(Patient.Sex.values),
                )
            )

        login_users = self.new_users(
            (f"patient{i + 1}@{DEMO_DOMAIN}", rows[i][0], False) for i in range(with_login)
        )

        # One query for all the record numbers (bulk_create does not call Patient.save()).
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT nextval('clinic_patient_record_seq') FROM generate_series(1, %s)",
                [count],
            )
            numbers = [row[0] for row in cursor.fetchall()]

        patients = [
            Patient(
                user=login_users[i] if i < with_login else None,
                full_name=full_name,
                phone=phone,
                date_of_birth=dob,
                sex=sex,
                record_number=numbers[i],
            )
            for i, (full_name, phone, dob, sex) in enumerate(rows)
        ]
        return Patient.objects.bulk_create(patients, batch_size=self.batch_size)

    def slot_grid(self, doctors, schedules, time_off, days):
        """Every bookable slot as (doctor, start, end), built in memory in a fixed order.

        This does what clinic.scheduling.slots_for does, for all doctors and days at once,
        with no queries: the blocks and the time off are already in memory.
        """
        blocks = {}
        for block in schedules:
            blocks.setdefault((block.doctor_id, block.weekday), []).append(block)
        leave = {}
        for item in time_off:
            leave.setdefault(item.doctor_id, []).append((item.first_date, item.last_date))

        first_day = self.now.astimezone(KATHMANDU).date() - datetime.timedelta(days=days // 2)
        grid = []
        for offset in range(days):
            day = first_day + datetime.timedelta(days=offset)
            for doctor in doctors:
                if any(first <= day <= last for first, last in leave.get(doctor.pk, ())):
                    continue
                for block in blocks.get((doctor.pk, day.weekday()), ()):
                    step = datetime.timedelta(minutes=block.slot_minutes)
                    for start in block_slots(
                        day, block.start_time, block.end_time, block.slot_minutes
                    ):
                        grid.append((doctor, start, start + step))
        return grid

    def make_appointments(self, doctors, schedules, time_off, patients, days):
        rng = self.rng
        grid = self.slot_grid(doctors, schedules, time_off, days)

        # The reception desk books most appointments; patients with a login book some themselves.
        reception = self.new_users([(f"reception@{DEMO_DOMAIN}", "Front Desk", True)])[0]

        busy = [[] for _ in patients]  # per patient: the (start, end) of their appointments
        appointments = []
        by_status = {}
        for doctor, start, end in grid:
            if rng.random() >= FILL_RATE:
                continue

            # Find a patient who is free in this slot. A patient may not have two appointments
            # at overlapping times. If nobody is free after a number of tries, the slot stays empty.
            for _ in range(MAX_PATIENT_TRIES):
                index = rng.randrange(len(patients))
                if all(end <= b_start or start >= b_end for b_start, b_end in busy[index]):
                    break
            else:
                continue
            busy[index].append((start, end))
            patient = patients[index]

            status = pick_status(rng, PAST_STATUSES if start < self.now else FUTURE_STATUSES)
            by_status[status] = by_status.get(status, 0) + 1
            creator = patient.user if patient.user_id and rng.random() < 0.3 else reception
            appointments.append(
                Appointment(
                    patient=patient,
                    doctor=doctor,
                    starts_at=start,
                    ends_at=end,
                    status=status,
                    reason=rng.choice(REASONS),
                    fee_at_booking=doctor.consultation_fee,
                    created_by=creator,
                )
            )

        Appointment.objects.bulk_create(appointments, batch_size=self.batch_size)
        return {"total": len(appointments), "by_status": by_status}

# ClinicDesk data model

Six tables are planned. Day 7 builds the first three: Department, Doctor and Patient.
Day 8 adds WeeklySchedule and TimeOff. Day 9 adds Appointment, so all six tables now exist.

```mermaid
erDiagram
    DEPARTMENT ||--o{ DOCTOR : "has"
    USER ||--o| DOCTOR : "is"
    USER |o--o| PATIENT : "may log in as"
    DOCTOR ||--o{ WEEKLY_SCHEDULE : "works to"
    DOCTOR ||--o{ TIME_OFF : "takes"
    DOCTOR ||--o{ APPOINTMENT : "sees"
    PATIENT ||--o{ APPOINTMENT : "books"
    USER ||--o{ APPOINTMENT : "creates"

    DEPARTMENT {
        bigint id PK
        string name UK "unique ignoring case"
        string slug
        boolean is_active
    }
    DOCTOR {
        bigint id PK
        bigint user_id FK "one to one"
        bigint department_id FK
        string nmc_number UK "digits only"
        decimal consultation_fee "0 to 10000 NPR"
        text bio
        boolean is_active
    }
    PATIENT {
        bigint id PK
        bigint user_id FK "optional, one to one"
        string full_name
        string phone "10 digits, starts 97 or 98"
        date date_of_birth
        string sex
        int record_number UK
        datetime created_at
        datetime updated_at
    }
    WEEKLY_SCHEDULE {
        bigint id PK
        bigint doctor_id FK
        int weekday
        time start_time
        time end_time
        int slot_minutes
    }
    TIME_OFF {
        bigint id PK
        bigint doctor_id FK
        date first_date
        date last_date
        string reason
    }
    APPOINTMENT {
        bigint id PK
        bigint doctor_id FK
        bigint patient_id FK
        datetime starts_at
        datetime ends_at
        string status
        string reason
        bigint created_by_id FK
        decimal fee_at_booking
        datetime created_at
        datetime updated_at
    }
```

## Database constraints

| Table | Constraint | Rule |
| --- | --- | --- |
| Department | UniqueConstraint on Lower("name") | Two departments cannot have the same name in different letter case |
| Doctor | unique nmc_number | One registration number belongs to one doctor |
| Doctor | CheckConstraint | consultation_fee is between 0 and 10000 |
| Patient | UniqueConstraint on Lower("full_name"), phone, date_of_birth | The same person is not registered twice |

## on_delete choices

Medical history must never disappear because somebody deletes a department or a user.

| Relation | on_delete | Reason |
| --- | --- | --- |
| Doctor.user | PROTECT | A user with a doctor profile cannot be deleted by
@'
# ClinicDesk data model

Six tables are planned. Day 7 builds the first three: Department, Doctor and Patient.
Day 8 adds WeeklySchedule and TimeOff. Day 9 adds Appointment, so all six tables now exist.

```mermaid
erDiagram
    DEPARTMENT ||--o{ DOCTOR : "has"
    USER ||--o| DOCTOR : "is"
    USER |o--o| PATIENT : "may log in as"
    DOCTOR ||--o{ WEEKLY_SCHEDULE : "works to"
    DOCTOR ||--o{ TIME_OFF : "takes"
    DOCTOR ||--o{ APPOINTMENT : "sees"
    PATIENT ||--o{ APPOINTMENT : "books"
    USER ||--o{ APPOINTMENT : "creates"

    DEPARTMENT {
        bigint id PK
        string name UK "unique ignoring case"
        string slug
        boolean is_active
    }
    DOCTOR {
        bigint id PK
        bigint user_id FK "one to one"
        bigint department_id FK
        string nmc_number UK "digits only"
        decimal consultation_fee "0 to 10000 NPR"
        text bio
        boolean is_active
    }
    PATIENT {
        bigint id PK
        bigint user_id FK "optional, one to one"
        string full_name
        string phone "10 digits, starts 97 or 98"
        date date_of_birth
        string sex
        int record_number UK
        datetime created_at
        datetime updated_at
    }
    WEEKLY_SCHEDULE {
        bigint id PK
        bigint doctor_id FK
        int weekday
        time start_time
        time end_time
        int slot_minutes
    }
    TIME_OFF {
        bigint id PK
        bigint doctor_id FK
        date first_date
        date last_date
        string reason
    }
    APPOINTMENT {
        bigint id PK
        bigint doctor_id FK
        bigint patient_id FK
        datetime starts_at
        datetime ends_at
        string status
        string reason
        bigint created_by_id FK
        decimal fee_at_booking
        datetime created_at
        datetime updated_at
    }
```

## Database constraints

| Table | Constraint | Rule |
| --- | --- | --- |
| Department | UniqueConstraint on Lower("name") | Two departments cannot have the same name in different letter case |
| Doctor | unique nmc_number | One registration number belongs to one doctor |
| Doctor | CheckConstraint | consultation_fee is between 0 and 10000 |
| Patient | UniqueConstraint on Lower("full_name"), phone, date_of_birth | The same person is not registered twice |

## on_delete choices

Medical history must never disappear because somebody deletes a department or a user.

| Relation | on_delete | Reason |
| --- | --- | --- |
| Doctor.user | PROTECT | A user with a doctor profile cannot be deleted by mistake, so the doctor's past appointments stay safe |
| Doctor.department | PROTECT | A department that still has doctors cannot be deleted; make it inactive instead |
| Patient.user | SET_NULL | The patient record is medical history; only the login link is removed |
| WeeklySchedule.doctor | PROTECT | A doctor who has weekly hours cannot be deleted by mistake |
| TimeOff.doctor | PROTECT | Same reason as the weekly schedule |
| Appointment.doctor | PROTECT | An appointment is medical history, so a doctor with appointments cannot be deleted |
| Appointment.patient | PROTECT | An appointment is medical history, so a patient with appointments cannot be deleted |
| Appointment.created_by | PROTECT | Who made a booking is part of the history, so a user who created appointments cannot be deleted; make the user inactive instead |

Instead of deleting, records are made inactive with is_active.


## Scheduling constraints (Day 8)

| Table | Constraint | Rule |
| --- | --- | --- |
| WeeklySchedule | CheckConstraint | end_time is after start_time |
| WeeklySchedule | CheckConstraint | slot_minutes is 10, 15, 20 or 30 |
| WeeklySchedule | CheckConstraint | hours are between 06:00 and 21:00 |
| TimeOff | CheckConstraint | last_date is not before first_date |

Overlapping blocks of one doctor on one weekday are refused in clean(). Touching blocks are allowed. A block must be a whole number of slots.

slots_for(doctor, local_date) in clinic/scheduling.py returns the slot start times of one day as aware datetimes in Asia/Kathmandu. It returns an empty list on a time off day and runs at most 2 queries.


## Appointment rules (Day 9)

| Table | Constraint | Rule |
| --- | --- | --- |
| Appointment | CheckConstraint | ends_at is after starts_at |
| Appointment | ExclusionConstraint | One doctor cannot have two active appointments with overlapping time ranges |
| Appointment | ExclusionConstraint | One patient cannot have two active appointments with overlapping time ranges |

Active means the status is not cancelled. The time range is half-open, [starts_at, ends_at), so 09:00 to 09:15 and 09:15 to 09:30 do not clash. Migration 0003 creates the btree_gist extension, so PostgreSQL can compare a doctor or patient id together with a time range. Indexes on (doctor, starts_at) and (patient, starts_at) serve the day views. for_local_day filters starts_at between two Kathmandu midnights, so these indexes can be used. Day 12 adds a third index, clinic_appt_patient_next_idx, on (patient, starts_at) that also stores the doctor and only covers active (not cancelled) rows. It makes "next appointment of every patient" an index-only scan. See docs/orm-notes.md.

## Why a check in Python is not enough

Imagine two receptionists book the same doctor at 09:00 at the same moment. Each request first asks the database whether 09:00 is free, and both get the answer yes, because neither has saved yet. Then both save, and the doctor has two patients at the same time. This is a race: checking and saving are two separate steps, and another request can slip in between them. A Python check also runs only when we call it, so the admin page, a script or the shell can skip it. An exclusion constraint is checked by PostgreSQL inside the insert itself, so it is one step and nothing can slip in between. When two requests race, one insert wins and the other fails with an IntegrityError, which the app can turn into a message like "this time was just taken". So a Python check is only for friendly messages, and the database rule is what protects the data.


## Record numbers and booking fees (Day 10)

- Patient.record_number is a whole number taken from the PostgreSQL sequence clinic_patient_record_seq. It is shown as CD- plus 6 digits (Patient.record_label), for example CD-000123. It is required and unique. Gaps are fine, duplicates are not.
- Appointment.fee_at_booking holds the doctor's fee at the moment of booking, so a later fee change does not rewrite old appointments.
- Both were added in three migrations: 0004 adds the sequence and the optional columns, 0005 fills the old rows (patients in created_at, id order; fees with one UPDATE and a subquery), and 0006 makes the columns required and the record number unique.

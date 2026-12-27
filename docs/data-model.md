# ClinicDesk data model

Six tables are planned. Day 7 builds the first three: Department, Doctor and Patient.
WeeklySchedule, TimeOff and Appointment come in later days.

```mermaid
erDiagram
    DEPARTMENT ||--o{ DOCTOR : "has"
    USER ||--o| DOCTOR : "is"
    USER |o--o| PATIENT : "may log in as"
    DOCTOR ||--o{ WEEKLY_SCHEDULE : "works to"
    DOCTOR ||--o{ TIME_OFF : "takes"
    DOCTOR ||--o{ APPOINTMENT : "sees"
    PATIENT ||--o{ APPOINTMENT : "books"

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
        datetime created_at
        datetime updated_at
    }
    WEEKLY_SCHEDULE {
        bigint id PK
        bigint doctor_id FK
        int weekday
        time start_time
        time end_time
    }
    TIME_OFF {
        bigint id PK
        bigint doctor_id FK
        datetime starts_at
        datetime ends_at
    }
    APPOINTMENT {
        bigint id PK
        bigint doctor_id FK
        bigint patient_id FK
        datetime starts_at
        datetime ends_at
        string status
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
WeeklySchedule, TimeOff and Appointment come in later days.

```mermaid
erDiagram
    DEPARTMENT ||--o{ DOCTOR : "has"
    USER ||--o| DOCTOR : "is"
    USER |o--o| PATIENT : "may log in as"
    DOCTOR ||--o{ WEEKLY_SCHEDULE : "works to"
    DOCTOR ||--o{ TIME_OFF : "takes"
    DOCTOR ||--o{ APPOINTMENT : "sees"
    PATIENT ||--o{ APPOINTMENT : "books"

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
        datetime created_at
        datetime updated_at
    }
    WEEKLY_SCHEDULE {
        bigint id PK
        bigint doctor_id FK
        int weekday
        time start_time
        time end_time
    }
    TIME_OFF {
        bigint id PK
        bigint doctor_id FK
        datetime starts_at
        datetime ends_at
    }
    APPOINTMENT {
        bigint id PK
        bigint doctor_id FK
        bigint patient_id FK
        datetime starts_at
        datetime ends_at
        string status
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
| WeeklySchedule.doctor | PROTECT | Planned for a later day; a doctor with data is never wiped silently |
| TimeOff.doctor | PROTECT | Planned for a later day; same reason as the schedule |
| Appointment.doctor | PROTECT | An appointment is medical history, so a doctor with appointments cannot be deleted |
| Appointment.patient | PROTECT | An appointment is medical history, so a patient with appointments cannot be deleted |

Instead of deleting, records are made inactive with is_active.

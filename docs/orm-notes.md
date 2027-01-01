# ORM notes

## Day 12: the next appointment of every patient

**Question.** For every patient, when is the next active appointment and with which doctor?
The function is `patients_with_next_appointment()` in `clinic/reports.py`. It runs one query,
with two subqueries per patient (the start time and the doctor's name).

**How it was measured.** `python manage.py seed_demo --clear --today 2027-01-01` (10,000
patients, 40,641 appointments), then `VACUUM (ANALYZE) clinic_appointment`, then
`.explain(analyze=True)` six times. The first run is cold and is ignored. PostgreSQL 17 in Docker.

| | Before the index | After the index |
|---|---|---|
| Execution time, 5 warm runs | 58.7 to 61.8 ms (typical 60 ms) | 40.7 to 42.1 ms (typical 41 ms) |
| How appointments are read | Index Scan on `clinic_appt_patient_start_idx`, then a visit to the table to check the status | Index Only Scan on `clinic_appt_patient_next_idx`, `Heap Fetches: 0` |

The query is about 31% faster (60 ms to 41 ms).

Short plan before:

Short plan after:

## The index

```python
models.Index(
    fields=["patient", "starts_at"],
    include=["doctor"],
    condition=~models.Q(status="cancelled"),
    name="clinic_appt_patient_next_idx",
)
```

Why it helps:

- It is a partial index. It holds only active (not cancelled) appointments, the same filter the query uses, so it is smaller and PostgreSQL does not have to check the status.
- `INCLUDE (doctor)` stores the doctor id inside the index, so both subqueries are answered from the index alone (Index Only Scan).
- The entries are sorted by patient and then by start time, so "the first one from now on" is the first entry found.
- An Index Only Scan needs the visibility map, which VACUUM fills. Autovacuum does this in real life. That is why we ran VACUUM before measuring.

Other notes:

- The subquery sorts by `starts_at` only, without an id tie-break. This is safe because the patient exclusion constraint does not allow two active appointments of one patient at the same time. It lets PostgreSQL read the index in order with no extra sort.
- Cost of the index: it uses disk space and makes each insert or update of an appointment a little slower. A clinic reads this data far more often than it writes it.
- What is still slow: the doctor's name joins the doctor and user tables for every patient (the Sort and Seq Scan lines in the plan). Reading the name in a second step could make it faster.
- `doctor_utilisation` already uses the existing `clinic_appt_doctor_start_idx`, so it was left as it is.

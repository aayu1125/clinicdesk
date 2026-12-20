# ClinicDesk

An appointment booking app for a small clinic. Built with Django.

## How to run from zero

1. git clone https://github.com/aayu1125/clinicdesk.git
2. cd clinicdesk
3. python -m venv .venv
4. .venv\Scripts\activate  (on Mac/Linux: source .venv/bin/activate)
5. pip install -r requirements.txt
6. Copy .env.example to .env and put your own SECRET_KEY in it
7. python manage.py migrate
8. python manage.py runserver
9. Open http://127.0.0.1:8000 in your browser
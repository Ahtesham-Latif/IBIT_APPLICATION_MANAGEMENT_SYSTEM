# IBIT Application Management System (v6)

Use a NEW folder. Do not copy an old db.sqlite3 into it.

    python -m venv venv
    venv\Scripts\activate        (Linux/Mac: source venv/bin/activate)
    pip install -r requirements.txt
    python manage.py makemigrations
    python manage.py migrate
    python manage.py seed
    python manage.py test
    python manage.py runserver

Open http://127.0.0.1:8000. Password for all demo accounts: Demo@12345
student, ps, record, scc, coordinator, faculty, admin

Not included: saving drafts, email notifications.
Before putting online: change SECRET_KEY, set DEBUG=False.

Admins can use **Workflow test matrix** to review each application type's flow
steps and manually mark steps tested after the automated flow tests pass.

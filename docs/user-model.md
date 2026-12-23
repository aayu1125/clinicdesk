# Changing the user model mid-project

I already ran migrate with Django's default auth.User, so my local database has auth_user and tables that point to it (admin log entries, permissions, sessions). Django cannot swap AUTH_USER_MODEL after that, because foreign keys and migration history are tied to the old model.

On a live database with real users I would not just change the setting. I would back up the data, rehearse on a copy of production, then migrate in steps: create the new user model, copy users into it with a data migration, repoint every foreign key, and only then remove the old model. I would keep a rollback plan and a maintenance window.

Here I may simply reset: there is no real data, and no committed migration in my apps depends on auth.User (accounts/migrations only has __init__.py). So I delete the local db.sqlite3 and migrate from scratch

# 0002 Custom user model with email login

- Status: Accepted
- Date: 2026-12-25

## Context
People in the clinic are identified by email, and Django's default user asks for a username.
Changing `AUTH_USER_MODEL` after the first migration is painful, so it had to be decided early.

## Decision
`accounts.User` extends `AbstractUser` without a username. Email is the login (`USERNAME_FIELD`), and there is a `full_name` field.
`UserManager` strips and lowercases emails, and a `UniqueConstraint(Lower("email"))` makes `Asha@x.com` and `asha@x.com` the same person. The database enforces it (index `accounts_user_email_ci_unique`).

## Consequences
- Login by email, one account per email, checked in the database and not only in Python.
- Downside: we own the manager and admin code, and packages that expect `username` need care.
- Downside: the model is costly to swap later, so a wrong choice is hard to undo.

## Alternatives considered
- Keep the default user and add a profile with the email: nothing to maintain, but login is by username and email is not unique.
- `AbstractBaseUser`: full control, but we would rewrite permissions code that `AbstractUser` already gives us.
- django-allauth: email verification and more, but a large dependency for a first version.

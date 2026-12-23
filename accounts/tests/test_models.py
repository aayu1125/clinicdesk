import pytest
from django.db import IntegrityError, transaction

from accounts.models import User
from accounts.tests.factories import DEFAULT_PASSWORD, UserFactory

pytestmark = pytest.mark.django_db


def test_password_is_hashed():
    user = User.objects.create_user("asha@example.com", "plain-pass-123")
    assert user.password != "plain-pass-123"  # noqa: S105
    assert user.check_password("plain-pass-123")


def test_email_is_stripped_and_lowercased():
    user = User.objects.create_user("  Asha@Example.COM ", "plain-pass-123")
    assert user.email == "asha@example.com"


@pytest.mark.parametrize("empty_email", ["", "   ", None])
def test_empty_email_is_refused(empty_email):
    with pytest.raises(ValueError):
        User.objects.create_user(empty_email, "plain-pass-123")


def test_superuser_has_staff_and_superuser_flags():
    admin_user = User.objects.create_superuser("root@example.com", "plain-pass-123")
    assert admin_user.is_staff is True
    assert admin_user.is_superuser is True


def test_superuser_with_is_staff_false_is_refused():
    with pytest.raises(ValueError):
        User.objects.create_superuser("root@example.com", "plain-pass-123", is_staff=False)


def test_factory_makes_unique_emails_and_hashed_passwords():
    first, second = UserFactory(), UserFactory()
    assert first.email != second.email
    assert first.password != DEFAULT_PASSWORD
    assert first.check_password(DEFAULT_PASSWORD)


def test_database_refuses_emails_that_differ_only_in_letter_case():
    UserFactory(email="asha@example.com")
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.bulk_create([User(email="Asha@Example.com")])

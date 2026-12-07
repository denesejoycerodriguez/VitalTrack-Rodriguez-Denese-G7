from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend


def find_user(identifier):
    """Look a user up by username or email (case-insensitive)."""
    User = get_user_model()
    return (
        User.objects.filter(username__iexact=identifier).first()
        or User.objects.filter(email__iexact=identifier).first()
    )


class EmailOrUsernameBackend(ModelBackend):
    """Lets users log in with either their username or their email (SDD: email is the login)."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        User = get_user_model()
        if username is None:
            username = kwargs.get(User.USERNAME_FIELD)
        if not username or password is None:
            return None
        user = find_user(username)
        if user is None:
            User().set_password(password)  # equalise timing, avoids user enumeration
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user  # inactive / unapproved users are rejected (BR-15)
        return None

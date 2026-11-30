"""Authentication dependency for protected routes."""


def login_required() -> bool:
    """Placeholder that allows every request.

    TODO: validate the session token against users.session_token and
    session_expiry in a future phase, and raise HTTP 401 if it is not valid.
    """
    return True

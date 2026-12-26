"""Domain errors raised by services. app.main maps them to HTTP responses, so the
service layer does not depend on FastAPI."""


class NotFoundError(Exception):
    """The resource does not exist, or the caller may not see it (answered as 404,
    so users cannot probe which ids exist)."""


class ConflictError(Exception):
    """The request does not fit the resource's current state (409)."""

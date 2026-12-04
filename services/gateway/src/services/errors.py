from __future__ import annotations


class ServiceError(Exception):
    """Base domain error mapped to HTTP status codes in routes/."""


class ConflictError(ServiceError):
    """Resource already exists or state conflict (HTTP 409)."""


class UnauthorizedError(ServiceError):
    """Authentication failed or missing credentials (HTTP 401)."""


class NotFoundError(ServiceError):
    """Requested resource does not exist for this user (HTTP 404)."""

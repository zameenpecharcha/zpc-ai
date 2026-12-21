class DomainError(Exception):
    """Business rule violation."""


class NotFoundError(DomainError):
    pass


class PermissionDenied(DomainError):
    pass

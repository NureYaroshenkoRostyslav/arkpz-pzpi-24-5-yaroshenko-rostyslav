from http import HTTPStatus


class AppError(Exception):
    status_code: int = HTTPStatus.BAD_REQUEST
    code: str = "bad_request"

    def __init__(self, message_key: str | None = None, **params: object) -> None:
        self.message_key = message_key or self.code
        self.params = params
        super().__init__(self.message_key)


class NotFoundError(AppError):
    status_code = HTTPStatus.NOT_FOUND
    code = "not_found"

    def __init__(self, entity: str) -> None:
        super().__init__("not_found", entity=entity)


class ConflictError(AppError):
    status_code = HTTPStatus.CONFLICT
    code = "conflict"


class AuthenticationError(AppError):
    status_code = HTTPStatus.UNAUTHORIZED
    code = "unauthorized"


class PermissionDeniedError(AppError):
    status_code = HTTPStatus.FORBIDDEN
    code = "forbidden"


class PlanLimitError(AppError):
    status_code = HTTPStatus.FORBIDDEN
    code = "plan_limit_exceeded"


class DomainValidationError(AppError):
    status_code = HTTPStatus.UNPROCESSABLE_ENTITY
    code = "invalid_data"


class PayloadTooLargeError(AppError):
    status_code = HTTPStatus.REQUEST_ENTITY_TOO_LARGE
    code = "payload_too_large"

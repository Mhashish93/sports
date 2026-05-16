"""Domain/service-layer failures translated to HTTP by a FastAPI exception handler."""


class ServiceError(Exception):
    """Raise from services with an HTTP status and message body (`detail`)."""

    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)

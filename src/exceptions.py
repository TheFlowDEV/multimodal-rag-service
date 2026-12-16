class AppError(Exception):
    status_code: int = 500

    def __init__(self, message: str = "", status_code: int | None = None) -> None:
        super().__init__(message)
        if status_code is not None:
            self.status_code = status_code


class NotFoundError(AppError):
    status_code: int = 404


class WrongPasswordError(AppError):
    status_code: int = 401


class TokenError(AppError):
    status_code: int = 401


class UserAlreadyRegistered(AppError):
    status_code: int = 409


class InvalidFileError(AppError):
    status_code: int = 400


class FileTooLargeError(AppError):
    status_code: int = 413


class InvalidMessageError(AppError):
    status_code: int = 400

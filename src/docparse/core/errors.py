"""Typed domain exceptions mapped to explicit HTTP responses by FastAPI."""


class DocParseError(Exception):
    """Base error for predictable client or upstream failures."""

    status_code: int = 400

    def __init__(self, message: str, *, code: str = "docparse_error") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


class UnsupportedFileError(DocParseError):
    status_code = 415

    def __init__(self, message: str) -> None:
        super().__init__(message, code="unsupported_file")


class FileTooLargeError(DocParseError):
    status_code = 413

    def __init__(self, message: str) -> None:
        super().__init__(message, code="file_too_large")


class EmptyDocumentError(DocParseError):
    status_code = 422

    def __init__(self, message: str) -> None:
        super().__init__(message, code="empty_document")


class DocumentNotFoundError(DocParseError):
    status_code = 404

    def __init__(self, document_id: str) -> None:
        super().__init__(f"Document '{document_id}' was not found.", code="document_not_found")

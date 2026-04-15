class ScryfallError(Exception):
    """Raised for Scryfall network failures and 5xx server errors."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code

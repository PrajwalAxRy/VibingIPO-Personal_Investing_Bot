class MonitorError(Exception):
    """Base class for safe, user-facing monitor failures."""


class SourceUnavailableError(MonitorError):
    def __init__(self, source: str, detail: str) -> None:
        self.source = source
        self.detail = detail
        super().__init__(f"{source} is unavailable or blocked: {detail}")


class SourceLayoutError(MonitorError):
    def __init__(self, source: str, detail: str) -> None:
        self.source = source
        self.detail = detail
        super().__init__(
            f"{source} columns/layout changed; manual code maintenance is required: {detail}"
        )


class DataMatchError(MonitorError):
    pass


class ConfigurationError(MonitorError):
    pass


class TelegramError(MonitorError):
    pass


class CompletionStoreError(MonitorError):
    pass

"""Custom exceptions for pipeline operations."""


class PipelineError(Exception):
    """Base exception for pipeline errors."""

    pass


class ValidationError(PipelineError):
    """Validation failed."""

    pass


class APIError(PipelineError):
    """Benchmark API error."""

    def __init__(self, message: str, status_code: int | None = None):
        self.status_code = status_code
        super().__init__(message)


class PreprocessingError(PipelineError):
    """Preprocessing failed."""

    pass


class GenerationError(PipelineError):
    """Generation failed."""

    pass

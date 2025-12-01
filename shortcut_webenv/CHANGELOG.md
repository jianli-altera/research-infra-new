# Changelog

All notable changes to the SpreadJS WebEnv service will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.2] - 2025-01-29

### Added
- Smart HTTP error classification for file downloads with `FileDownloadError` exception
- Parameterized tests covering multiple 4xx and 5xx error codes
- Contract tests for API error propagation
- Error handling documentation in README.md
- Comprehensive test suite for error handling (11 tests)

### Changed
- **BREAKING BEHAVIOR**: File download errors (404, 403, etc.) now fail immediately without retries
  - Previously: 3 retries with exponential backoff (~13 seconds total)
  - Now: Immediate failure for client errors (4xx)
  - Impact: ~75% faster failure on invalid file URLs
- HTTP status code responses now accurately reflect error types:
  - `400 Bad Request` for invalid file URLs (was `500`)
  - `502 Bad Gateway` for upstream service errors
  - `504 Gateway Timeout` for timeout errors
- Error messages now include actual HTTP status codes and URLs instead of wrapped `RetryError`
- `@page_retry` decorator now excludes `FileDownloadError` from retry logic
- `spreadjs_env_app.py` now uses centralized error handling for all error types
- Session cleanup now consistently captures diagnostics (screenshots/videos) for all errors

### Fixed
- Confusing `RetryError` wrappers that obscured actual HTTP errors
- Wasteful retries on non-retriable errors (404, 403, etc.)
- Incorrect HTTP 500 status codes for client-side configuration errors
- Missing error unwrapping in `spreadjs_env_app.py` causing unclear error messages

For detailed technical analysis, see [docs/changelogs/v0.1.2-error-handling.md](docs/changelogs/v0.1.2-error-handling.md).

## [0.1.1] - Previous version
- Initial release with basic error handling

---

[0.1.2]: https://github.com/lyfegame/research-infra/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/lyfegame/research-infra/releases/tag/v0.1.1

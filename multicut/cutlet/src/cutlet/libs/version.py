from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("cutlet")
except PackageNotFoundError:
    # Package not installed, fallback for development
    __version__ = "0.0.0.dev"

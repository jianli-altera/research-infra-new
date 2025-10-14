"""
Configuration dataclasses for Cutlet components
"""

from dataclasses import dataclass, field
from pathlib import Path

import httpx

from cutlet.libs.constants import (
    DEFAULT_GIT_REPO,
    DEFAULT_HEARTBEAT_INTERVAL,
    DEFAULT_MAX_POOL_SIZE,
    DEFAULT_MIN_POOL_SIZE,
    DEFAULT_WORK_DIR,
)


@dataclass
class CutletConfig:
    """Main configuration for Cutlet orchestrator"""

    # VM Identity
    vm_id: str
    api_server_url: str

    # Pool Configuration (max_pool_size can be updated via events)
    max_pool_size: int = DEFAULT_MAX_POOL_SIZE

    # Paths
    work_dir: Path = field(default_factory=lambda: Path(DEFAULT_WORK_DIR))
    git_repo_path: Path = field(default_factory=lambda: Path(DEFAULT_GIT_REPO))

    def __post_init__(self):
        """Ensure paths are Path objects"""
        if not isinstance(self.work_dir, Path):
            self.work_dir = Path(self.work_dir)
        if not isinstance(self.git_repo_path, Path):
            self.git_repo_path = Path(self.git_repo_path)

        # Create work dir if needed
        self.work_dir.mkdir(parents=True, exist_ok=True)


@dataclass
class PoolCapacity:
    """Current capacity state of ExcelPool"""

    total: int
    idle: int
    busy: int
    failed: int

    @property
    def available(self) -> int:
        """Number of actors available for new sessions"""
        return self.idle


@dataclass
class SessionConfig:
    """Per-session configuration (comes from event)"""

    session_id: str
    init_file_url: str
    api_url: str  # Per-session API URL for add-on
    agent_url: str  # Per-session Agent URL for add-on


@dataclass
class ExcelPoolConfig:
    """Excel pool configuration (comes from event)"""

    max_pool_size: int = DEFAULT_MAX_POOL_SIZE
    min_pool_size: int = DEFAULT_MIN_POOL_SIZE
    heartbeat_interval: int = DEFAULT_HEARTBEAT_INTERVAL
    work_dir: Path = field(default_factory=lambda: Path(DEFAULT_WORK_DIR))
    api_server_url: str = ""  # For session heartbeats

    def __post_init__(self):
        """Ensure work_dir is a Path object"""
        if not isinstance(self.work_dir, Path):
            self.work_dir = Path(self.work_dir)
        self.min_pool_size = min(self.min_pool_size, self.max_pool_size)


@dataclass
class ExcelActorConfig:
    """Excel actor configuration (comes from event)"""

    actor_id: str
    work_dir: Path
    http_client: httpx.AsyncClient
    api_server_url: str  # For session heartbeats
    visible: bool = True

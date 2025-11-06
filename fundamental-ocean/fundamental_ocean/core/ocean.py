"""Main Ocean class that coordinates all functionality."""

import warnings
from pathlib import Path
from typing import Any, Dict, Optional

from fundamental_ocean.core.config import OceanConfig
from fundamental_ocean.db.analyses import ExecutionAnalysisQueries
from fundamental_ocean.db.benchmark_runs import BenchmarkRunQueries
from fundamental_ocean.db.database import Database
from fundamental_ocean.db.executions import ExecutionQueries
from fundamental_ocean.db.repodata import RepoDataQueries
from fundamental_ocean.db.status_manager import StatusManager
from fundamental_ocean.db.tasks import TaskQueries
from fundamental_ocean.db.verifications import VerificationQueries
from fundamental_ocean.migration.migration_interface import MigrationInterface
from fundamental_ocean.processing.manifests import ManifestInterface
from fundamental_ocean.processing.process import ProcessInterface


class Ocean:
    """Main Ocean class for data lake operations.

    This class provides a two-layer query interface:
    - Layer 1: ocean.db - Raw SQL queries
    - Layer 2: ocean.executions/tasks/verifications - Domain queries
    """

    def __init__(
        self, profile: Optional[str] = None, config_path: Optional[Path] = None
    ):
        """Initialize Ocean with configuration.

        Args:
            profile: Profile name to use (default: from config)
            config_path: Path to config file (default: ~/.ocean/config.toml)
        """
        self.config = OceanConfig.load(config_path)
        self.profile = profile or self.config.default_profile
        self.profile_config = self.config.get_profile(self.profile)

        # Initialize components (lazy loading)
        self._database = None
        self._executions = None
        self._tasks = None
        self._verifications = None
        self._analyses = None
        self._benchmark_runs = None
        self._process = None
        self._manifests = None
        self._repodata = None
        self._migrate = None
        self._status_manager = None

    @property
    def db(self) -> Database:
        """Get database interface for raw SQL queries (Layer 1).

        Returns:
            Database instance for executing raw SQL

        Example:
            results = ocean.db.execute("SELECT * FROM executions WHERE ...")

        Note:
            If the DSN in config.toml doesn't contain schema routing parameters,
            this will inject them dynamically based on the current ENV variable.
            This ensures test environments query their own schema (dev) rather
            than production (public).
        """
        if self._database is None:
            if not self.profile_config.registry:
                raise ValueError(
                    f"Profile '{self.profile}' has no registry configuration"
                )

            dsn = self.profile_config.registry.dsn

            # Set search_path based on ENV to route queries to correct schema
            from fundamental_ocean.env_utils import get_environment, get_schema

            schema = get_schema(get_environment())

            # Create database with search_path (will be used for all connections)
            self._database = Database(dsn, search_path=f"{schema}, public")
            self._database.connect()

        return self._database

    @property
    def executions(self) -> ExecutionQueries:
        """Get execution query interface (Layer 2).

        Returns:
            ExecutionQueries instance for querying executions

        Example:
            executions = ocean.executions.query(
                benchmark_run_id="abc123",
                min_score=8.0
            )
        """
        if self._executions is None:
            self._executions = ExecutionQueries(self.db)
        return self._executions

    @property
    def tasks(self) -> TaskQueries:
        """Get task query interface (Layer 2).

        Returns:
            TaskQueries instance for querying tasks

        Example:
            tasks = ocean.tasks.query(split="train", limit=100)
        """
        if self._tasks is None:
            self._tasks = TaskQueries(self.db)
        return self._tasks

    @property
    def verifications(self) -> VerificationQueries:
        """Get verification query interface (Layer 2).

        Returns:
            VerificationQueries instance for querying verifications

        Example:
            verifications = ocean.verifications.query(
                trace_id="trace_12345"
            )
        """
        if self._verifications is None:
            self._verifications = VerificationQueries(self.db)
        return self._verifications

    @property
    def analyses(self) -> ExecutionAnalysisQueries:
        """Get execution analysis query interface (Layer 2).

        Returns:
            ExecutionAnalysisQueries instance for querying execution analyses

        Example:
            analyses = ocean.analyses.query(
                benchmark_run_id="abc123",
                task_id="Task_35"
            )
        """
        if self._analyses is None:
            self._analyses = ExecutionAnalysisQueries(self.db)
        return self._analyses

    @property
    def repodata(self) -> RepoDataQueries:
        """Get repodata query interface (Layer 2).

        Returns:
            RepoDataQueries instance for querying repodata

        Example:
            repodata = ocean.repodata.query(
                repo_name="fundamental-ocean",
                limit=10
            )
        """
        if self._repodata is None:
            self._repodata = RepoDataQueries(self.db)
        return self._repodata

    @property
    def benchmark_runs(self) -> BenchmarkRunQueries:
        """Get benchmark run query interface (Layer 2).

        Returns:
            BenchmarkRunQueries instance for querying benchmark runs

        Example:
            runs = ocean.benchmark_runs.list(
                benchmark_type="shortcut",
                status="running"
            )
        """
        if self._benchmark_runs is None:
            self._benchmark_runs = BenchmarkRunQueries(self.db)
        return self._benchmark_runs

    @property
    def manifests(self) -> ManifestInterface:
        """Get manifest creation interface.

        Returns:
            ManifestInterface instance for creating manifests

        Example:
            manifest_uri = ocean.manifests.from_executions(
                dataset="my-data",
                benchmark_run_id="abc123",
                min_score=8.0
            )
        """
        if self._manifests is None:
            self._manifests = ManifestInterface(
                self.executions, self.tasks, self.verifications, self.db
            )
        return self._manifests

    @property
    def process(self) -> ProcessInterface:
        """Get processing interface.

        Returns:
            ProcessInterface instance for job submission

        Example:
            job = ocean.process.submit(
                manifest=manifest,
                script="my_processor.py"
            )
        """
        if self._process is None:
            self._process = ProcessInterface(self.config, self.profile)
        return self._process

    @property
    def migrate(self) -> MigrationInterface:
        """Get migration interface for backfilling LangSmith traces.

        Returns:
            MigrationInterface instance for trace backfilling

        Example:
            result = ocean.migrate.backfill(
                benchmark_runs=["benchmark_20251030_070159_93de0a27"]
            )
        """
        if self._migrate is None:
            self._migrate = MigrationInterface()
        return self._migrate

    @property
    def status(self) -> StatusManager:
        """Get status manager for unified execution status updates.

        Returns:
            StatusManager instance for updating execution statuses

        Example:
            ocean.status.update_execution_status(
                execution_id="abc-123-uuid",
                status=ExecutionStatus.COMPLETED,
                benchmark_run_id="benchmark_20250101_120000"
            )
        """
        if self._status_manager is None:
            self._status_manager = StatusManager(self.db)
        return self._status_manager

    def validate(self, src: str, schema: str, rules: Optional[str] = None) -> bool:
        """Validate data against schema and quality rules.

        Args:
            src: Source data path (ocean:// URI)
            schema: Path to schema file
            rules: Optional path to validation rules

        Returns:
            True if validation passes
        """
        # TODO: Implement validation
        raise NotImplementedError("Validation not yet implemented")

    def publish(
        self,
        src: str,
        dest: str,
        run_id: str,
        as_alias: Optional[str] = None,
        to_hf: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Publish data from staging to curated.

        Args:
            src: Source path in staging
            dest: Destination path in curated
            run_id: Run ID for this publish
            as_alias: Optional alias to set (e.g., 'prod')
            to_hf: Optional Hugging Face export config

        Returns:
            Publish details
        """
        # TODO: Implement publishing
        raise NotImplementedError("Publishing not yet implemented")

    def access(
        self, dataset: str, alias: str = "prod", format: str = "parquet", **kwargs
    ) -> Dict[str, Any]:
        """Generate access specification for dataset.

        Args:
            dataset: Dataset name
            alias: Version alias (default: prod)
            format: Data format
            **kwargs: Additional access parameters

        Returns:
            Access specification dict
        """
        # TODO: Implement access spec generation
        raise NotImplementedError("Access spec generation not yet implemented")

    def registry(self) -> Dict[str, Any]:
        """Get registry interface for dataset management.

        Returns:
            Registry operations interface
        """
        # TODO: Implement registry operations
        raise NotImplementedError("Registry not yet implemented")

    def close(self):
        """Close all connections."""
        if self._database:
            self._database.disconnect()

    def __del__(self):
        """Destructor to warn about unclosed connections."""
        if self._database and self._database.conn:
            warnings.warn(
                "Ocean connection not properly closed. Use 'with Ocean() as ocean:' "
                "or explicitly call ocean.close()",
                ResourceWarning,
                stacklevel=2,
            )
            self.close()

    def __enter__(self):
        """Context manager entry."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()

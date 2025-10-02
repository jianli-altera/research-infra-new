"""Main Ocean class that coordinates all functionality."""

from typing import Optional, Dict, Any
from pathlib import Path

from fundamental_ocean.ocean.core.config import OceanConfig
from fundamental_ocean.ocean.core.unified_query import UnifiedQueryHandler
from fundamental_ocean.processing.manifest import Manifest
from fundamental_ocean.ocean.db.query import QueryCLI


class Ocean:
    """Main Ocean class for data lake operations.

    This class provides a unified interface for:
    - Database queries (using existing QueryCLI)
    - Data selection and manifest creation
    - Processing job submission
    - Validation
    - Publishing
    - Access spec generation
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

        # Initialize components
        self._db = None
        self._query_handler = None

    @property
    def db(self) -> QueryCLI:
        """Get database query interface (existing CLI functionality)."""
        if self._db is None:
            if not self.profile_config.registry:
                raise ValueError(
                    f"Profile '{self.profile}' has no registry configuration"
                )
            self._db = QueryCLI(self.profile_config.registry.dsn)
            self._db.connect()
        return self._db

    @property
    def query(self) -> UnifiedQueryHandler:
        """Get unified query handler for both db and select operations."""
        if self._query_handler is None:
            if not self.profile_config.registry:
                raise ValueError(
                    f"Profile '{self.profile}' has no registry configuration"
                )
            self._query_handler = UnifiedQueryHandler(self.profile_config.registry.dsn)
        return self._query_handler

    @property
    def select(self) -> UnifiedQueryHandler:
        """Alias for query handler (for backwards compatibility)."""
        return self.query

    def process(self, manifest: Manifest, script: str, **kwargs) -> Dict[str, Any]:
        """Submit a processing job to Modal.

        Args:
            manifest: Manifest of data to process
            script: Path to processing script
            **kwargs: Additional processing parameters

        Returns:
            Job submission details
        """
        # TODO: Implement Modal job submission
        raise NotImplementedError("Processing not yet implemented")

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
        if self._db:
            self._db.disconnect()
        if self._query_handler:
            self._query_handler.disconnect()

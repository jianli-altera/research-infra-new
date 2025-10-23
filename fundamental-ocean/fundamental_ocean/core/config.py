"""Ocean configuration management.

Handles loading and parsing of Ocean configuration from TOML files.
"""

from pathlib import Path
from typing import Dict, Optional, Any
import toml
from dataclasses import dataclass, field


@dataclass
class StoreConfig:
    """Storage backend configuration."""

    scheme: str  # s3, gcs, file
    bucket: Optional[str] = None
    root: str = "/"

    def resolve_uri(self, template: str, **kwargs) -> str:
        """Resolve a template URI with parameters."""
        # Add root to kwargs if not present
        if "root" not in kwargs:
            kwargs["root"] = self.root

        # Format the template
        path = template.format(**kwargs)

        # Build the full URI
        if self.scheme == "s3":
            return f"s3://{self.bucket}{path}"
        elif self.scheme == "gcs":
            return f"gs://{self.bucket}{path}"
        elif self.scheme == "file":
            return f"file://{path}"
        else:
            raise ValueError(f"Unknown storage scheme: {self.scheme}")


@dataclass
class RegistryConfig:
    """Registry database configuration."""

    dsn: str  # PostgreSQL connection string


@dataclass
class HuggingFaceConfig:
    """Hugging Face configuration."""

    org: str
    token: Optional[str] = None


@dataclass
class ProfileConfig:
    """Profile-specific configuration."""

    store: StoreConfig
    templates: Dict[str, str] = field(default_factory=dict)
    registry: Optional[RegistryConfig] = None

    def __post_init__(self):
        # Set default templates if not provided
        default_templates = {
            "curated": "{root}/curated/{version}/{project}/{split}/{format}/",
            "staging": "{root}/staging/{project}/{split}/{format}/",
            "manifests": "{root}/staging/{project}/{split}/manifests/",
            "logs": "{root}/_logs/ingest/",
            "raw": "{root}/raw/{source}/{date}/",
            "quarantine": "{root}/staging/quarantine/{project}/{split}/{format}/",
        }

        for key, value in default_templates.items():
            if key not in self.templates:
                self.templates[key] = value


@dataclass
class OceanConfig:
    """Main Ocean configuration."""

    profiles: Dict[str, ProfileConfig] = field(default_factory=dict)
    hf: Optional[HuggingFaceConfig] = None
    default_profile: str = "prod"

    @classmethod
    def load(cls, config_path: Optional[Path] = None) -> "OceanConfig":
        """Load configuration from TOML file.

        Args:
            config_path: Path to config file. If None, uses ~/.ocean/config.toml

        Returns:
            OceanConfig instance
        """
        if config_path is None:
            config_path = Path.home() / ".ocean" / "config.toml"

        if not config_path.exists():
            # Return default config if file doesn't exist
            return cls._create_default()

        # Load TOML
        config_data = toml.load(config_path)

        # Parse profiles
        profiles = {}
        for profile_name, profile_data in config_data.get("profile", {}).items():
            # Parse store config
            store_data = profile_data.get("store", {})
            store = StoreConfig(
                scheme=store_data.get("scheme", "file"),
                bucket=store_data.get("bucket"),
                root=store_data.get("root", "/"),
            )

            # Parse registry config
            registry = None
            if "registry" in profile_data:
                registry = RegistryConfig(dsn=profile_data["registry"]["dsn"])

            # Create profile
            profiles[profile_name] = ProfileConfig(
                store=store,
                templates=profile_data.get("templates", {}),
                registry=registry,
            )

        # Parse HF config
        hf = None
        if "hf" in config_data:
            hf = HuggingFaceConfig(
                org=config_data["hf"]["org"], token=config_data["hf"].get("token")
            )

        return cls(
            profiles=profiles,
            hf=hf,
            default_profile=config_data.get("default_profile", "prod"),
        )

    @classmethod
    def _create_default(cls) -> "OceanConfig":
        """Create default configuration with fixed values.

        This creates a minimal default configuration that should be customized
        by creating a ~/.ocean/config.toml file.
        """
        # Use environment-aware database URL from fundamental_ocean.config
        # This ensures dev/prod schema isolation works correctly
        from fundamental_ocean.config import get_database_url

        default_dsn = get_database_url()
        default_bucket = "fundamental-ocean"

        # Create default profile with GCS backend
        default_store = StoreConfig(scheme="gcs", bucket=default_bucket, root="/")
        default_registry = RegistryConfig(dsn=default_dsn)
        default_profile = ProfileConfig(store=default_store, registry=default_registry)

        return cls(profiles={"prod": default_profile}, default_profile="prod")

    def get_profile(self, profile_name: Optional[str] = None) -> ProfileConfig:
        """Get a profile configuration.

        Args:
            profile_name: Name of profile. If None, uses default_profile.

        Returns:
            ProfileConfig instance

        Raises:
            KeyError: If profile doesn't exist
        """
        if profile_name is None:
            profile_name = self.default_profile

        if profile_name not in self.profiles:
            raise KeyError(f"Profile '{profile_name}' not found in configuration")

        return self.profiles[profile_name]

    def resolve_uri(self, logical_uri: str, profile_name: Optional[str] = None) -> str:
        """Resolve a logical ocean:// URI to physical storage URI.

        Args:
            logical_uri: URI like ocean://curated/v1/myproj/train/parquet/
            profile_name: Profile to use for resolution

        Returns:
            Physical URI like s3://bucket/curated/v1/myproj/train/parquet/
        """
        if not logical_uri.startswith("ocean://"):
            # Already physical URI
            return logical_uri

        # Strip ocean:// prefix
        path = logical_uri[8:]

        # Get profile
        profile = self.get_profile(profile_name)

        # Simple resolution - just prepend storage backend
        # In future, could do template matching here
        return profile.store.resolve_uri("{root}" + path)

    def save(self, config_path: Optional[Path] = None):
        """Save configuration to TOML file.

        Args:
            config_path: Path to save to. If None, uses ~/.ocean/config.toml
        """
        if config_path is None:
            config_path = Path.home() / ".ocean" / "config.toml"

        # Ensure directory exists
        config_path.parent.mkdir(parents=True, exist_ok=True)

        # Build config dict
        config_data: Dict[str, Any] = {"default_profile": self.default_profile}

        # Add profiles
        profiles_dict = {}
        for name, profile in self.profiles.items():
            profile_data = {
                "store": {"scheme": profile.store.scheme, "root": profile.store.root}
            }

            if profile.store.bucket:
                profile_data["store"]["bucket"] = profile.store.bucket

            if profile.templates:
                profile_data["templates"] = profile.templates

            if profile.registry:
                profile_data["registry"] = {"dsn": profile.registry.dsn}

            profiles_dict[name] = profile_data

        config_data["profile"] = profiles_dict

        # Add HF config
        if self.hf:
            config_data["hf"] = {"org": self.hf.org}
            if self.hf.token:
                config_data["hf"]["token"] = self.hf.token

        # Save to file
        with open(config_path, "w") as f:
            toml.dump(config_data, f)

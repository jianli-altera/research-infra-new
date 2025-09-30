"""Dataset and manifest management for Ocean."""

from typing import List, Dict, Any, Optional
from datetime import datetime
from dataclasses import dataclass
from collections import defaultdict

from fundamental_ocean.ocean.core.filesystem import OceanFilesystem
from fundamental_ocean.ocean.core.config import OceanConfig
from fundamental_ocean.processing.manifest import Manifest


@dataclass
class DatasetInfo:
    """Information about a dataset."""
    name: str
    splits: List[str]
    manifest_count: int
    total_entries: int
    total_size_mb: float
    created_at: Optional[datetime] = None
    latest_manifest: Optional[str] = None


@dataclass
class ManifestInfo:
    """Information about a manifest."""
    uri: str
    run_id: str
    dataset: str
    split: str
    entry_count: int
    total_size_mb: float
    created_at: datetime
    query: Optional[str] = None


class DatasetManager:
    """Manages datasets and manifests in Ocean."""
    
    def __init__(self, config: Optional[OceanConfig] = None, profile: Optional[str] = None):
        """Initialize dataset manager.
        
        Args:
            config: Ocean configuration (loads default if None)
            profile: Profile name (uses default if None)
        """
        self.config = config or OceanConfig.load()
        self.profile = profile or self.config.default_profile
        self.fs = OceanFilesystem(self.config, self.profile)
        
    def list_datasets(self) -> List[DatasetInfo]:
        """List all datasets in the staging area.
        
        Returns:
            List of DatasetInfo objects
        """
        # Get staging root
        staging_root = "ocean://staging/"
        
        try:
            # List all directories in staging
            items = self.fs.ls(staging_root, detail=True)
            
            datasets = {}
            
            # Handle both dict and list returns from ls
            if isinstance(items, dict):
                items_iter = items.items()
            else:
                # If ls returns a list, convert to dict format
                items_iter = [(item.get('name', item), item) for item in items]
            
            for item_path, item_info in items_iter:
                if item_info.get('type') == 'directory':
                    # Extract dataset name from path
                    # Path format: fundamental-ocean/staging/{dataset}/
                    path_parts = item_path.strip('/').split('/')
                    if len(path_parts) >= 3:
                        dataset_name = path_parts[2]
                        
                        if dataset_name not in datasets:
                            datasets[dataset_name] = self._get_dataset_info(dataset_name)
                            
            return list(datasets.values())
            
        except Exception as e:
            print(f"Error listing datasets: {e}")
            return []
            
    def list_manifests(self, dataset: Optional[str] = None, 
                      split: Optional[str] = None) -> List[ManifestInfo]:
        """List manifests, optionally filtered by dataset and split.
        
        Args:
            dataset: Filter by dataset name
            split: Filter by split (train/test/val)
            
        Returns:
            List of ManifestInfo objects
        """
        manifests = []
        
        if dataset:
            # List manifests for specific dataset
            datasets_to_check = [dataset]
        else:
            # List all datasets
            dataset_infos = self.list_datasets()
            datasets_to_check = [d.name for d in dataset_infos]
            
        for dataset_name in datasets_to_check:
            splits_to_check = [split] if split else ['train', 'test', 'val']
            
            for split_name in splits_to_check:
                manifest_dir = f"ocean://staging/{dataset_name}/{split_name}/manifests/"
                
                try:
                    # Check if directory exists
                    if not self.fs.exists(manifest_dir):
                        continue
                        
                    # List manifest files
                    items = self.fs.ls(manifest_dir, detail=True)
                    
                    # Handle both dict and list returns from ls
                    if isinstance(items, dict):
                        items_iter = items.items()
                    else:
                        items_iter = [(item.get('name', item), item) for item in items]
                    
                    for item_path, item_info in items_iter:
                        if item_path.endswith('.jsonl'):
                            # Extract manifest filename
                            filename = item_path.split('/')[-1]
                            manifest_uri = f"{manifest_dir}{filename}"
                            
                            # Load manifest to get details
                            try:
                                manifest = Manifest.load(manifest_uri)
                                stats = manifest.stats()
                                
                                manifest_info = ManifestInfo(
                                    uri=manifest_uri,
                                    run_id=manifest.run_id,
                                    dataset=dataset_name,
                                    split=split_name,
                                    entry_count=stats['entry_count'],
                                    total_size_mb=stats['total_mb'],
                                    created_at=manifest.created_at,
                                    query=manifest.query
                                )
                                manifests.append(manifest_info)
                                
                            except Exception as e:
                                print(f"Error reading manifest {manifest_uri}: {e}")
                                
                except Exception as e:
                    # Directory might not exist
                    continue
                    
        # Sort by creation time (newest first)
        manifests.sort(key=lambda m: m.created_at, reverse=True)
        return manifests
        
    def _get_dataset_info(self, dataset_name: str) -> DatasetInfo:
        """Get detailed information about a dataset.
        
        Args:
            dataset_name: Name of the dataset
            
        Returns:
            DatasetInfo object
        """
        splits = []
        total_manifests = 0
        total_entries = 0
        total_size_mb = 0.0
        latest_created = None
        latest_manifest_uri = None
        
        # Check each split
        for split in ['train', 'test', 'val']:
            split_dir = f"ocean://staging/{dataset_name}/{split}/"
            
            try:
                if self.fs.exists(split_dir):
                    splits.append(split)
                    
                    # Count manifests in this split
                    manifest_dir = f"{split_dir}manifests/"
                    if self.fs.exists(manifest_dir):
                        manifests = self.list_manifests(dataset=dataset_name, split=split)
                        
                        for manifest in manifests:
                            total_manifests += 1
                            total_entries += manifest.entry_count
                            total_size_mb += manifest.total_size_mb
                            
                            if latest_created is None or manifest.created_at > latest_created:
                                latest_created = manifest.created_at
                                latest_manifest_uri = manifest.uri
                                
            except Exception:
                continue
                
        return DatasetInfo(
            name=dataset_name,
            splits=splits,
            manifest_count=total_manifests,
            total_entries=total_entries,
            total_size_mb=total_size_mb,
            created_at=latest_created,
            latest_manifest=latest_manifest_uri
        )
        
    def get_manifest_details(self, manifest_uri: str) -> Dict[str, Any]:
        """Get detailed information about a specific manifest.
        
        Args:
            manifest_uri: URI of the manifest
            
        Returns:
            Dictionary with manifest details
        """
        try:
            manifest = Manifest.load(manifest_uri)
            stats = manifest.stats()
            
            # Group entries by various criteria
            by_source = defaultdict(int)
            by_task = defaultdict(int)
            by_model = defaultdict(int)
            score_distribution = defaultdict(int)
            
            for entry in manifest.entries:
                meta = entry.meta
                
                # Count by source
                if 'source' in meta:
                    by_source[meta['source']] += 1
                    
                # Count by task
                if 'task_id' in meta:
                    by_task[meta['task_id']] += 1
                    
                # Count by model
                if 'model' in meta:
                    by_model[meta['model']] += 1
                    
                # Score distribution (rounded to nearest integer)
                if 'avg_verification_score' in meta:
                    score = float(meta['avg_verification_score'])
                    score_bucket = int(round(score))
                    score_distribution[score_bucket] += 1
                    
            return {
                'manifest': manifest_uri,
                'run_id': manifest.run_id,
                'created_at': manifest.created_at.isoformat(),
                'dataset': manifest.dataset,
                'split': manifest.split,
                'query': manifest.query,
                'stats': stats,
                'breakdown': {
                    'by_source': dict(by_source),
                    'by_task': dict(by_task),
                    'by_model': dict(by_model),
                    'score_distribution': dict(score_distribution)
                }
            }
            
        except Exception as e:
            return {'error': str(e)}

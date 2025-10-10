import modal

# Volume for sharing files with sandboxes
sandbox_volume = modal.Volume.from_name(
    "spreadsheet_orchestrator_agent_volume", create_if_missing=True
)

# this is updated by the build_longcut_volume.py script
longcut_py_volume = modal.Volume.from_name("longcut_py_volume", create_if_missing=True)

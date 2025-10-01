import modal

# Volume for sharing files with sandboxes
sandbox_volume = modal.Volume.from_name(
    "spreadsheet_orchestrator_agent_volume", create_if_missing=True
)

longcut_py_volume = modal.Volume.from_name("longcut_py_volume", create_if_missing=True)

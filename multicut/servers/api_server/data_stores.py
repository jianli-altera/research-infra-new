import modal

vm_store = modal.Dict.from_name("multicut-vm-store", create_if_missing=True)
session_store = modal.Dict.from_name("multicut-session-store", create_if_missing=True)

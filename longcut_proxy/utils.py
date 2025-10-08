def pop_or_none(d, key: str) -> None:
    try:
        return d.pop(key)
    except Exception as e:
        return None
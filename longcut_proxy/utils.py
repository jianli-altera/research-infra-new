def pop_or_none(d, key: str | None):
    if key is None:
        return None
    try:
        return d.pop(key)
    except Exception as e:
        return None
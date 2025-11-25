async def pop_or_none(d, key: str | None):
    if key is None:
        return None
    try:
        return await d.pop.aio(key)
    except Exception as e:
        return None

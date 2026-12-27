"""Pure P3.5 acceptance checklist. Results do not grant execution authority."""


def acceptance_gaps(required: object, passed: object, failed: object) -> list[str]:
    """Return unique missing or failed check IDs in requirement order."""
    if type(required) is not list:
        return []

    green = {item for item in passed if type(item) is str and item} if type(passed) is list else set()
    red = {item for item in failed if type(item) is str and item} if type(failed) is list else None
    missing: list[str] = []
    seen: set[str] = set()
    for item in required:
        if type(item) is not str or not item or item in seen:
            continue
        seen.add(item)
        if red is None or item in red or item not in green:
            missing.append(item)
    return missing

def cell(value):
    """Neutralise spreadsheet formula injection in exported CSV."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text

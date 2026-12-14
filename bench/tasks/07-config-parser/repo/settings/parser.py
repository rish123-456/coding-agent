def parse_config(text: str) -> dict:
    """Parse simple `key = value` lines. Blank lines and lines starting with # are ignored."""
    config = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, value = line.split("=")
        config[key.strip()] = value.strip()
    return config

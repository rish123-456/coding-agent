import re


def parse_config(text: str) -> dict:
    """Parse simple `key = value` lines. Blank lines and lines starting with # are ignored."""
    config = {}
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise ValueError(f"line {lineno}: expected 'key = value'")
        key, value = line.split("=", 1)
        value = re.split(r"\s+#", value, maxsplit=1)[0]
        config[key.strip()] = value.strip()
    return config

parse_config crashes on values that contain '='

    db_url = postgres://localhost/app?sslmode=require

raises `ValueError: too many values to unpack`. Only the first '=' separates the key from the value.

Two related problems:
- Inline comments (whitespace followed by `#` after a value, e.g. `port = 5432  # default`)
  currently end up inside the value. They should be removed: the value should be "5432".
- A non-empty, non-comment line without any '=' should raise a ValueError whose message
  includes the line number, e.g. "line 3: expected 'key = value'".

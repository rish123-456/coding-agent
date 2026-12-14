import pytest
from settings import parse_config


def test_equals_in_value():
    cfg = parse_config("db_url = postgres://localhost/app?sslmode=require")
    assert cfg["db_url"] == "postgres://localhost/app?sslmode=require"


def test_inline_comment():
    cfg = parse_config("port = 5432  # default\nname = demo\t# app name")
    assert cfg == {"port": "5432", "name": "demo"}


def test_missing_equals_reports_line():
    with pytest.raises(ValueError, match="line 3"):
        parse_config("a = 1\n# comment\njust some words\n")

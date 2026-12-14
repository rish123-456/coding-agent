from settings import parse_config


def test_basic():
    text = """
    # database
    host = localhost
    port=5432
    """
    assert parse_config(text) == {"host": "localhost", "port": "5432"}

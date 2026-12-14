from textkit import slugify


def test_collapse_separators():
    assert slugify("Hello -- World!") == "hello-world"
    assert slugify("  a   b  ") == "a-b"


def test_accents():
    assert slugify("Café Déjà Vu") == "cafe-deja-vu"
    assert slugify("Ångström units") == "angstrom-units"

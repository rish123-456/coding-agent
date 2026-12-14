from textkit import slugify


def test_simple():
    assert slugify("Hello World") == "hello-world"


def test_numbers():
    assert slugify("Top 10 tips") == "top-10-tips"

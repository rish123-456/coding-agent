from textstats import word_count


def test_repeated_spaces():
    assert word_count("hello   world") == 2


def test_tabs_and_newlines():
    assert word_count("a\tb\nc") == 3


def test_only_whitespace():
    assert word_count("   \n ") == 0


def test_leading_and_trailing():
    assert word_count("  lead and trail  ") == 3

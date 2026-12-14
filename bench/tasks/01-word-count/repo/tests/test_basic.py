from textstats import char_frequency, word_count


def test_simple_sentence():
    assert word_count("the quick brown fox") == 4


def test_empty():
    assert word_count("") == 0


def test_char_frequency():
    assert char_frequency("Aab!") == {"a": 2, "b": 1}

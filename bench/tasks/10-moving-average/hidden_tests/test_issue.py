import pytest
from stats import moving_average


def test_basic():
    assert moving_average([1, 2, 3, 4, 5], 2) == [1.5, 2.5, 3.5, 4.5]
    assert moving_average([1, 2, 3, 4, 5], 5) == [3.0]
    assert moving_average([2, 4], 1) == [2.0, 4.0]


def test_invalid_window():
    for bad in (0, -1, 6):
        with pytest.raises(ValueError):
            moving_average([1, 2, 3, 4, 5], bad)

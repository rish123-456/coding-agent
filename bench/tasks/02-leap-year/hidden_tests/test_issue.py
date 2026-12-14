from calendar_utils import days_in_month, is_leap_year


def test_century_rules():
    assert is_leap_year(2000)
    assert not is_leap_year(1900)
    assert not is_leap_year(2100)
    assert is_leap_year(2024)
    assert not is_leap_year(2023)


def test_february_1900():
    assert days_in_month(1900, 2) == 28
    assert days_in_month(2000, 2) == 29

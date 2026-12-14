import pytest
from pagination import paginate


def test_page_zero_is_invalid():
    with pytest.raises(ValueError):
        paginate([1, 2, 3], 0)

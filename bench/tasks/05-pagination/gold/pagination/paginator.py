import math


def paginate(items: list, page: int, per_page: int = 10) -> list:
    """Return the items shown on `page` (pages start at 1)."""
    if page < 1:
        raise ValueError("pages start at 1")
    start = (page - 1) * per_page
    return items[start:start + per_page]


def page_count(n_items: int, per_page: int = 10) -> int:
    """How many pages are needed to show n_items."""
    return math.ceil(n_items / per_page)

Pagination skips the first page and miscounts pages

Pages are numbered from 1, but `paginate(list(range(25)), page=1)` returns items 10..19
instead of 0..9, so the first ten items can never be shown.

`page_count(25)` returns 2 but there are 3 pages (the last one has 5 items).
`page_count(0)` should be 0.

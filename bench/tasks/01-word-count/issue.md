word_count gives wrong results with extra spaces

`word_count("hello   world")` returns 4, but there are only 2 words.
Tabs and newlines between words should also work as separators, and a string
that only contains whitespace should have 0 words.

Feature request: moving_average

Please add `moving_average(values, window)` to the `stats` package. It should return the
average of every consecutive window of `window` values:

    moving_average([1, 2, 3, 4, 5], 2)  ->  [1.5, 2.5, 3.5, 4.5]
    moving_average([1, 2, 3, 4, 5], 5)  ->  [3.0]

`window` must be a positive integer that is not larger than the number of values;
otherwise raise ValueError. It must be importable as `from stats import moving_average`.

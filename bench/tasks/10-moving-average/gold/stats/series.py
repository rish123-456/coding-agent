def mean(values):
    if not values:
        raise ValueError("mean of empty list")
    return sum(values) / len(values)


def median(values):
    if not values:
        raise ValueError("median of empty list")
    s = sorted(values)
    mid = len(s) // 2
    return s[mid] if len(s) % 2 else (s[mid - 1] + s[mid]) / 2


def moving_average(values, window):
    if not isinstance(window, int) or window < 1 or window > len(values):
        raise ValueError("window must be between 1 and len(values)")
    return [sum(values[i:i + window]) / window for i in range(len(values) - window + 1)]

def word_count(text: str) -> int:
    """Return the number of words in `text`."""
    if not text:
        return 0
    return len(text.split(" "))


def char_frequency(text: str) -> dict:
    """Count letters (case-insensitive), ignoring everything else."""
    freq = {}
    for ch in text:
        if ch.isalpha():
            ch = ch.lower()
            freq[ch] = freq.get(ch, 0) + 1
    return freq

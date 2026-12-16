import re


def parse_duration(text):
    """Total seconds of a duration like '1h30m'."""
    total = 0
    for value, unit in re.findall(r"(\d+)([hms])", text):
        total += int(value) * {"h": 3600, "m": 60, "s": 1}[unit]
    return total

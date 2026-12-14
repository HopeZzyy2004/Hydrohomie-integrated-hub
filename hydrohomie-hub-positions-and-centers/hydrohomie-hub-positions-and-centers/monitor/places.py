import math
import re

PHONE_RE = re.compile(r"^[0-9+()\- ]{0,30}$")
MAX_PATH_POINTS = 30


class PathError(ValueError):
    pass


def in_range(lat, lng):
    return (isinstance(lat, (int, float)) and isinstance(lng, (int, float))
            and not isinstance(lat, bool) and not isinstance(lng, bool)
            and math.isfinite(lat) and math.isfinite(lng)
            and -90 <= lat <= 90 and -180 <= lng <= 180)


def parse_path(text):
    """Turn lines such as '8.4801, 124.6503' into [[lat, lng], ...]."""
    points = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        parts = [p for p in re.split(r"[,\s;]+", line) if p]
        if len(parts) != 2:
            raise PathError(f'The line "{line[:40]}" needs a latitude and a longitude.')
        try:
            lat, lng = float(parts[0]), float(parts[1])
        except ValueError:
            raise PathError(f'The line "{line[:40]}" has a value that is not a number.') from None
        if not in_range(lat, lng):
            raise PathError(f'The line "{line[:40]}" is outside the valid range.')
        points.append([round(lat, 6), round(lng, 6)])
    if len(points) > MAX_PATH_POINTS:
        raise PathError(f"Use at most {MAX_PATH_POINTS} points.")
    if len(points) == 1:
        raise PathError("A road path needs at least two points.")
    return points


def clean_path(value):
    """Stored paths are checked again before sending, so one bad value cannot block publishing."""
    if not isinstance(value, (list, tuple)) or not 2 <= len(value) <= MAX_PATH_POINTS:
        return []
    points = []
    for point in value:
        if not isinstance(point, (list, tuple)) or len(point) != 2 or not in_range(point[0], point[1]):
            return []
        points.append([round(float(point[0]), 6), round(float(point[1]), 6)])
    return points


def path_to_text(points):
    return "\n".join(f"{lat}, {lng}" for lat, lng in clean_path(points))


def clean_phone(value):
    value = (value or "").strip()
    return value if PHONE_RE.match(value) else ""

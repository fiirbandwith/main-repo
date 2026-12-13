"""Ore de festival: tot ce e înainte de 06:00 aparține nopții precedente (01:45 → 25:45)."""
import re
from typing import Optional

NIGHT_END_HOUR = 6


def festival_minutes(hhmm: str) -> Optional[int]:
    match = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", hhmm.strip())
    if not match:
        return None
    hour, minute = int(match[1]), int(match[2])
    return (hour + 24 if hour < NIGHT_END_HOUR else hour) * 60 + minute


def effective_start(time: str, delay_min: int) -> str:
    """Ora afișată după întârziere; o valoare care nu e HH:MM rămâne neschimbată."""
    start = festival_minutes(time)
    if start is None:
        return time
    hour, minute = divmod((start + delay_min) % (24 * 60), 60)
    return f"{hour:02d}:{minute:02d}"

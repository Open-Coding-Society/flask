"""What a finished try shows: reading the numbers an activity sends, and summing up a person's tries."""
from datetime import datetime, timezone

from activities.models import ActivityError
from model.presence import to_iso_z, utc_now

MAX_NUMBER = 1_000_000_000  # more than any real count, and it fits the database's integer


def number_field(body, name, limit=MAX_NUMBER):
    """A whole number from 0 to limit. 90.0 counts too: a game that keeps a result in a JSON file reads it back
    that way."""
    value = body.get(name)
    is_number = isinstance(value, (int, float)) and not isinstance(value, bool)
    if not is_number or not 0 <= value <= limit or value % 1 != 0:
        raise ActivityError(f"{name} must be a whole number from 0 to {limit}")
    return int(value)


def played_at(body):
    """When the try ended, as naive UTC. Without one, or with one in the future (a wrong clock), it is now."""
    value = body.get('played_at')
    now = utc_now()
    if value is None:
        return now
    try:
        moment = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if moment.tzinfo is None:
            raise ValueError
        return min(moment.astimezone(timezone.utc).replace(tzinfo=None), now)
    except (AttributeError, ValueError, OverflowError):
        raise ActivityError("played_at must be an ISO 8601 time with a timezone (Z or an offset)")


def best_try(finished):
    """The highest score, then the shortest time."""
    return min(finished, key=lambda session: (-session.score, session.duration_s))


def summary(sessions):
    """One line for each activity with a finished try, in the order they were first finished. The numbers are from
    the best try."""
    finished = [session for session in sessions if session.completed_at]
    finished.sort(key=lambda session: session.completed_at)
    tries = {}
    for session in finished:
        tries.setdefault(session.activity_id, []).append(session)

    lines = []
    for activity_id, its_tries in tries.items():
        best = best_try(its_tries).to_dict()
        lines.append({
            'activity_id': activity_id,
            'finished': True,
            'first_completed_at': to_iso_z(its_tries[0].completed_at),
            'best_score': best['score'],
            'tries': len(its_tries),
            'duration_s': best['duration_s'],
            'mistakes': best['mistakes'],
            'hints': best['hints'],
        })
    return lines

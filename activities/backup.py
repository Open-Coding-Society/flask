"""Export/import of activity_sessions for the drop-and-rebuild upgrade process (api/data_export_import_api.py). People
are matched by uid and tries by their client_id, never by database ids, because ids change when tables are rebuilt.
Import skips a try that already exists, so running it twice is safe."""
from datetime import datetime

from __init__ import db
from activities.models import ActivitySession
from model.user import User


def to_iso(moment):
    """Naive UTC datetime -> '...Z', to the microsecond, so a round trip keeps the exact time."""
    return moment.isoformat(timespec="microseconds") + "Z" if moment else None


def from_iso(value):
    return datetime.fromisoformat(value.replace("Z", "")) if value else None


def export_activity_sessions():
    uid_of = {user.id: user.uid for user in User.query.all()}
    return [{
        'uid': uid_of.get(session._user_id),
        'client_id': session._client_id,
        'provider': session._provider,
        'lesson_id': session._lesson_id,
        'activity_id': session._activity_id,
        'device': session._device,
        'started_at': to_iso(session._started_at),
        'completed_at': to_iso(session._completed_at),
        'score': session._score,
        'duration_s': session._duration_s,
        'mistakes': session._mistakes,
        'hints': session._hints,
    } for session in ActivitySession.query.order_by(ActivitySession.id)]


def import_activity_sessions(rows):
    """Restores the tries in rows. Returns {imported, skipped, failed, errors}."""
    result = {'imported': 0, 'skipped': 0, 'failed': 0, 'errors': []}
    user_id = {user.uid: user.id for user in User.query.all()}
    for item in rows:
        try:
            if item.get('uid') not in user_id:
                raise ValueError(f"no user {item.get('uid')}")
            owner = user_id[item['uid']]
            if ActivitySession.query.filter_by(_user_id=owner, _client_id=item['client_id']).first():
                result['skipped'] += 1
                continue
            session = ActivitySession(owner, item['client_id'], item['provider'], item['lesson_id'],
                                      item['activity_id'], item.get('device'))
            session._started_at = from_iso(item['started_at'])
            session._completed_at = from_iso(item.get('completed_at'))
            session._score = item.get('score')
            session._duration_s = item.get('duration_s')
            session._mistakes = item.get('mistakes')
            session._hints = item.get('hints')
            db.session.add(session)
            db.session.commit()
            result['imported'] += 1
        except Exception as e:
            db.session.rollback()
            result['failed'] += 1
            result['errors'].append(f"activity session {item.get('client_id')}: {e}"[:200])
    return result

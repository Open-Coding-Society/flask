from __init__ import db
from model.presence import to_iso_z, utc_now

MAX_ID = 2_147_483_647  # the largest id the column holds


class ActivityError(Exception):
    """A request that can't be used. The API answers 400 with the message."""


class ActivitySession(db.Model):
    """One try at an activity of an OCS lesson, such as a level of a VR game. It starts empty, and its evidence is
    written once, when the try is finished. client_id is made by the activity, so a request that is sent again
    after a lost connection finds the same try."""
    __tablename__ = 'activity_sessions'
    __table_args__ = (
        db.UniqueConstraint('_user_id', '_client_id', name='uq_activity_session_client'),
        db.Index('ix_activity_session_lesson', '_user_id', '_lesson_id'),
    )

    id = db.Column(db.Integer, primary_key=True)
    _user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    _client_id = db.Column(db.String(64), nullable=False)
    _provider = db.Column(db.String(20), nullable=False)  # a name in activities/providers, such as 'vr'
    _lesson_id = db.Column(db.String(255), nullable=False)  # the lesson page's permalink
    _activity_id = db.Column(db.String(120), nullable=False)
    _device = db.Column(db.String(64), nullable=True)
    _started_at = db.Column(db.DateTime, nullable=False, default=utc_now)
    _completed_at = db.Column(db.DateTime, nullable=True)  # NULL until the try is finished
    _score = db.Column(db.Integer, nullable=True)
    _duration_s = db.Column(db.Integer, nullable=True)
    _mistakes = db.Column(db.Integer, nullable=True)
    _hints = db.Column(db.Integer, nullable=True)

    def __init__(self, user_id, client_id, provider, lesson_id, activity_id, device=None):
        self._user_id = user_id
        self._client_id = client_id
        self._provider = provider
        self._lesson_id = lesson_id
        self._activity_id = activity_id
        self._device = device

    @property
    def provider(self): return self._provider

    @property
    def activity_id(self): return self._activity_id

    @property
    def completed_at(self): return self._completed_at

    @property
    def score(self): return self._score

    @property
    def duration_s(self): return self._duration_s

    def same_activity(self, provider, lesson_id, activity_id):
        return (self._provider, self._lesson_id, self._activity_id) == (provider, lesson_id, activity_id)

    def to_dict(self):
        return {
            'session_id': self.id,
            'client_id': self._client_id,
            'provider': self._provider,
            'lesson_id': self._lesson_id,
            'activity_id': self._activity_id,
            'completed': self._completed_at is not None,
            'completed_at': to_iso_z(self._completed_at),
            'score': self._score,
            'duration_s': self._duration_s,
            'mistakes': self._mistakes,
            'hints': self._hints,
        }

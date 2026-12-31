"""OCS VR (Open-Coding-Society/vr-game): one try is one level of the game."""
from activities.evidence import number_field, played_at


def read_evidence(body):
    return {
        '_score': number_field(body, 'score', limit=100),
        '_duration_s': number_field(body, 'duration_s'),
        '_mistakes': number_field(body, 'mistakes'),
        '_hints': number_field(body, 'hints'),
        '_completed_at': played_at(body),
    }

"""
Activities API: what a student did in an activity of an OCS lesson, such as a level of the VR game.

An OCS lesson owns the page, the questions, the submission and the grade. An activity only reports: it starts a try,
finishes it with its evidence, and the lesson page reads the caller's own results back by the lesson's permalink.
Everybody reads and writes only their own tries, and a guest account can't use it.

    POST /api/activities/sessions                  start a try, or find it again by its client_id
    POST /api/activities/sessions/<id>/complete    finish it with its evidence, once
    GET  /api/activities/results?lesson_id=...     the caller's results for one lesson

A result comes from the student's own computer, so it shows that they did the activity. It is not a grade.
"""
from flask import Blueprint, g, jsonify, request
from flask_restful import Api, Resource

from activities import sessions
from activities.evidence import summary
from activities.models import ActivityError
from api.authorize import token_required
from api.request_body import json_object

activities_api = Blueprint('activities_api', __name__, url_prefix='/api/activities')
api = Api(activities_api)


class ActivitiesAPI:
    class _Start(Resource):
        @token_required()
        def post(self):
            try:
                session, created = sessions.start(g.current_user, json_object())
            except ActivityError as e:
                return {'message': str(e)}, 400
            return session.to_dict(), 201 if created else 200

    class _Complete(Resource):
        @token_required()
        def post(self, session_id):
            try:
                session = sessions.finish(g.current_user, session_id, json_object())
            except ActivityError as e:
                return {'message': str(e)}, 400
            if session is None:
                return {'message': 'Session not found'}, 404
            return jsonify(session.to_dict())

    class _Results(Resource):
        @token_required()
        def get(self):
            try:
                lesson_id = sessions.lesson_path(request.args.get('lesson_id'))
            except ActivityError as e:
                return {'message': str(e)}, 400
            tries = sessions.of_lesson(g.current_user, lesson_id)
            return jsonify({'lesson_id': lesson_id, 'uid': g.current_user.uid, 'activities': summary(tries)})

    api.add_resource(_Start, '/sessions')
    api.add_resource(_Complete, '/sessions/<int:session_id>/complete')
    api.add_resource(_Results, '/results')

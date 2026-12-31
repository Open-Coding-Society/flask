"""Staff-issued password reset codes (model/reset_code.py): issue one, and use one."""
from flask import current_app, g
from flask_restful import Resource

from __init__ import app
from api.authorize import token_required
from api.request_body import json_object
from model import account_types, reset_code
from model.user import User, meets_password_rule, WeakPasswordError


class _Issue(Resource):
    @token_required(account_types.staff_roles())
    def post(self):
        """{"uid": ...} -> a code to hand to that person."""
        uid = json_object().get('uid')
        if not isinstance(uid, str) or not uid:
            return {'message': 'uid is required'}, 400
        user = User.query.filter_by(_uid=uid).first()
        if user is None:
            return {'message': f'User {uid} not found'}, 404
        refusal = reset_code.may_issue(g.current_user, user)
        if refusal:
            return {'message': refusal}, 403
        code = reset_code.issue(uid, by_admin=g.current_user.is_admin())
        current_app.logger.info("AUDIT reset_code_issued uid=%r by=%r", uid, g.current_user.uid)
        return {'uid': uid, 'code': code, 'minutes': reset_code.CODE_SECONDS // 60}


class _Redeem(Resource):
    def post(self):
        """{"uid", "code", "newPassword"}: sets the password if the code is right. Open to anyone, and limited
        by permissions.json."""
        body = json_object()
        # nosemgrep: flask-account-from-request - the person is locked out, so no one is signed in; the one-time code for this uid is the proof
        uid, code, password = body.get('uid'), body.get('code'), body.get('newPassword')
        if not all(isinstance(value, str) and value for value in (uid, code, password)):
            return {'message': 'uid, code, and newPassword are required'}, 400
        # Check the rule before the code is spent on a weak password
        if not meets_password_rule(password):
            raise WeakPasswordError()
        entry = reset_code.redeem(uid, code)
        user = User.query.filter_by(_uid=uid).first() if entry else None
        # One answer for every failure, so this does not say which user ids exist
        if user is None:
            current_app.logger.warning("AUDIT reset_code_refused uid=%r", uid)
            return {'message': 'That code is wrong or has expired. Ask for a new one.'}, 403
        if user.update({'password': password}) is None:
            return {'message': 'The password could not be saved. Ask for a new code.'}, 500
        current_app.logger.info("AUDIT reset_code_used uid=%r", uid)
        response = {'message': f'Password reset for {uid}'}
        statement = reset_code.statement(uid, entry["by_admin"])
        if statement:
            response['statement'] = statement
        return response


def register(api):
    # the accounts table asks the same rule to decide where to show its button
    app.add_template_global(reset_code.may_issue, 'may_issue_reset_code')
    api.add_resource(_Issue, '/reset-code')
    api.add_resource(_Redeem, '/reset-code/redeem')

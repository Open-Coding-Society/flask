from flask import Blueprint, current_app, jsonify  # jsonify creates an endpoint response object
from flask_restful import Api, Resource # used for REST API building
import requests  # used for testing 
import random

from api.authorize import token_required
from hacks.jokes import *

joke_api = Blueprint('joke_api', __name__,
                   url_prefix='/api/jokes')

# API generator https://flask-restful.readthedocs.io/en/latest/api.html#id1
api = Api(joke_api)


def _vote_response(joke_id, add_vote):
    try:
        add_vote(joke_id)
    except PermissionError as error:
        current_app.logger.error("Cannot update joke %s. Check the jokes file permissions: %s", joke_id, error)
        return {
            "message": "Voting is unavailable. The server cannot write to the jokes file.",
            "code": "storage_down",
        }, 503
    return jsonify(getJoke(joke_id))


class JokesAPI:
    # not implemented
    class _Create(Resource):
        def post(self, joke):
            pass
            
    # getJokes()
    class _Read(Resource):
        def get(self):
            return jsonify(getJokes())

    # getJoke(id)
    class _ReadID(Resource):
        def get(self, id):
            return jsonify(getJoke(id))

    # getRandomJoke()
    class _ReadRandom(Resource):
        def get(self):
            return jsonify(getRandomJoke())
    
    # countJokes()
    class _ReadCount(Resource):
        def get(self):
            count = countJokes()
            countMsg = {'count': count}
            return jsonify(countMsg)

    # put method: addJokeHaHa
    class _UpdateLike(Resource):
        @token_required()
        def put(self, id):
            return _vote_response(id, addJokeHaHa)

    # put method: addJokeBooHoo
    class _UpdateJeer(Resource):
        @token_required()
        def put(self, id):
            return _vote_response(id, addJokeBooHoo)

    # building RESTapi resources/interfaces, these routes are added to Web Server
    api.add_resource(_Create, '/create/<string:joke>', '/create/<string:joke>/')
    api.add_resource(_Read, "", '/')
    api.add_resource(_ReadID, '/<int:id>', '/<int:id>/')
    api.add_resource(_ReadRandom, '/random', '/random/')
    api.add_resource(_ReadCount, '/count', '/count/')
    api.add_resource(_UpdateLike, '/like/<int:id>', '/like/<int:id>/', '/up/<int:id>', '/up/<int:id>/')
    api.add_resource(_UpdateJeer, '/jeer/<int:id>', '/jeer/<int:id>/', '/down/<int:id>', '/down/<int:id>/')

if __name__ == "__main__": 
    # server = "http://127.0.0.1:5000" # run local
    server = 'https://flask.opencodingsociety.com' # run from web
    url = server + "/api/jokes"
    responses = []  # responses list

    # get count of jokes on server
    count_response = requests.get(url+"/count")
    count_json = count_response.json()
    count = count_json['count']

    # This client is signed out. Use the API Runner or joke.http after login to vote.
    num = str(random.randint(0, count-1)) # test a random record
    responses.append(
        requests.get(url+"/"+num)  # read joke by id
        ) 

    # obtain a random joke
    responses.append(
        requests.get(url+"/random")  # read a random joke
        ) 

    # cycle through responses
    for response in responses:
        print(response)
        try:
            print(response.json())
        except:
            print("unknown error")
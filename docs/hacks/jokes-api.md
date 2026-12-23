# Jokes API: follow your first Flask request
Send two read-only requests in VS Code and trace each URL to the Python method that builds its response.
- permalink: /flask/hacks/jokes-api/

How many jokes does the server know? You can ask it for **one number** or
download **every joke** and count them yourself. Try both. You do not need
an account for these reads.

## Open the starter

1. Open the Flask repository in VS Code and start the backend using the
   [setup instructions](../../README.md). Open [hacks/joke.http](../../hacks/joke.http)
   beside [hacks/joke.py](../../hacks/joke.py).
2. Install **REST Client** by Huachao Mao. Run **REST Client: Switch Environment**
   and select **local**. The shared `baseUrl` in `.vscode/settings.json` normally
   points to `http://127.0.0.1:8587`. Check that the port matches your server.
3. Click **Send Request** above the first block, then the second. Stop before
   the `PUT` requests: those change votes. These are manual checks, not
   automated tests.

```http
### Count jokes
GET {{baseUrl}}/api/jokes/count
Accept: application/json

### Read jokes
GET {{baseUrl}}/api/jokes
Accept: application/json
```

Look for `200 OK` and a JSON content type in both responses. The first body
starts with `{`: it is an object with a `count` field, for example `{"count": 18}`.
The second starts with `[`: it is an array of joke objects. Does the number of
items match `count`? A vote changes a joke, not the length of the list.

## Find the Python method

[main.py](../../main.py) registers `joke_api`. In [hacks/joke.py](../../hacks/joke.py),
find the `Blueprint` with `url_prefix='/api/jokes'`. Scroll to `api.add_resource`
inside `JokesAPI`. Add the registered path to the prefix, then use the HTTP
verb to choose the method.

| Request | Handler | What goes into `jsonify` |
| --- | --- | --- |
| `GET /api/jokes/count` | `_ReadCount.get()` | A dictionary with the result of `countJokes()` under `count` |
| `GET /api/jokes` | `_Read.get()` | The list returned by `getJokes()` |
| `GET /api/jokes/14` | `_ReadID.get(id)` | One dictionary from `getJoke(14)` if index 14 exists |
| `GET /api/jokes/random` | `_ReadRandom.get()` | One dictionary from `getRandomJoke()` on a nonempty list |

The count handler is a good first breakpoint. Start `main.py` in the VS Code
debugger, pause on `count = countJokes()` and resend the count request. Step
over the call to see an integer. Step again to see `countMsg`, a dictionary.
Continue to let `jsonify` send the response. Which line chose the key `count`?

## Read before writing

`PUT /api/jokes/like/0` and `PUT /api/jokes/jeer/0` each change a stored
counter and then return the whole updated joke. Only try them on your own
local data. Running `hacks/joke.py` directly runs a client that sends votes
to the deployed server; it does **not** start your local Flask app.

The `/create/<string:joke>` route is registered, but `_Create.post()` contains
only `pass`. A route in the list is not evidence that it saves anything.

Next, step **into** `countJokes()` and follow
[the data from Python to the JSON file](jokes-data.md).

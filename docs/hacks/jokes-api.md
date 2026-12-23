# Jokes API: follow your first Flask request
Run JavaScript in your browser, inspect the HTTP status and JSON data, then trace the request to Python.
- permalink: /flask/hacks/jokes-api/

How many jokes does the server know? You can ask it for **one number** or
download **every joke** and count them yourself. Try both. You do not need
an account for these reads.

## Run JavaScript in your browser

On Pages, open **Inspect** and select **Network**. Choose **GET: Count jokes**
and press **Run**. Switch to **GET: Read all jokes** and run again. Changing
the selection changes the code, not the server.

Pages supplies `pythonURI` and `fetchOptions`. For local work, open Pages on
`localhost` and start your [Flask backend](../../README.md) on port 8587.
On the published site the same code talks to the deployed Flask server.
**PUT changes a stored vote.** Sign in on the site you're using before voting.
Use local data for practice. Votes on the published site change shared data.

<!-- API_RUNNER: Compare the count with the length of the list. | id: jokes -->
```javascript
// @request GET count: Count jokes
return fetch(`${pythonURI}/api/jokes/count`, {
  ...fetchOptions,
  method: 'GET',
})
  .then(response => {
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.json();
  })
  .then(data => {
    console.log('Joke count:', data.count);
  })
  .catch(error => {
    throw new Error(`Could not count jokes: ${error.message}`);
  });

// @request GET list: Read all jokes
return fetch(`${pythonURI}/api/jokes`, {
  ...fetchOptions,
  method: 'GET',
})
  .then(response => {
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.json();
  })
  .then(data => {
    console.log('List length:', data.length);
    console.table(data);
  })
  .catch(error => {
    throw new Error(`Could not read jokes: ${error.message}`);
  });

// @request GET one: Read joke 0
return fetch(`${pythonURI}/api/jokes/0`, {
  ...fetchOptions,
  method: 'GET',
})
  .then(response => {
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.json();
  })
  .then(data => {
    console.log(data.joke);
  })
  .catch(error => {
    throw new Error(`Could not read joke 0: ${error.message}`);
  });

// @request GET random: Read a random joke
return fetch(`${pythonURI}/api/jokes/random`, {
  ...fetchOptions,
  method: 'GET',
})
  .then(response => {
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.json();
  })
  .then(data => {
    console.log('Random ID:', data.id);
  })
  .catch(error => {
    throw new Error(`Could not read a random joke: ${error.message}`);
  });

// @request PUT like: Like joke 0 (sign in)
return fetch(`${pythonURI}/api/jokes/like/0`, {
  ...fetchOptions,
  method: 'PUT',
})
  .then(response => {
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.json();
  })
  .then(data => {
    console.log('Likes:', data.haha);
  })
  .catch(error => {
    throw new Error(`Could not like joke 0: ${error.message}`);
  });

// @request PUT jeer: Jeer joke 0 (sign in)
return fetch(`${pythonURI}/api/jokes/jeer/0`, {
  ...fetchOptions,
  method: 'PUT',
})
  .then(response => {
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.json();
  })
  .then(data => {
    console.log('Jeers:', data.boohoo);
  })
  .catch(error => {
    throw new Error(`Could not jeer joke 0: ${error.message}`);
  });
```

## Inspect the result

- **Status** shows the HTTP response code. A `404` is still a response, so
  `.catch` doesn't see it. The first `.then` checks `response.ok` and throws,
  and `.catch` then reports the failure. `.catch` also handles a server that
  never answers.
- **Data** shows the response body. The count is an object like `{"count": 18}`.
  The list is an array. `response.json()` in the first `.then` turns the body
  into the value the next `.then` receives as `data`. Why does one example use
  `data.count` and the other `data.length`?
- Each example **returns** its `fetch(...)` chain. The runner waits for that
  chain to finish; without `return`, the example ends before any `.then` runs.
- **Console** shows what your code prints. Try `console.log(data[0].joke)`
  in the list example. **Network** shows the URL, method, status and response
  even when you change what you print. Look for the GET, not the browser's
  OPTIONS check.
- **Sources** (or **Debugger**): add `debugger;` as the first line of each
  `.then` and run with developer tools open. Inspect `response.status` at the
  first pause and `data` at the second, then resume. Each `.then` sees only its
  own parameter. Each selection runs as its own script.

For the same manual checks in VS Code, open [hacks/joke.http](../../hacks/joke.http)
beside [hacks/joke.py](../../hacks/joke.py). Select the **local** REST Client
environment and send the first two GET requests. Compare the response bodies
with the browser's Data panel.

## Find the Python method

[main.py](../../main.py) registers `joke_api`. In [hacks/joke.py](../../hacks/joke.py),
find the `Blueprint` with `url_prefix='/api/jokes'`. Scroll to `api.add_resource`
inside `JokesAPI`. Add the registered path to the prefix, then use the HTTP
verb to choose the method.

| Request | Handler | What goes into `jsonify` |
| --- | --- | --- |
| `GET /api/jokes/count` | `_ReadCount.get()` | A dictionary with the result of `countJokes()` under `count` |
| `GET /api/jokes` | `_Read.get()` | The list returned by `getJokes()` |
| `GET /api/jokes/0` | `_ReadID.get(id)` | One dictionary from `getJoke(0)` if index 0 exists |
| `GET /api/jokes/random` | `_ReadRandom.get()` | One dictionary from `getRandomJoke()` on a nonempty list |

The count handler is a good first breakpoint. Start `main.py` in the VS Code
debugger, pause on `count = countJokes()` and resend the count request. Step
over the call to see an integer. Step again to see `countMsg`, a dictionary.
Continue to let `jsonify` send the response. Which line chose the key `count`?

## Read before writing

Read joke 0 first. `PUT /api/jokes/like/0` adds one to `haha`, and
`PUT /api/jokes/jeer/0` adds one to `boohoo`. On success, expect **200** and
the entire updated joke. Run **GET: Read joke 0** again to check the change.

Why does `method: 'PUT'` come **after** `...fetchOptions`? The spread copies
the site's defaults, including `method: 'GET'`. The last value for `method` wins.
It also copies `credentials: 'include'`, so the browser sends an eligible
login cookie automatically. Never paste cookies, tokens or passwords into
the editor. Local and deployed sign-ins are separate.

Flask's [permissions](../../model/dataconfigs/permissions.json) keep the reads
public. Votes follow the signed-in `PUT /api` rule and both handlers use
[`@token_required()`](../../api/authorize.py). With no usable login, expect
**401**. An inactive or restricted account can get **403**. Read the reason
in **Data**. Neither refusal adds a vote.

A **503** with `storage_down` means you passed the account check, but the
server cannot write to the jokes file. Report it to the server operator;
signing in again won't change the file permissions.

In REST Client, sign in separately with [user_auth.http](../../api/user_auth.http)
in the same environment before voting. Running `hacks/joke.py` directly only
tests reads; it does **not** start Flask.

The `/create/<string:joke>` route is registered, but `_Create.post()` contains
only `pass`. A route in the list is not evidence that it saves anything.

Next, step **into** `countJokes()` and follow
[the data from Python to the JSON file](jokes-data.md).

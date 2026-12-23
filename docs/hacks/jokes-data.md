# Jokes data: follow a joke into a JSON file
Read the Python functions behind the Jokes API and see why a vote survives a server restart.
- permalink: /flask/hacks/jokes-data/

Open [hacks/joke.py](../../hacks/joke.py) and [hacks/jokes.py](../../hacks/jokes.py)
side by side. The singular file handles HTTP. The plural file handles the data.
Follow `from hacks.jokes import *` to find the functions used by the
[Jokes API](jokes-api.md).

## Where does the first joke come from?

At startup, [main.py](../../main.py) calls `initJokes()` inside
`app.app_context()`. That context lets `get_jokes_file()` use
`current_app.config['DATA_FOLDER']`. The [app configuration](../../__init__.py)
places the file at `instance/data/jokes.json` by default.

If the file is missing, `initJokes()` loops over `joke_list`. It turns each
string into a dictionary with a zero-based `id`, the `joke` text, and two
counters, `haha` and `boohoo`. It distributes some initial votes at random
before writing the list. A record might look like this:

```json
{"id": 0, "joke": "Example text", "haha": 2, "boohoo": 0}
```

If the file already exists, initialization returns immediately. The Python
list is starter data, not the live collection. Editing a string in `joke_list`
and restarting the app will not replace a joke in an existing file.

## Trace two reads

Run **Count jokes** and **Read all jokes** in the [API Runner](jokes-api.md)
or send the first two requests in [hacks/joke.http](../../hacks/joke.http)
to your local server. Both handlers end up in `_read_jokes_file()`,
which takes a shared lock and uses `json.load()` to turn the file into a
Python list.

| Data function | Python result | What the HTTP handler sends |
| --- | --- | --- |
| `countJokes()` | `len(jokes)` | An object containing the count |
| `getJokes()` | The list itself | An array of objects |
| `getJoke(id)` | `jokes[id]` | One object |

The count response is smaller, but the server still reads the entire file.
If the file is missing or JSON decoding fails, the reader returns `[]`, so
a count of zero alone does not prove the file contains an empty array.

The lookup uses a **list position**, not a search for the `id` field.
The two match because of the order `initJokes()` uses. On a list of 18 jokes,
the last position is 17. The handler does not turn an out-of-range index
into a friendly not-found response.

## Follow one vote

On a local test server with at least one joke, note the first record's `haha`
value. Sign in on local Pages for the [API Runner](jokes-api.md), or use
[user_auth.http](../../api/user_auth.http) in REST Client's local environment.
Send the **like** request once, then read the list again.

1. `_UpdateLike.put(0)` passes `addJokeHaHa` to `_vote_response`, which calls it with `0`.
2. `_vote_joke(0, 'haha')` takes an exclusive file lock, reads the list and
   adds one to the first joke's `haha` counter.
3. It rewinds, writes the updated JSON and truncates any leftover bytes before
   unlocking. A jeer uses the same function with `boohoo` instead.
4. The helper returns a number, but the handler calls `getJoke(0)` again.
   That is why the response is the whole joke, not the vote count.

If `haha` started at 2, one like makes it 3. Restart the local server and read
again. Explain why it is still 3 and why `countJokes()` did not change.

Why might a read work when a vote does not? The reader opens the file with
`r`, but `_vote_joke` uses `r+`, which needs both read and write permission.
For a **503** with `storage_down` in Docker, the operator can
[give `instance/` back to the web user](../../README.md#docker-instance-ownership) without resetting the counters.

Next, compare the file reader with [the user model](../users/user-model.md).
Which part of the request would you change to read from a database instead?

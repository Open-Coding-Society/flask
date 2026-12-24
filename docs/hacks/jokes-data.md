# Jokes data: follow a joke into a JSON file
The Python functions behind the Jokes API, and why a vote survives a server restart.
- breadcrumb: true
- permalink: /flask/api/easy/jokes-data

[hacks/joke_api.py](../../hacks/joke_api.py) handles HTTP; [hacks/jokes.py](../../hacks/jokes.py)
handles the data. `from hacks.jokes import *` connects them. The
[Jokes API](jokes-api.md) lists the routes.

## Where the jokes live

At startup, [main.py](../../main.py) calls `initJokes()` inside
`app.app_context()`, so `get_jokes_file()` can read
`current_app.config['DATA_FOLDER']`. The [app configuration](../../__init__.py)
puts the file at `instance/data/jokes.json`.

If the file is missing, `initJokes()` turns each string in `joke_list` into a
record with a zero-based `id`, the `joke` text and two counters, adds some
random starting votes, and writes the list:

```json
{"id": 0, "joke": "Example text", "haha": 2, "boohoo": 0}
```

If the file exists, `initJokes()` returns at once. `joke_list` is starter
data: editing it does not change a joke already in the file.

## Reads

Every read goes through `_read_jokes_file()`: a shared lock, then
`json.load()` into a Python list. A missing file or invalid JSON reads as `[]`.

| Data function | Python result | HTTP response |
| --- | --- | --- |
| `countJokes()` | `len(jokes)` | An object with the count |
| `getJokes()` | The list | An array of objects |
| `getJoke(id)` | `jokes[id]` | One object |
| `getRandomJoke()` | `random.choice(jokes)` | One object |

The count reads the whole file even though it returns one number.
`getJoke(id)` uses the **list position**, which equals `id` only because
`initJokes()` numbers the jokes in order. An out-of-range position is not
turned into a not-found response.

## Votes

1. `_UpdateLike.put(0)` passes `addJokeHaHa` to `_vote_response`, which calls it with `0`.
2. `_vote_joke(0, 'haha')` takes an exclusive lock, reads the list and adds one
   to `haha`. A jeer does the same to `boohoo`.
3. It rewinds, writes the JSON and truncates leftover bytes before unlocking,
   so the vote is on disk and survives a restart.
4. The handler then calls `getJoke(0)`, so the response is the whole joke.

Reads open the file with `r`; votes use `r+`, which also needs write
permission. That is why reads can work while votes return **503** with
`storage_down`. In Docker, the operator can
[give `instance/` back to the web user](../../README.md#docker-instance-ownership)
without resetting the counters.

Next: compare this file reader with [the user model](../users/user-model.md),
which stores records in a database.

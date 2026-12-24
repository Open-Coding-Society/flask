# Jokes API Reference
Explore Flask endpoints, send requests, and visualize responses.
- breadcrumb: true
- permalink: /flask/api/easy/jokes-api/

Pages supplies `pythonURI` and `fetchOptions`.

**Local development**

- Flask: `python main.py`
- Pages: `make dev lessons/flask`

## Explore requests in Pages

- Select a request from the dropdown.
- Click **Run** to send it to Flask.
- Check **Status** and **Data** for the response.

GET reads data. PUT requires sign-in and updates stored votes.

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
  .then(data => console.log('Joke count:', data.count))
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
  .then(data => console.table(data))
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
  .then(data => console.log(data.joke))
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
  .then(data => console.log('Random ID:', data.id))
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
  .then(data => console.log('Likes:', data.haha))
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
  .then(data => console.log('Jeers:', data.boohoo))
  .catch(error => {
    throw new Error(`Could not jeer joke 0: ${error.message}`);
  });
```

## Draw responses in Pages

API UI automatically draws each response.

- Click **Stop** to pause automatic updates.
- Edit the JavaScript.
- Click **Play** to redraw the last response without another request.

<!-- API_UI: Draw each response on the page. | for: jokes -->
```javascript
// @request count
// {"count": 18} becomes one large figure.
const figure = document.createElement('dl');
figure.className = 'ocs__readout ocs__readout--large';
figure.innerHTML = '<div class="ocs__readout-item"><dt>Jokes</dt><dd></dd></div>';
figure.querySelector('dd').textContent = response.data.count;
outputElement.append(figure);

// @request list
// One row per joke; the bar fills with its share of 😂 votes.
const list = document.createElement('ul');
list.className = 'ocs__bar-list ocs__bar-list--scroll';
response.data.forEach(joke => {
  const row = document.createElement('li');
  row.innerHTML = `<div class="ocs__bar-row">
    <strong class="ocs__bar-name"></strong><b class="ocs__bar-value"></b>
    <progress class="ocs__progress"></progress></div>`;
  row.querySelector('strong').textContent = joke.joke;
  row.querySelector('b').textContent = `😂 ${joke.haha} · 😢 ${joke.boohoo}`;
  const bar = row.querySelector('progress');
  bar.max = joke.haha + joke.boohoo || 1;
  bar.value = joke.haha;
  bar.setAttribute('aria-label', `${joke.haha} of ${joke.haha + joke.boohoo} votes are 😂`);
  list.append(row);
});
outputElement.append(list);

// @request one
// One joke becomes a card with both counters.
const card = document.createElement('article');
card.className = 'ocs__card';
card.innerHTML = `<p></p><dl class="ocs__readout">
  <div class="ocs__readout-item"><dt>😂 Haha</dt><dd data-vote="haha"></dd></div>
  <div class="ocs__readout-item"><dt>😢 Boohoo</dt><dd data-vote="boohoo"></dd></div></dl>`;
card.querySelector('p').textContent = response.data.joke;
card.querySelector('[data-vote="haha"]').textContent = response.data.haha;
card.querySelector('[data-vote="boohoo"]').textContent = response.data.boohoo;
outputElement.append(card);

// @request random
// The same card, titled with the id the server picked.
const card = document.createElement('article');
card.className = 'ocs__card';
card.innerHTML = `<h3></h3><p></p><dl class="ocs__readout">
  <div class="ocs__readout-item"><dt>😂 Haha</dt><dd data-vote="haha"></dd></div>
  <div class="ocs__readout-item"><dt>😢 Boohoo</dt><dd data-vote="boohoo"></dd></div></dl>`;
card.querySelector('h3').textContent = `Joke ${response.data.id}`;
card.querySelector('p').textContent = response.data.joke;
card.querySelector('[data-vote="haha"]').textContent = response.data.haha;
card.querySelector('[data-vote="boohoo"]').textContent = response.data.boohoo;
outputElement.append(card);

// @request like
// A refused vote shows the server's reason; a counted vote shows the updated joke.
if (!response.ok) {
  const note = document.createElement('p');
  note.className = 'ocs__callout';
  note.textContent = `${response.status}: ${response.data?.message ?? response.statusText}`;
  outputElement.append(note);
  return;
}
const card = document.createElement('article');
card.className = 'ocs__card';
card.innerHTML = `<p></p><dl class="ocs__readout">
  <div class="ocs__readout-item"><dt>😂 Haha</dt><dd></dd></div></dl>`;
card.querySelector('p').textContent = response.data.joke;
card.querySelector('dd').textContent = response.data.haha;
outputElement.append(card);

// @request jeer
// Same as like, for the 😢 counter.
if (!response.ok) {
  const note = document.createElement('p');
  note.className = 'ocs__callout';
  note.textContent = `${response.status}: ${response.data?.message ?? response.statusText}`;
  outputElement.append(note);
  return;
}
const card = document.createElement('article');
card.className = 'ocs__card';
card.innerHTML = `<p></p><dl class="ocs__readout">
  <div class="ocs__readout-item"><dt>😢 Boohoo</dt><dd></dd></div></dl>`;
card.querySelector('p').textContent = response.data.joke;
card.querySelector('dd').textContent = response.data.boohoo;
outputElement.append(card);
```

## Trace requests in VS Code

Open [hacks/joke.http](../../hacks/joke.http) beside
[hacks/joke_api.py](../../hacks/joke_api.py), select the **local** REST Client
environment and send the same requests. Before voting, sign in with
[user_auth.http](../../api/user_auth.http) in that environment. Running
`hacks/joke_api.py` directly tests reads only; it does not start Flask.

To watch a handler, start `main.py` in the VS Code debugger, set a breakpoint
on `count = countJokes()` and send the count request.

## Read the request chain

- `return fetch(...)`: the runner waits for the returned chain. Without
  `return`, the example ends before any `.then` runs.
- A `404` is still a response. The first `.then` checks `response.ok` and
  throws; `.catch` reports that and a server that never answers.
- `response.json()` turns the body into the `data` the next `.then` receives.
- `method: 'PUT'` comes after `...fetchOptions` because the last value wins.
  The spread also copies `credentials: 'include'`, so the browser sends the
  login cookie. Never paste cookies, tokens or passwords into the editor.

## Endpoints and handlers

[main.py](../../main.py) registers `joke_api`, the `Blueprint` with
`url_prefix='/api/jokes'` in [hacks/joke_api.py](../../hacks/joke_api.py).
`api.add_resource` adds each path to that prefix; the HTTP verb picks the method.

| Request | Handler | Response |
| --- | --- | --- |
| `GET /api/jokes/count` | `_ReadCount.get()` | `{"count": countJokes()}` |
| `GET /api/jokes` | `_Read.get()` | The list from `getJokes()` |
| `GET /api/jokes/0` | `_ReadID.get(id)` | One joke from `getJoke(0)` |
| `GET /api/jokes/random` | `_ReadRandom.get()` | One joke from `getRandomJoke()` |
| `PUT /api/jokes/like/0` | `_UpdateLike.put(id)` | The joke after `haha` grows by one |
| `PUT /api/jokes/jeer/0` | `_UpdateJeer.put(id)` | The joke after `boohoo` grows by one |

`/create/<string:joke>` is registered, but `_Create.post()` contains only
`pass`: a registered route is not evidence that anything is saved.

## Status codes

[permissions.json](../../model/dataconfigs/permissions.json) keeps the reads
public. Both votes use [`@token_required()`](../../api/authorize.py).
Refusals explain themselves in `data.message` and add no vote.

| Status | Meaning |
| --- | --- |
| `200` | The read or vote succeeded |
| `401` | No usable login on this site |
| `403` | The account is inactive or restricted |
| `503` with `storage_down` | Signed in, but the server cannot write the jokes file; tell the server operator |

Next: [follow the data from Python to the JSON file](jokes-data.md).

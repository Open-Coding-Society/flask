# Flask user API: who is signed in?
Trace a request from the Flask blueprint to a user record and see why identity and directory responses differ.
- permalink: /flask/users/api/

Suppose an Admin creates a Mentor and immediately asks `GET /api/id` for a name.
The answer is the **Admin**. Creating a record did not sign in as that person.
Follow the two requests to see where Flask chooses the user.

## Find the handler

[main.py](../../main.py) registers `user_api`. In [api/user.py](../../api/user.py),
the blueprint supplies `/api`, `api.add_resource` supplies the rest of the
path, and the HTTP verb selects a method on the resource. For example,
`_ID` registered at `/id` handles `GET /api/id` in `_ID.get()`.

| Request | Handler | Successful response |
| --- | --- | --- |
| `POST /api/authenticate` | `_Security.post` | `200`, a message, a nested `user` summary and a login cookie |
| `GET /api/id` | `_ID.get` | `200`, the caller's profile as one object |
| `GET /api/user` | `_CRUD.get` | `200`, an array of accounts, or a page of results |
| `POST /api/user` | `_CRUD.post` | `200`, the new account, not a login |
| `PUT /api/user` | `_CRUD.put` | `200`, the selected account's profile |
| `DELETE /api/user` | `_CRUD.delete` | `204`, no response body |

## Follow one read

In VS Code REST Client, select **local** and use [user_auth.http](../../api/user_auth.http)
with the prompts for your own active test account. Do not put credentials or
cookies in a file. Send this request on the same host:

```http
GET {{baseUrl}}/api/id
Accept: application/json
```

1. `_Security.post()` looked up the submitted `uid` and called `is_password()`.
   Invalid credentials return `401`. On success REST Client normally remembers
   the cookie. The login summary has `user.uid`; the identity response has `uid`
   at the top level.
2. Before `_ID.get()` runs, `@token_required()` delegates to `auth_required()`
   in [api/authorize.py](../../api/authorize.py). It checks a Flask-Login session
   first, then a login token. Without usable authentication the response is `401`.
   An identified but inactive account gets `403` on this protected route.
3. The handler reads `g.current_user`, not a UID supplied by the client. It calls
   `read()`, removes the password hash and adds `is_admin`, `is_teacher` and
   `limited`. See [how the model builds that dictionary](user-model.md).

## Read a directory instead

For an account allowed to list users, `GET /api/user?page=1&per_page=5`
returns `users` and `pagination` with `page`, `per_page`, `total`, `has_next`
and `has_prev`. The page size defaults to 50 and is capped at 200. Omitting
`page` returns a bare array, even if you supply `per_page`.

Every row loses `password`. When a non-staff caller reads someone else's row,
`_without_private_fields()` also removes `email`, `sid`, `grade_data`, `ap_exam`
and `game_profile`. A Teacher can see these fields but still gets `["ro"]` on
another person's row. Only an Admin or the row's owner gets `["rw"]`.
The server checks permissions again on writes.

## Trace a write without changing a real account

Read [user_crud.http](../../api/user_crud.http) alongside `_CRUD`. The file is
a sequence of **manual checks**. Only run the full sequence locally as an Admin
with an authorized, disposable test UID. Stop if creation fails.

- **Create:** The handler checks the name and UID, derives the role from
  [account type](../../model/dataconfigs/account_types.json) and passes selected
  fields to `User.create()`. A duplicate UID returns `409`. The example Mentor
  needs a separate verification step before using protected routes.
- **Update:** For an Admin, a different `uid` selects the target account;
  a missing target returns `404`. For a non-Admin the target is always the
  caller. A different `uid` requests a change to their own identifier.
- **Delete:** The guard requires an Admin. The handler finds the account by
  `uid` and checks `deletion_blocker()` before calling `delete()`. After `204`,
  check the directory rather than trying to parse an empty body.

For an automated comparison, [verify_user_list_privacy.py](../../scripts/verify/verify_user_list_privacy.py)
checks both directory formats with a temporary database and different caller roles.

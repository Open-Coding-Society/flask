# Flask user model: from a database row to a profile
Follow the User object through creation, verification, profile changes and the dictionary returned to the API.
- permalink: /flask/users/model/

Open [model/user.py](../../model/user.py) at `class User(db.Model, UserMixin)`.
One object represents a row in `users`. The model knows how to store that row.
The [user API](user-api.md) decides which row the caller may change and which
parts of it the caller may see.

## Follow a field in both directions

Consider a profile update with `{"name": "Sample Student", "class": "CSP"}`.
For an authorized self-update, `_CRUD.put()` passes this dictionary to
`user.update(body)`. After a successful commit, `user.read()` returns `name`
as text but `class` as `["CSP"]`. Why is one value now a list?

| API field | Where to look in `User` | What to notice |
| --- | --- | --- |
| `id` | `id` | The integer primary key identifies the row. |
| `uid` | `_uid`, `uid`, `set_uid()` | The unique login name is a string, not the primary key or student ID. |
| `name` | `name` setter and `_name` | The property writes the display name to a column. |
| `class` | `update()` and `_class` | A single abbreviation becomes a list in a JSON column. |
| `sections` | `read_sections()` | Each enrollment links to a section and supplies its own year. |
| `personas` | `read_personas()` | The entries come from related records, not a column of names. |

Changing `class` does not create a section enrollment. To trace the year in a
profile, follow `user_sections_rel` to `UserSection`, not `_class`.

## When does an account exist?

1. **Construct:** `User(...)` checks the UID and calls `set_password()`.
   Constructing the object does not insert it. New plaintext passwords must
   meet the model's rule and are stored as hashes. `is_password()` checks a
   candidate against the stored hash.
2. **Insert:** `create(inputs)` adds the object to `db.session` and commits.
   An integrity error on insert rolls back that transaction and returns `None`.
   The API checks whether the UID already exists before reporting a conflict.
3. **Apply profile fields:** When inputs are present, `create()` calls `update()`
   after the insert. The update commits separately. Rolling back this second
   transaction does not undo the first commit.
4. **Verify:** `active` defaults to false. `activate()` sets it to true, records
   verification time and commits. `deactivate()` keeps the row and its data;
   `delete()` attempts to remove the row.

For example, the Mentor created in [user_crud.http](../../api/user_crud.http)
starts `inactive`. Verification changes the state to `active_verified`. Once
re-verification is due, the state becomes `active_verification_required` while
`active` is still true. `verification_state` is computed from the account and
[role settings](../../model/dataconfigs/account_types.json), not stored as a
separate column. `expired()` is a different check for time-limited roles such
as Guest.

## What leaves the model?

`read()` builds a Python dictionary from the current object, adds sections and
personas, and formats `last_verified` as an ISO string or `None`. It does not
choose the caller or send an HTTP response.

The dictionary contains the password **hash** for internal backup and restore.
Do not log it or return it directly. Compare `read()` with `_ID.get()` and
`_CRUD.get()` in [api/user.py](../../api/user.py): both remove `password`,
but only the directory must decide what one person may see about another.

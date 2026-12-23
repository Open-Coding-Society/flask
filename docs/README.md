# Flask docs

These readings live beside the code. OCS Pages publishes them under **Topics → Flask**
without a second authored copy.

1. **Hacks:** Start with [the Jokes API](hacks/jokes-api.md), then follow
   [the data into a JSON file](hacks/jokes-data.md). Reads are public; votes
   require sign-in on both localhost and the deployed site.
2. **Users:** Compare [the user API](users/user-api.md) and
   [the user model](users/user-model.md) to see where authentication and a
   database enter the picture.

## Add a reading

Put a Markdown file directly in a group folder, such as `docs/users/`. The folder
names the Topics card (`Users`). To choose a different label, start the folder's
`README.md` with `# Card name`. READMEs are not readings. A file directly under
`docs/` goes under **More lessons**. A folder containing `docs-ignore` is skipped.

Use lowercase group names with digits, hyphens or underscores and no nested
Markdown folders. Give each reading a unique filename across all groups, ignoring
case. Outside `docs/`, refer to it by filename alone so it can move between groups.

Start with a plain title, description and stable address, not YAML front matter:

```markdown
# Reading title
One sentence about what the reader will learn.
- permalink: /flask/group/reading/

## First section
```

Keep the first blank line after the list. Add `- courses: {csp: {week: 4}}`
before that line only for a scheduled reading. Keep the permalink when moving
a file and avoid addresses already used by Flask lessons in Pages.

Use relative Markdown links. Pages turns links to other readings into site links
and pins links to source files to the imported Git commit. Fix relative paths
after a move. Relative images and relative HTML `href` or `src` are not supported.

For an interactive browser example, follow the `API_RUNNER` block in
[the Jokes API](hacks/jokes-api.md). Put a `// @request METHOD id: Label` line
before each complete JavaScript example in the same fence. Return the
`fetch(...)` chain (or use `await`) so the runner waits for the response,
and rethrow in `.catch` so the runner shows the error. Use `pythonURI` and
`...fetchOptions`; the browser handles cookies and Flask decides access. Do
not include credentials. Test the vote rules with
`python scripts/verify/verify_joke_votes.py` from the Flask root.

## Check a change

With `flask` beside `pages`, run this from `pages`:

```sh
make import-repo-docs IMPORT_PROJECTS=lessons/flask
```

For a different checkout set `FLASK_DOCS_DIR` to its `docs` folder. The import
checks headers, names and links. Preview with `make dev lessons/flask`.
Pages CI reads `main` on the next Pages build; a Flask push alone does not publish.

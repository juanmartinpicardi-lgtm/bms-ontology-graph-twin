# Slash commands

What a person types in the agent chat: `/troubleshoot`, `/explain`, `/check`, `/review`, and the built-in `/help`.
A **command** is the trigger; a **skill** (`../skills/`) is the procedure behind it. Loader, selection rules and
runner: `src/projectmodel/agent/commands.py`. Design and decisions: `docs/slash-commands.md`.

One file per command, `<name>.md`, in the frontmatter style of a skill's `SKILL.md`:

| Field | Meaning |
|---|---|
| `name` | The word after `/`; must match the file name |
| `description` | One line (at most 200 characters), shown in the `/` list |
| `usage` | The argument hint, e.g. `[item]` |
| `version` | Raise it when you change the file; it supersedes edits approved on an older version |
| `metadata.projectmodel.skills` | Linked skills: their text goes to the model with the command's |
| `metadata.projectmodel.context` | What it runs on: `equipment`, `point`, `room`, `building` |
| `metadata.projectmodel.gather` | The facts rules collect first: `describe`, `chain`, `check`, `review` |
| `metadata.projectmodel.answer` | `agent`: the model explains the facts; `rules`: the facts are the answer |

The body needs a `## When to use` and an `## Instructions` section. People edit commands on Shared knowledge ›
Memory › Commands; an edit waits for a person's approval, then lives in the database (`command_versions`) until the
file's version is raised here. Check every file: `.venv/bin/python -m pytest tests/test_commands.py`.

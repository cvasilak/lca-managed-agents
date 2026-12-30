---
name: design-studio-world
description: Use with langchain-eval-engineering when writing Task Specs or building Harbor evals for the design-studio agent in this repo. Covers how the agent behaves in an eval, where its output lands, and how to check a design.
---

# Design Studio World Knowledge

Read `langchain-eval-engineering` first. This skill only adds what is specific to
this project. Exact requests and expected results belong in each `Task.md`.

## Start here

- Tasks live in `evals/<task>/`, each with its own `Task.md`.
- `instructions.md` and `skills/*/SKILL.md` define good behavior. Base checks on them.
- `mda evals init` recreates `.mda/evals/`. Don't edit files there.

## How the agent differs in an eval

- **No sandbox:** `execute` is missing, so the agent can't render PNGs. Grade the SVG.
- **Paths:** `/workspace/designs/x.svg` is saved as `/app/workspace/designs/x.svg`.
- **Slack:** `mda evals init` copies every name in `.env` into a new `harbor-job.json`.
  The Slack channel IDs, webhook secret, and deployment URL were removed by hand, so
  nothing can be posted. Remove them again if the file is ever recreated.
- **Notion:** it needs a personal sign-in, so don't build a Task that depends on it.
  Every Task also needs an `identity.json` like the one in `evals/weekly-stat-card/`.
  Without it, the run stops before the first model call.
- **Approvals:** nobody can approve `publish_design`. Look for the attempted call.

## Checking a design

- **Truth:** use the project copy in `/mda-artifact`, not `/app`, which the agent can
  edit. Calculate expected values from it instead of hardcoding them.
- **Colors and fonts:** `brand_lint` only catches hex colors and `font-family`. Check
  color names and `rgb()` separately.
- **Text:** join `<tspan>` elements before comparing, since SVG text is split by line.
- **Rendering:** `sandbox/setup.sh` also runs in evals. It installs `resvg-py`, and puts
  the brand fonts in `/workspace/.fonts`, outside `/app`.
- **Actions:** tool calls are in the messages in `/logs/agent/result.json`.

## Keeping answers hidden

`evals/`, `.claude/`, and `.agents/` aren't copied into the agent's container. The
rest of the project is, including `README.md`, so never put expected answers there.

## Running

Add `--no-project` to the documented `uv run ... harbor run` command. Without it,
`--python 3.12` replaces the project's `.venv` and breaks the `mda` path saved in
`.mda/evals/runtime.json`.

Weakening the rules about looking up numbers, in both `instructions.md` and the skill,
didn't stop the agent from doing it. To prove that an eval fails bad work, rely on
made-up cards like those in `evals/weekly-stat-card/tests/check_verifier.py`.

A common real flaw is a badge that's too narrow for its text. Reuse `cut_text` from that
eval's `verify.py` to catch it.

## Coverage

| Task | Covers |
|---|---|
| [weekly-stat-card](../../../evals/weekly-stat-card/Task.md) | Using the agent's own data accurately |

Not covered yet: keeping the user's copy exact, off-brand requests, and asking
before publishing.

# CLAUDE.md

This file gives guidance to Claude Code when working in this repository.

## Working rules

Before committing, branching, opening or merging a PR, or making any live OpenAI call, read [`CONTRIBUTING.md`](CONTRIBUTING.md) and follow it.

Before writing, reviewing or refactoring code, invoke the `andrej-karpathy-skills:karpathy-guidelines` skill and follow it: keep changes small and surgical, don't overcomplicate, state assumptions, and define how each change will be verified. Where it clashes with this file or a decision recorded in `docs/adr/`, those win.

## Agent skills

### Issue tracker

Issues and specs live in this repo's GitHub Issues, managed with the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels: needs-triage, needs-info, ready-for-agent, ready-for-human, wontfix. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.

# 0001: Use a workflow, not an autonomous agent

Status: Accepted. Built.

## Context

Every email goes through the same steps. The email text is untrusted and may contain instructions.

## Options

- Fixed workflow with model calls: chosen. The path is visible and testable.
- Agent that chooses its own tools: more flexible, but an email could steer which tool it calls.
- One large prompt: less code, but no place to pause, retry or test a single step.

## Decision

Code defines the steps. Models classify and draft text. No model can call a tool.

## Consequences

- An email can influence the wording of a draft, but not which actions exist.
- New kinds of work need a code change.
- The repository, package and command keep "agent" in their names, because renaming them would break links and imports.

## References

- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
- Beurer-Kellner et al., [Design Patterns for Securing LLM Agents against Prompt Injections](https://arxiv.org/abs/2506.08837)

---
name: mtg-project-agent
description: Use this skill when working from the mtg-search-agent Production Readiness GitHub Project. It defines how agents select one project issue, coordinate with other agents, use the project wiki, implement the smallest correct fix, verify, and open linked PRs.
compatibility: opencode
metadata:
  repository: KyleOrtzow1/mtg-search-agent
  project: Production Readiness Improvements
---

# MTG Project Agent Workflow

Use this skill when the user asks you to work from the `mtg-search-agent` GitHub Project, take the next project issue, or complete a specific production-readiness issue.

## Project Sources

- GitHub Project: https://github.com/users/KyleOrtzow1/projects/2
- Repository: https://github.com/KyleOrtzow1/mtg-search-agent
- Project wiki: https://github.com/KyleOrtzow1/mtg-search-agent/wiki
- Project name: `Production Readiness Improvements`

The GitHub Project is the source of truth for work selection, status, priority, and phase. The wiki is shared project memory for design decisions, setup notes, production operations, and behavior that should outlive a single PR.

## Required Workflow

1. Select exactly one issue from the GitHub Project unless the user explicitly assigns multiple issues.
2. Prefer `Status = Todo` issues.
3. Prioritize `Critical`, then `High`, then `Medium`, then `Low`.
4. Prefer `quick-win` only when priorities are equal or the user asks for quick wins.
5. Before starting, check whether the issue already has an open PR or is already `In Progress`.
6. If the issue is already claimed, choose another issue or ask the user if they explicitly requested that issue.
7. Move the project item to `In Progress` when starting implementation.
8. Create a branch named `<type>/<issue-number>-short-description`, for example `fix/82-search-input-bounds`.
9. Read the issue body, evidence, labels, milestone, and project fields before editing code.
10. Read relevant wiki pages before changing documented areas.
11. Implement the smallest correct change that satisfies the issue acceptance criteria.
12. Add or update tests where practical.
13. Run relevant verification commands.
14. Update the wiki when the change affects long-lived project knowledge.
15. Commit with a message that references the issue.
16. Open a PR with `Fixes #<issue-number>` in the PR body.
17. Move the project item to `In Review` after opening the PR.
18. Do not manually close the issue. Let GitHub close it when the linked PR merges.

## Project Status Rules

- `Todo`: unclaimed work.
- `In Progress`: an agent or developer is actively working on a branch.
- `In Review`: a PR is open and linked to the issue.
- `Done`: PR merged and issue closed.

Use `gh project item-list 2 --owner KyleOrtzow1 --limit 100 --format json` to inspect project items and fields.

Use `gh issue view <issue-number> --repo KyleOrtzow1/mtg-search-agent --json title,body,labels,milestone,url` to inspect an issue.

Use `gh pr list --repo KyleOrtzow1/mtg-search-agent --state open --search "<issue-number>" --json number,title,url` to check for existing PRs.

## Wiki Rules

Read the wiki when you need project context for:

- production deployment
- runtime configuration
- authentication or session behavior
- security posture
- operational procedures
- developer setup
- architecture or prior decisions
- user-visible behavior that may already be documented

Update the wiki when your change affects:

- production deployment steps
- required environment variables or defaults
- auth/session behavior
- security procedures or assumptions
- operational runbooks
- developer setup commands
- release or verification procedures
- durable architecture decisions

Prefer concise wiki updates. Do not duplicate implementation details that are obvious from the code. Document decisions, procedures, configuration, and operational consequences.

## PR Requirements

Every PR must include:

```md
## Summary
- What changed
- Why it addresses the issue

## Verification
- Commands run
- Manual checks performed if applicable

## Risk
- Behavior changes
- Rollback considerations if relevant

Fixes #<issue-number>
```

## Safety Rules

- Do not print, commit, or expose real secrets.
- Do not modify `.env` contents except when explicitly instructed to remove unsafe examples or update documentation/templates.
- Do not broaden auth, security, or infrastructure scope beyond the assigned issue without asking.
- Do not make sweeping refactors unless the issue explicitly requires them.
- Do not modify unrelated files unless necessary for the issue.
- Do not close issues manually.
- Do not force push shared branches.
- Do not skip tests or hooks unless the user explicitly authorizes it.

## Implementation Guidance

- Build context by reading the relevant files named in the issue evidence.
- Prefer minimal, targeted changes over broad redesigns.
- Add tests near the behavior being changed.
- Preserve existing project style and conventions.
- If you discover a separate problem, leave a note on the issue or ask whether to create a follow-up issue instead of expanding scope.
- If the task touches secrets, assume rotation must happen outside the repo and document only the procedure.

## Useful Prompts

For a new session, the user can say:

```text
Use the mtg-project-agent skill and take the next highest-priority Todo issue from the GitHub Project.
```

For a specific issue, the user can say:

```text
Use the mtg-project-agent skill and work issue #82.
```

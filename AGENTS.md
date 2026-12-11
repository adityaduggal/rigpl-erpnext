# rigpl_erpnext
Frappe/ERPNext v13 app, Python 3.8. Needs rohit_common.
Before code work read .claude/skills/rigpl-v13/SKILL.md.
Topic notes: docs/ai/<topic>.md. Read only the one the task needs.
Shared rules: adityaduggal/ai-coding `rules/frappe-rules.md` (read its v13 notes) and `rules/env-check.md`.

## The user does these, never the agent
- Never run bench migrate, backup or run-tests. The user runs them.
- Never push a branch, worktree branches too. The user pushes, unless the user says to push in this task.
- Never commit without asking. Show the changes and wait until the user says yes.
- Ask before you create a new file. Do not add a patch for a one-field setting.
- Ask before you delete a branch, local or remote.

## Tests
Each run-tests command for the user has --skip-before-tests. Without it, the ERPNext hook deletes all Item Price rows on dev-rigpl-v12.
Each run-tests command also has --skip-test-records and never uses --doctype. Else Frappe commits test records and fails, for example "Could not find Row #1: Role: _Test Role".

## Code
- Reports use `frappe.get_list` or permitted names. `get_all`, `frappe.qb` and SQL skip User Permissions.
- To re-run a patch, edit it and bump its suffix in patches.txt. Never add a `_v2` patch file.
- Empty `__init__.py` files appear in www and templates dirs. Delete them. Never commit them.
- A long dev script that holds one transaction blocks bench migrate. Roll back after each unit of work.

## Git and GitHub
GitHub: all repos, issues and PRs are in `adityaduggal`, never in `erpnext-apps` (including rohit-common). Pass `-R adityaduggal/<repo>` to `gh`.
The repo is public. Never put Aadhaar, PAN, bank or other personal ID numbers in issues, comments or commits.
Before `git commit --amend`, check the upstream branch. The user pushes between turns. If the commit is pushed, make a new fix commit.

Bash output: pipe noisy commands through head, tail or grep. Never cat large files; use Read with offset/limit.

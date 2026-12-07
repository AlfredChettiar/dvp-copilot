# Git workflow

The same workflow for every project. Copy this file, `.github/pull_request_template.md` and `.github/workflows/ci.yml`
into a new repository and adjust the test command.

## Branches
- `main` is always working and deployable. Nobody commits to it directly; changes arrive through pull requests.
- Work happens on a short-lived branch cut from the latest `main`, named by type:

  | Prefix | Use for | Example |
  |---|---|---|
  | `feat/` | a new feature | `feat/weekly-review` |
  | `fix/` | a bug fix | `fix/weekend-capacity` |
  | `docs/` | documentation only | `docs/setup-guide` |
  | `chore/` | tooling, dependencies, housekeeping | `chore/bump-wrangler` |
  | `ci/` | build and deploy pipelines | `ci/deploy-on-merge` |
  | `refactor/` | code changes with no behaviour change | `refactor/split-engine` |
  | `test/` | tests only | `test/load-balance-fixtures` |

- One branch, one purpose. If it grows a second purpose, split it.

## Commits
[Conventional Commits](https://www.conventionalcommits.org/): `type(optional scope): summary in the imperative`.

```
feat(trajectory): add per-metric forecast chart
fix(engine): stop day-off weeks from dividing by zero
docs: explain the scheduled-task setup
```

- Types: `feat`, `fix`, `docs`, `chore`, `ci`, `refactor`, `test`, `perf`, `style`.
- Summary under about 70 characters, no full stop. Add a body when the why is not obvious.
- One logical change per commit. Tests travel with the code they test.
- Breaking change: add `!` after the type (`feat!: ...`) and say what breaks in the body.

## Pull requests
1. `git switch main && git pull` then `git switch -c feat/short-name`.
2. Commit as you go; push with `git push -u origin feat/short-name`.
3. Open a PR into `main`. The template asks for what, why and how it was tested.
4. CI must pass (`ruff check .` and `pytest`, with CalculiX installed).
5. **Squash and merge**, using a Conventional Commit title for the squash commit, so `main` reads as one line per change.
6. Delete the branch after merging (GitHub can do this automatically: Settings, General, "Automatically delete head branches").

## Releases
- Versions follow SemVer: `MAJOR.MINOR.PATCH`. `feat` bumps MINOR, `fix` bumps PATCH, a breaking change bumps MAJOR
  (while below 1.0.0, breaking changes bump MINOR).
- To release: update `CHANGELOG.md` and the `pyproject.toml` version in a `chore: release vX.Y.Z` PR, merge it, then tag
  `main`: `git tag vX.Y.Z && git push origin vX.Y.Z`, and create a GitHub release from the tag with generated notes.

## Dependencies
`.github/dependabot.yml` opens a grouped pull request each week when packages are outdated. Review it like any
other PR: CI must pass before merging.

## Secrets
Never commit secrets. Local values live in git-ignored files (`.env`, `secrets.toml`); deployed values
live in the platform's secret store (GitHub Actions secrets). This project needs none: it uses no API key.

## Protecting main
On a public repository, or a private one on GitHub Pro, add a branch rule for `main`: require a pull request and
passing status checks. On a free private repository GitHub does not enforce this, so the rule is a habit: always
go through a PR.

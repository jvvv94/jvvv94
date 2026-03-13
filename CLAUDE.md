# CLAUDE.md

This file provides guidance to AI assistants (like Claude) working with this repository.

## Repository Overview

**jvvv94/jvvv94** is a GitHub profile README repository. GitHub treats a repository named after its owner's username as special — the `README.md` file in the root is automatically displayed on the owner's public GitHub profile page at `https://github.com/jvvv94`.

## Repository Structure

```
jvvv94/
└── README.md    # GitHub profile README (displayed on github.com/jvvv94)
```

This is a single-file, documentation-only repository. There is no source code, build system, test suite, or package management.

## File Conventions

### README.md

- Written in GitHub Flavored Markdown (GFM)
- This file is the public face of the GitHub profile — keep content concise, accurate, and professional
- Emoji use is common and acceptable in GitHub profile READMEs
- HTML comments (`<!-- ... -->`) can be used for notes that won't render on the profile page

## Development Workflow

Since there is no build or test pipeline, the workflow is straightforward:

1. Edit `README.md` directly
2. Commit with a clear message describing what was updated
3. Push to the `main` branch (or open a PR from a feature branch)

```bash
git add README.md
git commit -m "Update profile README: <describe change>"
git push origin main
```

## Branching

- **`main`** — production branch; changes here are immediately reflected on the GitHub profile
- Feature branches (e.g., `claude/...`) can be used for drafting changes before merging to `main`

## Git Configuration

Commits in this repository are configured with:
- **Author:** Claude (`noreply@anthropic.com`)
- **Signing key:** SSH key at `/home/claude/.ssh/commit_signing_key.pub`

## Content Guidelines

When editing `README.md`, follow these conventions:

- Keep the greeting line (`### Hi there`) or replace it with something equally welcoming
- Uncomment and fill in the placeholder bullet points to personalize the profile
- Common profile README sections include:
  - Current projects / what you are working on
  - Technologies and skills
  - Links to portfolio, blog, or social media
  - Contact information
- Avoid including sensitive information (emails, phone numbers, private links)
- Keep content up to date — stale information is worse than no information

## No Build, Test, or Lint Steps

This repository has no:
- Build system (no Makefile, webpack, etc.)
- Test runner (no Jest, pytest, etc.)
- Linter or formatter (no ESLint, Prettier, etc.)
- CI/CD pipeline (no GitHub Actions workflows)

There is nothing to install or run. The only artifact is the rendered Markdown on the GitHub profile page.

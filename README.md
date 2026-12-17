# Agent skills

Shared skills for Codex and Claude Code across local projects.

| Skill | What it does |
| --- | --- |
| [Full Send](full-send/SKILL.md) | Takes a change through verification, PR review and merge. |
| [Full Stop](full-stop/SKILL.md) | Prepares the PR for you to merge. Questioning the diff puts the PR back in draft. |
| [Babysit PR](babysit-pr/SKILL.md) | Monitors checks and reviews. When CodeRabbit is present, it requires a review of the latest commit and retries after rate limits. |
| [Leaving PR Comments](leaving-pr-comments/SKILL.md) | Formats comments posted on your behalf. |
| [shadcn/ui](shadcnui/SKILL.md) | Uses the project's existing UI components. |

## Set up a new machine

Clone into an empty Codex skills directory. Link each skill into Claude Code
so both tools use the same files.

```sh
git clone https://github.com/arca-sdk/agent-skills.git "$HOME/.agents/skills"
mkdir -p "$HOME/.claude/skills"
for file in "$HOME"/.agents/skills/*/SKILL.md; do
  ln -s "${file%/SKILL.md}" "$HOME/.claude/skills/"
done
```

Edit, commit and push from `~/.agents/skills`. Run the offline watcher tests
there with `python3 babysit-pr/tests/test_pr_wait.py`. The standalone watcher
uses Python 3 and an authenticated GitHub CLI.

## Credits

Full Send and Full Stop come unchanged from [Theo Browne's tstack](https://github.com/t3dotgg/tstack/tree/b4260d887cf22bd26617cdf86847138577d46414/skills).
Babysit PR and Leaving PR Comments are adapted from the same project.
See the [upstream MIT license](LICENSE.tstack).

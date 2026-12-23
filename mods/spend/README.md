# /spend

This mod shows where your Claude Code tokens go. It opens a panel with a card for each project, model, tool, skill, session and pull request review.

The dollar amounts are estimates. They use the public API prices in `resources/prices.json`. If you have a subscription, they are not your bill.

## Install

1. Run this command in the folder of this repository:

   ```bash
   mkdir -p ~/.claude/skills && cp -R mods/spend ~/.claude/skills/
   ```

2. Start Claude Code again.
3. Type `/spend`.

It must have Python 3.9 or later.

## Privacy

The mod reads the Claude Code transcripts in `~/.claude/projects`. It uses no network, and nothing leaves your computer.

It writes one cache file in the data folder that Claude Code gives to the mod. If there is no such folder, it uses `~/.cache/claude-spend`. The cache contains token counts, session titles, folder paths and file names. For a shell command, it keeps only a short label such as `git commit`.

## Prices

Anthropic can change its prices. Compare `prices.json` with the [price page](https://platform.claude.com/docs/en/about-claude/pricing), then change the `checked` date. A model that is not in the file shows tokens, but no dollar amount.

## Tests

The pipeline tests the Python scripts. It does not test the panel. Before you change `hooks/`, run `claude plugin test mods/spend`.

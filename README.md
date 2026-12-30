# Patchbay

Find open-source issues that are really free, follow your pull requests, and watch your AI assistant do both live.

![The Live screen, with cables lighting up as the AI calls GitHub](docs/live.png)

Patchbay has two parts that share the same code:

- **pr-helper**, an MCP server that gives Claude Code (or any MCP app) GitHub tools. It works in the background with no window.
- **Patchbay**, a Windows app that shows every tool call as it happens and lets you use the same tools by hand.

Both only read from GitHub. Neither one comments, pushes or opens pull requests.

## What it does

- **Finds free issues.** GitHub's own filters miss many taken issues. Patchbay also reads claim comments and searches open pull requests that mention the issue.
- **Shows project rules first.** Badges such as "AI not allowed", "No AI credit in commits", "Ask first" and "Sign-off or CLA" each quote the sentence they came from. This is pattern matching and it can miss a rule or misread one, so read the guide too.
- **Remembers searches.** Results are saved, and a repeated search skips issues you have already checked. Export them for Excel as a CSV file.
- **Tells you what your pull requests need:** failing checks, conflicts, requested changes, unanswered replies.
- **Notifies you** when a pull request is merged, closed, answered or starts failing, while the app is open or in the tray.
- **Copies a ready-made request for Claude** for any issue or pull request, with the project's rules included.
- **Shows your stats** and warns you after 10 pull requests in one day, because more can look like spam to maintainers.

![The Find issues screen with rule badges, sorting and saved results](docs/issues.png)

## Set up

You need Windows 10 or 11, Python 3.12 and the [GitHub CLI](https://cli.github.com), signed in with `gh auth login`.

```
git clone https://github.com/Slayerp1/patchbay
cd patchbay
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
build.cmd
```

Then open `Patchbay\Patchbay.exe`. Closing the window hides it to the tray; use Quit there to exit. `--background` starts it hidden.

To give the tools to Claude Code, run this in the same folder and restart Claude Code:

```
claude mcp add -s user pr-helper -- "%cd%\.venv\Scripts\python.exe" "%cd%\pr_helper.py"
```

| Tool | What it answers |
|---|---|
| `find_issues` | Which issues can I work on? |
| `check_issue` | Is this one still free? |
| `contribution_rules` | What does this project expect? |
| `my_prs` | Which of my pull requests need me? |
| `my_stats` | How many were merged, and where? |

## Your data

Everything stays on your PC: `activity.db` holds recent calls and saved results, `state.json` holds settings. The only service contacted is GitHub, through your own `gh` login.

## Tests

```
.venv\Scripts\python -m pytest
```

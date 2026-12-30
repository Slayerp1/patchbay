# Patchbay

Find open-source issues that are really free, follow your pull requests, and watch your AI assistant do both live.

![The Live screen, with cables lighting up as the AI calls GitHub](docs/live.png)

Patchbay has two parts that share the same code:

- **pr-helper**, an MCP server that gives any MCP-capable AI app GitHub tools. It works in the background with no window.
- **Patchbay**, a Windows app that shows every tool call as it happens and lets you use the same tools by hand.

Both only read from GitHub. Neither one comments, pushes or opens pull requests.

## What it does

- **Finds free issues.** GitHub's own filters miss many taken issues. Patchbay also reads claim comments and searches open pull requests that mention the issue.
- **Shows project rules first.** Badges such as "AI not allowed", "No AI credit in commits", "Ask first" and "Sign-off or CLA" each quote the sentence they came from. This is pattern matching and it can miss a rule or misread one, so read the guide too.
- **Remembers searches.** Results are saved, and a repeated search skips issues you have already checked. Export them for Excel as a CSV file.
- **Tells you what your pull requests need:** failing checks, conflicts, requested changes, unanswered replies.
- **Notifies you** when a pull request is merged, closed, answered or starts failing, while the app is open or in the tray.
- **Copies a ready-made request for your AI** for any issue or pull request, with the project's rules included.
- **Shows your stats** and warns you after 10 pull requests in one day, because more can look like spam to maintainers.

![The Find issues screen with rule badges, sorting and saved results](docs/issues.png)

## Download and use

You need Windows 10 or 11 and a GitHub account.

1. Install the [GitHub CLI](https://cli.github.com), open a terminal and run `gh auth login`.
2. Download `Patchbay-windows.zip` from the [latest release](https://github.com/Slayerp1/patchbay/releases/latest) and extract all of it.
3. Open `Patchbay.exe` in the `Patchbay` folder. Keep it next to its `_internal` folder.

The EXE is not signed, so Windows may show an "unknown publisher" warning. You can compare the file's SHA-256 with the one on the release page, or build it yourself with the steps below.

| Screen | How to use it |
|---|---|
| **Live** | Shows each call as it happens. AI calls appear once you connect your AI (below). |
| **Pull requests** | Lists your open pull requests that need something from you. |
| **Find issues** | Choose labels, a language and how many to check, then press Find issues. Results save by themselves. Export for Excel is at the bottom of the list. |
| **Stats** | Counts what was merged, and where. |

Closing the window hides it to the tray. Right-click the tray icon to quit or to turn notifications off.

## Build from source

The download is the app only. To give the tools to an AI, you need the source, Python 3.12 and the GitHub CLI.

```
git clone https://github.com/Slayerp1/patchbay
cd patchbay
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
build.cmd
```

This makes `Patchbay\Patchbay.exe`. `--background` starts it hidden.

## Connect your AI

The tools use [MCP](https://modelcontextprotocol.io), an open standard, so they work with any AI app that can start a local MCP server. Most apps take a config like this. Change the two paths to where you cloned the project:

```json
{
  "mcpServers": {
    "pr-helper": {
      "command": "C:\\path\\to\\patchbay\\.venv\\Scripts\\python.exe",
      "args": ["C:\\path\\to\\patchbay\\pr_helper.py"]
    }
  }
}
```

Some apps use a different key or file, so check your app's MCP page. Many have a command for it, for example `codex mcp add pr-helper -- <python path> <pr_helper.py path>`. Restart the app afterwards.

AI apps that only run in a browser usually cannot start a program on your PC. With those, use **Copy request for AI** in Patchbay and paste the text into the chat.

| Tool | What it answers |
|---|---|
| `find_issues` | Which issues can I work on? |
| `check_issue` | Is this one still free? |
| `contribution_rules` | What does this project expect? |
| `my_prs` | Which of my pull requests need me? |
| `my_stats` | How many were merged, and where? |

## Your data

Everything stays on your PC, in the folder that contains the `Patchbay` folder: `activity.db` holds recent calls and saved results, `state.json` holds settings. The only service contacted is GitHub, through your own `gh` login.

## Tests

```
.venv\Scripts\python -m pytest
```

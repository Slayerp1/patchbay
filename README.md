# Patchbay

One place for fixing open source: find issues that are really free, work on them with your AI, read replies, and publish the result.

![The Live screen, with cables lighting up as the AI calls GitHub](docs/live.png)

Patchbay has two parts that share the same code:

- **pr-helper**, an MCP server that gives any MCP-capable AI app GitHub tools. It works in the background with no window.
- **Patchbay**, a Windows app that shows every tool call as it happens and lets you use the same tools by hand.

**Your AI cannot send anything with these tools.** It can prepare comments and code, and they wait in Patchbay until you check them and press the button.

## What it does

- **Finds free issues.** GitHub's own filters miss many taken issues. Patchbay also reads claim comments and searches open pull requests that mention the issue.
- **Searches before you ask.** Patchbay keeps a list of the newest issues for 15 languages on your PC and starts checking when you change a filter, so results often appear at once. Each issue says "Checking" until every check has finished.
- **Leaves out projects that take no outside pull requests**, using GitHub's own setting and the wording in the contributing guide, so you do not fix something that cannot be merged.
- **Shows project rules first.** Badges such as "AI not allowed", "No AI credit in commits", "Ask first" and "Sign-off or CLA" each quote the sentence they came from. This is pattern matching and it can miss a rule or misread one, so read the guide too.
- **Collects your inbox.** Replies on your pull requests and your GitHub notifications in one list, with the full conversation and a reply box.
- **Publishes code safely.** See every changed line, then push to your fork and open the pull request with one click. It refuses files that look like passwords or keys, refuses code that changed after you reviewed it, and commits with your GitHub no-reply address.
- **Remembers searches.** Results are saved, and a repeated search skips issues you have already checked. Export them for Excel as a CSV file.
- **Tells you what your pull requests need:** failing checks, conflicts, requested changes, unanswered replies.
- **Notifies you** when a pull request is merged, closed, answered or starts failing, while the app is open or in the tray.
- **Copies a ready-made request for your AI** for any issue or pull request, with the project's rules included.
- **Shows your stats** and warns you after 10 pull requests in one day, because more can look like spam to maintainers.

![The Find issues screen with rule badges, sorting and saved results](docs/issues.png)

## Download and use

You need Windows 10 or 11 and a GitHub account.

1. Install the [GitHub CLI](https://cli.github.com), open a terminal and run `gh auth login`. To work on code you also need [Git](https://git-scm.com).
2. Download `Patchbay-windows.zip` from the [latest release](https://github.com/Slayerp1/patchbay/releases/latest) and extract all of it.
3. Open `Patchbay.exe` in the `Patchbay` folder. Keep it next to its `_internal` folder.

The EXE is not signed, so Windows may show an "unknown publisher" warning. You can compare the file's SHA-256 with the one on the release page, or build it yourself with the steps below.

| Screen | How to use it |
|---|---|
| **Live** | Shows each call as it happens. AI calls appear once you connect your AI (below). |
| **Inbox** | Read replies and notifications, and answer them. |
| **Pull requests** | Lists your open pull requests that need something from you. |
| **Find issues** | Choose labels, a language and how many to check, then press Find issues. The 15 suggested languages with the label "good first issue" or "help wanted" are the fastest. Results save by themselves. Export for Excel is at the bottom of the list. |
| **Publish** | Check, edit and send the comments and code that are waiting. Only the yellow buttons send. |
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
| `inbox`, `read_conversation` | What did people say to me? |
| `start_work` | Download the code for this issue, or for my pull request. |
| `draft_comment`, `draft_pull_request` | Prepare this for me to check and send. |

## Your data

Everything stays on your PC, in the folder that contains the `Patchbay` folder: `activity.db` holds recent calls, saved results and the issue list, `state.json` holds settings, and `work` holds downloaded projects. The only service contacted is GitHub, through your own `gh` login.

While you use the app it updates the issue list every 5 minutes and renews prepared searches. It stops 30 minutes after your last search, and stops searching ahead when fewer than 1,500 of GitHub's 5,000 hourly points are left. Prepared results are checked again after 10 minutes, and project rules after a day.

## Tests

```
.venv\Scripts\python -m pytest
```

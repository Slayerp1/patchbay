import pytest
import rules

def badges(text, agent=""):
    return [b["rule"] for b in rules.classify(text, agent)]

@pytest.mark.parametrize("text,want", [
    ("We do not accept AI-generated pull requests.", ["no-ai"]),
    ("No AI-generated code.", ["no-ai"]),
    ("Contributions written by an LLM will be closed.", ["no-ai"]),
    ("If you want to learn, don't use AI and we will help.", ["ai-rules"]),
    ("Please disclose any AI assistance.", ["ai-rules"]),
    ("Do not submit AI-generated code you have not reviewed.", ["ai-rules"]),
    ("No AI-generated media is allowed (art, images).", ["ai-rules"]),
    ("We have a policy for how LLMs are allowed to be used in contributions.", ["ai-rules"]),
    ("Commits must not contain a `Co-Authored-By: Claude` line.", ["no-ai-credit"]),
    ("No mention of AI tools in the history.", ["no-ai-credit"]),
    ("Comment on an issue before you start.", ["ask-first"]),
    ("Wait for assignment before writing code.", ["ask-first"]),
    ("Open an issue or a discussion first.", ["ask-first"]),
    ("Sign off every commit with `git commit -s`.", ["sign-off"]),
    ("You must sign our CLA.", ["sign-off"]),
    ("This is the verification layer for AI agents.", []),
    ("Search existing discussions before starting work.", []),
    ("The issue must not be assigned to another contributor.", []),
    ("A `Co-authored-by:` trailer does not satisfy this policy.", []),
    ("There is no need to ask in the comments first.", []),
    ("There is no CLA.", []),
    ("Put the task in the queue first.", []),
    ("It must be awaited before you assign the result.", []),
    ("Run the tests before you push.", []),
    ("", []),
])
def test_badges(text, want):
    assert badges(text) == want

def test_agent_files_only_give_the_credit_rule():
    assert badges("", "Ask before deleting files. Never add Co-Authored-By lines.") == ["no-ai-credit"]

@pytest.mark.parametrize("text", [  # wording from real projects
    "We are not accepting outside pull requests.",
    "We're not taking outside pull requests; please open an issue instead.",
    "Due to lack of bandwidth, we are not accepting pull requests at this time.",
    "Due to a high influx of requests, and for security reasons, we\u2019re not accepting pull requests to this repository.",
    "**Currently, CV-CUDA is not accepting outside contributions.**",
    "I'm not accepting pull requests right now; they are closed automatically.",
    "mise is not accepting pull requests from external contributors, and GitHub does not let them be created.",
    "**We do not accept pull requests to this repository.**",
    "__We cannot accept pull requests.__",
    "Nuclear does not accept code contributions.",
    "This repository does not accept pull requests (PRs).",
    "At this time, the repo is not accepting external contributions in the form of PRs.",
    "Pull requests are turned off for this repository.",
    "**Pull requests are limited to repository collaborators.",
    "This repo is not accepting external contributions, but bug reports are welcome on [Github](https://x.y).",
    "Sorry, this repo is currently not accepting contributions or pull requests.",
])
def test_projects_closed_to_outsiders(text):
    assert badges(text)[:1] == ["no-prs"]

@pytest.mark.parametrize("text", [  # these limit what may be sent; they are not closed
    "At the moment we are not accepting pull requests containing icons.",
    "Prettier is not accepting pull requests that add new formatting options.",
    "We do not accept Pull Requests for additions that do not use this template.",
    "We do not accept pull requests with merge commits.",
    "At this time, we do not accept pull requests for the playground without creating an issue.",
    "We are currently not accepting external contributions that add new features.",
    "Filament does **not** accept unsolicited pull requests for security vulnerabilities.",
    "We cannot accept pull requests until you sign.",
    "If the tests fail, we do not accept pull requests.",
    "Unsolicited pull requests are not accepted.",
    "Large pull requests are not accepted.",
    "Pull requests are not accepted without tests.",
    "Pull requests without a linked issue will be closed.",
    "Tools live in a separate repository and are not accepting outside contributions.",
    "We do not accept pull requests for translations.",
    "I do accept pull requests, but not all of them.",
    "We gladly accept pull requests.",
])
def test_projects_that_only_limit_pull_requests(text):
    assert "no-prs" not in badges(text)

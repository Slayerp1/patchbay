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

"""Escaping of already canonical display strings for GitHub-flavored Markdown."""

_MARKDOWN = str.maketrans(
    {
        # "$" prevents GitHub math rendering of repository-controlled names (D-5A-02).
        **{character: "\\" + character for character in "\\`*_{}[]()#+-.!~$"},
        "|": "&#124;",
        "<": "&lt;",
        ">": "&gt;",
        "&": "&amp;",
        ":": "&#58;",
        "@": "&#64;",
    }
)


def markdown_text(display: str) -> str:
    """Make display text literal in paragraphs, Markdown table cells and list items."""
    return display.translate(_MARKDOWN)

"""Text processing utilities."""

import re


def extract_xml_content(text: str, tag: str) -> str | None:
    """
    Extract content from XML tags.

    Args:
        text: Text containing XML tags
        tag: Tag name (without angle brackets)

    Returns:
        Content inside the XML tags, or None if not found

    Example:
        >>> extract_xml_content("<query>Hello world</query>", "query")
        'Hello world'
    """
    pattern = rf"<{tag}>(.*?)</{tag}>"
    match = re.search(pattern, text, re.DOTALL)
    return match.group(1).strip() if match else None

"""Render native ranking output using a sealed Entities context."""
from minirag.utils import list_of_list_to_csv

SOURCE_MARKER = "-----Sources-----\n```csv\n"


def render_sources(context, ranked, chunks):
    if context is None:
        return None, []
    entries = [[i, chunks[cid]["content"]] for i, cid in enumerate(ranked) if cid in chunks]
    rendered = list_of_list_to_csv([["id", "content"], *entries])
    context = context.split(SOURCE_MARKER, 1)[0] + SOURCE_MARKER + rendered + "\n```\n"
    return context, sorted(cid for cid in ranked if cid in chunks)



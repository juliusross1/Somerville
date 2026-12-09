#MenuTitle: Reload Math Preview Snippets
"""Run after adding/removing snippet .tex files. Does not change editor text."""
from mathpreview.snippets import reload_snippets

print('Math Preview snippets reloaded:', ', '.join(reload_snippets()))

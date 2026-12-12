#MenuTitle: Reload Math Preview Snippets
"""Reload snippet discovery and menus without changing open editor text."""
import importlib
from types import MethodType
from mathpreview import snippets, window

# Keep existing windows registered while loading installed code changes.
open_windows = list(snippets._windows)
importlib.reload(snippets)
importlib.reload(window)
for preview in open_windows:
    for name in ('reload_snippets', 'insert_snippet', 'example_changed'):
        setattr(preview, name, MethodType(getattr(window.PreviewWindow, name), preview))
    popup = preview.w.examples.getNSPopUpButton()
    popup.setTarget_(None)
    popup.setAction_(None)
    snippets.register_window(preview)

print('Math Preview snippets reloaded:', ', '.join(snippets.reload_snippets()))

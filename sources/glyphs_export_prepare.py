"""Initialize the MATH plug-in for a Glyphs CLI export."""

from pathlib import Path
import runpy


# Retain the returned namespace so the plug-in callback stays alive through
# export, just as when its bootstrap is run directly by the CLI.
math_bootstrap = runpy.run_path(str(
    Path.home() / 'Developer/Glyphs-MATH-Plugin/glyphs-cli-bootstrap.py'
))

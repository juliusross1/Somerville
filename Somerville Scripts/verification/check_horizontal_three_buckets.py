#MenuTitle: Check Horizontal Arrow Three Buckets
# -*- coding: utf-8 -*-
"""Report only: no font edits, saving or export."""
import importlib.util
import os
from GlyphsApp import Glyphs


def report(font):
    path=os.path.join(os.path.dirname(__file__),"..","arrows","horizontal_three_buckets.py")
    spec=importlib.util.spec_from_file_location("horizontal_three_buckets_report",path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    result=module.verify(font)
    print("Horizontal three-bucket arrows")
    for key in ("checkedLayers","checkedJoins","maxAdvanceError","maxConnectorGap"):
        print(key+":",result[key])
    print("Failures:",len(result["failures"]))
    for item in result["failures"]:
        print(item)
    return result


if __name__=="__main__":
    if Glyphs.font is None:
        raise RuntimeError("Open SomervilleMath first")
    report(Glyphs.font)

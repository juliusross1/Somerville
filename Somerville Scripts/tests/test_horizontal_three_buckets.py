"""Verify the agreed length model and its complete, isolated recipe inventory."""
import importlib.util
from pathlib import Path
import plistlib
import unittest


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("three_buckets", ROOT / "arrows/horizontal_three_buckets.py")
model = importlib.util.module_from_spec(spec)
spec.loader.exec_module(model)


class ThreeBucketTests(unittest.TestCase):
    def setUp(self):
        self.config = model.load_config()
        self.constants = plistlib.loads((ROOT / "recipes/recipe_constants.plist").read_bytes())

    def values(self, expanded):
        name = "*SemiExpanded*" if expanded else "*SemiCondensed*"
        return next(g["constants"] for g in self.constants["masterGroups"] if g["match"] == name)

    def test_inventory_has_exactly_three_buckets_and_no_excluded_arrows(self):
        from collections import Counter
        rows = self.config["arrows"]
        self.assertEqual(Counter(r["bucket"] for r in rows), {"SS":52, "SL":23, "LL":7})
        self.assertFalse(set(r["glyph"] for r in rows) & set(self.config["excluded"]))
        self.assertEqual(len(self.config["excluded"]), 12)
        for row in rows:
            self.assertEqual(sorted(row["leftClass"]+row["rightClass"]), sorted(row["bucket"]))

    def test_actual_total_at_100_and_common_length_from_130(self):
        for expanded in (False, True):
            v = self.values(expanded)
            for bucket in ("SS","SL","LL"):
                self.assertEqual(model.middle_width(bucket, 0, v), 0)
                self.assertEqual(model.expected_width(bucket,100,v),
                                 1360 if expanded and bucket=="LL" else 1200 if expanded else 1000)
                for L in (130,150,200):
                    key = "StandardArrowLength" if L==200 else "HorizontalArrowLength"+str(L)
                    self.assertEqual(model.expected_width(bucket,L,v),v[key])

    def test_no_arrow_shrinks_or_has_a_negative_middle(self):
        for expanded in (False,True):
            v=self.values(expanded)
            for bucket in ("SS","SL","LL"):
                widths=[model.expected_width(bucket,i/4,v) for i in range(801)]
                self.assertTrue(all(b>=a-1e-9 for a,b in zip(widths,widths[1:])))
                self.assertTrue(all(model.middle_width(bucket,L,v)>=0 for L in model.KNOTS))

    def test_all_individual_recipes_route_through_the_model(self):
        for row in self.config["arrows"]:
            p=ROOT / "recipes" / (row["glyph"]+"_recipe.plist")
            recipe=plistlib.loads(p.read_bytes())
            self.assertEqual(recipe["actions"][0]["function"],"buildThreeBucketHorizontalArrows")
            self.assertEqual(recipe["actions"][0]["arguments"]["glyph"],row["glyph"])
        for name in self.config["excluded"]:
            recipe=plistlib.loads((ROOT / "recipes" / (name+"_recipe.plist")).read_bytes())
            self.assertNotEqual(recipe["actions"][0].get("function"),"buildThreeBucketHorizontalArrows")

    def test_pruning_preserves_masters_and_unrelated_coordinates(self):
        master=dict(wdth=95,wght=360,opsz=1200,ARLN=200,ARHD=100,INSL=0)
        for length in model.KNOTS:
            for head in (100,200):
                coords=dict(master,ARLN=length,ARHD=head)
                self.assertEqual(model.redundant_parent_location(coords,master),
                                 (length,head)!=(200,100))
                self.assertFalse(model.redundant_parent_location(coords,master,is_master=True))
        for coords in (dict(master,ARLN=115),dict(master,ARLN=100,INSL=20),{},dict(master,ARHD=150)):
            self.assertFalse(model.redundant_parent_location(coords,master))


if __name__ == "__main__":
    unittest.main()

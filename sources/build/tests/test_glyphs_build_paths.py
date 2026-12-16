"""Portable dependency lookup without changing HOME or running a font build."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

RESOLVER = Path(__file__).resolve().parents[1] / 'glyphs_build_paths.zsh'


class GlyphsBuildPathsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.profile = Path(self.temp.name).resolve() / 'another user'
        self.profile.mkdir()
        self.app = self.profile / 'Applications/Glyphs 4.app'
        self.app.mkdir(parents=True)

    def checkout(self, relative):
        root = self.profile / relative
        bundle = root / 'MATHPlugin.glyphsPlugin'
        bundle.mkdir(parents=True)
        (root / 'glyphs-cli-bootstrap.py').touch()
        return bundle

    def resolve(self, **overrides):
        env = {k: v for k, v in os.environ.items()
               if k not in ('SOMERVILLE_GLYPHS_APP', 'SOMERVILLE_MATH_PLUGIN',
                            'SOMERVILLE_MATH_BOOTSTRAP')}
        env['SOMERVILLE_GLYPHS_APP'] = str(self.app)
        env.update(overrides)
        return subprocess.run(
            ['zsh', '-c', 'source "$1"; resolve_glyphs_build_paths "$2" || exit $?; '
             'printf "%s\\n" "$glyphs_app" "$math_plugin" "$SOMERVILLE_MATH_BOOTSTRAP"',
             'resolver-test', str(RESOLVER), str(self.profile)],
            env=env, capture_output=True, text=True,
        )

    def test_developer_checkout_for_different_username(self):
        bundle = self.checkout('Developer/Glyphs-MATH-Plugin')
        result = self.resolve()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines()[1], str(bundle))

    def test_installed_symlink_resolves_matching_bootstrap(self):
        bundle = self.checkout('somewhere/checkout')
        installed = self.profile / 'Library/Application Support/Glyphs 4/Plugins/MATHPlugin.glyphsPlugin'
        installed.parent.mkdir(parents=True)
        installed.symlink_to(bundle)
        result = self.resolve()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines()[1:],
                         [str(bundle), str(bundle.parent / 'glyphs-cli-bootstrap.py')])

    def test_bundle_without_bootstrap_does_not_mask_usable_checkout(self):
        incomplete = self.profile / 'Library/Application Support/Glyphs 4/Plugins/MATHPlugin.glyphsPlugin'
        incomplete.mkdir(parents=True)
        bundle = self.checkout('Developer/Glyphs-MATH-Plugin')
        result = self.resolve()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines()[1], str(bundle))

    def test_explicit_plugin_and_separate_bootstrap(self):
        bundle = self.profile / 'custom/plugin.glyphsPlugin'
        bundle.mkdir(parents=True)
        bootstrap = self.profile / 'custom/bootstrap.py'
        bootstrap.touch()
        result = self.resolve(SOMERVILLE_MATH_PLUGIN=str(bundle),
                              SOMERVILLE_MATH_BOOTSTRAP=str(bootstrap))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines()[1:], [str(bundle), str(bootstrap)])

    def test_invalid_explicit_plugin_fails_without_silent_fallback(self):
        self.checkout('Developer/Glyphs-MATH-Plugin')
        result = self.resolve(SOMERVILLE_MATH_PLUGIN=str(self.profile / 'missing'))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('SOMERVILLE_MATH_PLUGIN', result.stderr)


if __name__ == '__main__':
    unittest.main()

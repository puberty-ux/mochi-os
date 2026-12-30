"""Tests for the language of the apps: mochi_language and the packs that mochi-features fetches for it."""
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOTFS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rootfs")
sys.path.insert(0, os.path.join(ROOTFS, "usr/share/mochi/python"))
import mochi_features as mf  # noqa: E402
import mochi_language as lang  # noqa: E402


class LanguageTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        patch = mock.patch.object(lang, "FILE", os.path.join(self.folder.name, "config", "locale.conf"))
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(self.folder.cleanup)

    def test_choosing(self):
        self.assertEqual(lang.chosen(), "")
        lang.choose("fa_IR")
        self.assertEqual(lang.chosen(), "fa_IR")
        with open(lang.FILE, encoding="utf-8") as fh:
            self.assertIn("\nLANG=fa_IR.UTF-8\n", fh.read())
        lang.choose("ps_AF")
        self.assertEqual(lang.chosen(), "ps_AF")
        with self.assertRaises(ValueError):
            lang.choose("xx_YY; reboot")
        lang.choose("")
        self.assertEqual((lang.chosen(), os.path.exists(lang.FILE)), ("", False))
        lang.choose("")                                          # once more: nothing to do

    def test_somebody_elses_file(self):
        os.makedirs(os.path.dirname(lang.FILE))
        for text, code in (('LANG="de_DE.UTF-8"\nLC_TIME=en_DK.UTF-8\n', "de_DE"), ("LC_TIME=en_DK.UTF-8\n", ""), ("", ""), ("LANG=C.UTF-8", "C")):
            with open(lang.FILE, "w", encoding="utf-8") as fh:
                fh.write(text)
            self.assertEqual(lang.chosen(), code)

    def test_what_the_session_speaks(self):
        for env, code in (({"LANG": "fa_IR.UTF-8"}, "fa_IR"), ({"LANG": "en_US.UTF-8", "LC_ALL": "de_DE.UTF-8"}, "de_DE"), ({"LANG": "sr_RS.UTF-8@latin"}, "sr_RS"), ({}, "en_US")):
            with mock.patch.dict(os.environ, env, clear=True):
                self.assertEqual(lang.session(), code)

    def test_words(self):
        self.assertEqual(lang.words("fa_IR"), "فارسی · دری (Persian and Dari)")
        self.assertEqual(lang.words("nn_NO"), "nn_NO")
        codes = [c[0] for c in lang.CHOICES]
        self.assertEqual(len(codes), len(set(codes)))
        self.assertTrue(set(lang.HERE) <= set(codes))
        for code, own, english in lang.CHOICES:
            self.assertRegex(code, r"^[a-z]{2,3}_[A-Z]{2}$")
            self.assertTrue(own.strip() and english.strip())

    def test_only_what_the_system_has(self):
        with mock.patch.object(lang.subprocess, "run", return_value=mock.Mock(stdout="C\nC.utf8\nen_US.utf8\nfa_IR\nps_AF.utf8\nde_DE@euro\n")):
            self.assertEqual([c[0] for c in lang.installed()], ["en_US", "fa_IR", "ps_AF", "de_DE"])
        with mock.patch.object(lang.subprocess, "run", side_effect=OSError):
            self.assertEqual(lang.installed(), [])

    def test_packs(self):
        self.assertEqual([lang.pack(c) for c in ("fa_IR", "pt_BR", "pt_PT", "zh_TW", "de_DE", "en_GB", "ps_AF", "uz_UZ")],
                         ["langpacks-fa", "langpacks-pt_BR", "langpacks-pt", "langpacks-zh_TW", "langpacks-de", "", "", ""])

    def test_a_pack_is_a_feature_like_the_others(self):
        f = mf.feature("language-fa_IR")
        self.assertEqual((f["packages"], f["opens"], f["size"]), (("langpacks-fa",), (), None))
        self.assertIn("فارسی", f["name"])
        self.assertIsNone(mf.about("language-fa_IR"))
        for name in ("language-xx_YY", "language-en_US", "language-ps_AF", "language-../../etc", "language-", "langpacks-fa"):
            with self.assertRaises(mf.FeatureError):
                mf.feature(name)
        self.assertNotIn("language-fa_IR", mf.FEATURES, "More Features stays as short as it is")
        with mock.patch.object(mf, "there", side_effect=lambda packages: {"langpacks-fa"} & set(packages)):
            self.assertEqual(mf.installed(["language-fa_IR", "language-de_DE"]), {"language-fa_IR"})
            self.assertEqual(mf.packages_for("language-de_DE"), ["langpacks-de"])
            self.assertEqual(mf.packages_for("language-fa_IR", "remove"), ["langpacks-fa"])


if __name__ == "__main__":
    unittest.main()

"""Installation must not add a publisher certificate to Windows trust stores."""
from pathlib import Path
import unittest


SCRIPT = (Path(__file__).resolve().parents[1] / "installer" / "SolitairePlus.iss").read_text(encoding="utf-8")


class InstallerCertificatePolicyTests(unittest.TestCase):
    def test_installer_never_imports_certificate(self):
        self.assertNotIn("-addstore", SCRIPT.lower())
        self.assertNotIn("trustcert", SCRIPT.lower())

    def test_release_still_signs_installer(self):
        self.assertIn("SignTool=solsign", SCRIPT)
        self.assertIn("SignedUninstaller=yes", SCRIPT)

    def test_public_certificate_is_bundled_without_trusting_it(self):
        self.assertIn('Source: "{#PublisherCer}"', SCRIPT)
        self.assertNotIn("PublisherThumbprint", SCRIPT)


if __name__ == "__main__":
    unittest.main()

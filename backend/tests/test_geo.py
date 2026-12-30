import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import geo


class NetworkTagTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        (d / "tor-exits.txt").write_text("# comment\n198.51.100.7\n2001:db8::7\n")
        (d / "cloud-ranges.json").write_text(json.dumps({"AWS": ["203.0.113.0/24", "2001:db8:1::/48"],
                                                          "Narrow": ["203.0.113.128/25"]}))
        patches = [mock.patch.object(geo, "PATH", d / "city.mmdb"), mock.patch.object(geo, "ASN_PATH", d / "asn.mmdb"),
                   mock.patch.object(geo, "TOR_PATH", d / "tor-exits.txt"), mock.patch.object(geo, "CLOUD_PATH", d / "cloud-ranges.json"),
                   mock.patch.object(geo, "_stamp", None)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        geo._open()
        self.addCleanup(lambda: (setattr(geo, "_stamp", None), geo.network.cache_clear()))

    def test_tor_and_cloud_tags(self):
        self.assertTrue(geo.network("198.51.100.7")["tor"])
        self.assertTrue(geo.network("2001:db8::7")["tor"])
        self.assertEqual(geo.network("203.0.113.5")["cloud"], "AWS")
        self.assertEqual(geo.network("203.0.113.200")["cloud"], "Narrow")  # most specific range wins
        self.assertEqual(geo.network("2001:db8:1::9")["cloud"], "AWS")
        self.assertIsNone(geo.network("192.0.2.1"))
        self.assertIsNone(geo.network("not an ip"))

    def test_asn_recognises_hosting_providers(self):
        reader = mock.Mock()
        reader.get.return_value = {"autonomous_system_number": 14061, "autonomous_system_organization": "DigitalOcean, LLC"}
        with mock.patch.object(geo, "_asn_reader", reader):
            geo.network.cache_clear()
            net = geo.network("192.0.2.50")
        self.assertEqual(net, {"asn": 14061, "org": "DigitalOcean, LLC", "tor": False, "cloud": "DigitalOcean"})


if __name__ == "__main__":
    unittest.main()

import tempfile
import unittest
import re
from scripts.geosite_to_shadowrocket import host_url_regex
from pathlib import Path

from scripts.geosite_to_shadowrocket import (
    DOMAIN_DOMAIN,
    DOMAIN_FULL,
    DOMAIN_PLAIN,
    DOMAIN_REGEX,
    parse_geosite_list,
    shadowrocket_lines,
    write_rulesets,
)


def varint(value):
    chunks = []
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            chunks.append(byte | 0x80)
        else:
            chunks.append(byte)
            return bytes(chunks)


def field_varint(number, value):
    return varint((number << 3) | 0) + varint(value)


def field_bytes(number, value):
    if isinstance(value, str):
        value = value.encode("utf-8")
    return varint((number << 3) | 2) + varint(len(value)) + value


def domain(domain_type, value):
    return field_varint(1, domain_type) + field_bytes(2, value)


def geosite(code, domains):
    payload = field_bytes(1, code)
    for item in domains:
        payload += field_bytes(2, item)
    return payload


class GeositeToShadowrocketTest(unittest.TestCase):
    def test_parse_and_convert_supported_domain_types(self):
        data = field_bytes(
            1,
            geosite(
                "TEST-SET",
                [
                    domain(DOMAIN_PLAIN, "keyword"),
                    domain(DOMAIN_REGEX, "^example\\.com$"),
                    domain(DOMAIN_DOMAIN, "example.com"),
                    domain(DOMAIN_FULL, "full.example.com"),
                ],
            ),
        )

        sites = parse_geosite_list(data)

        self.assertEqual(sites[0].code, "TEST-SET")
        self.assertEqual(
            shadowrocket_lines(sites[0]),
            [
                "DOMAIN-KEYWORD,keyword",
                "URL-REGEX," + host_url_regex(r"^example\.com$"),
                "DOMAIN-SUFFIX,example.com",
                "DOMAIN,full.example.com",
            ],
        )

    def test_quoted_host_boundary(self):
        raw = host_url_regex(r"(^|\.)jiuse[0-9]{1,3}\.com$")
        self.assertEqual((raw[0], raw[-1]), ('"', '"'))
        pattern = re.compile(raw[1:-1])
        for url in ("http://jiuse1.com", "https://x.jiuse123.com:8443/test"):
            self.assertRegex(url, pattern)
        for url in ("https://notjiuse1.com", "https://jiuse1.com.evil.test",
                    "https://example.com/a.jiuse1.com", "https://jiuse1.com@evil.test",
                    "https://jiuse1234.com", "https://else.test/?x=jiuse1.com"):
            self.assertNotRegex(url, pattern)

    def test_private_and_exact(self):
        self.assertRegex("http://cudy/", host_url_regex(
            r"^[a-z]([a-z0-9-]{0,61}[a-z0-9])?$")[1:-1])
        self.assertNotRegex("https://a.example.com/", host_url_regex(
            r"^example\.com$")[1:-1])

    def test_no_path_leak(self):
        pattern = host_url_regex(r"^.+-mihayo\.akamaized\.net$")[1:-1]
        self.assertRegex("https://x-mihayo.akamaized.net", pattern)
        self.assertNotRegex("https://other.net/x-mihayo.akamaized.net", pattern)

    def test_write_rulesets_uses_lowercase_ruleset_name(self):
        data = field_bytes(
            1,
            geosite("GEOLOCATION-CN", [domain(DOMAIN_DOMAIN, "example.cn")]),
        )
        sites = parse_geosite_list(data)

        with tempfile.TemporaryDirectory() as temp_dir:
            count = write_rulesets(sites, Path(temp_dir), ".list")
            output = Path(temp_dir) / "geolocation-cn.list"

            self.assertEqual(count, 1)
            self.assertEqual(output.read_text(), "DOMAIN-SUFFIX,example.cn\n")


if __name__ == "__main__":
    unittest.main()

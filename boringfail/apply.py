#!/usr/bin/env python3
"""Patch an installed mitmproxy with the CVE-2026-114015 "boringfail" addon.

This vendors mitmproxy PR #8731 (https://github.com/mitmproxy/mitmproxy/pull/8731)
into the pinned mitmproxy base image. The two new addon modules
(boringfail.py, boringfail_cert.py) are copied in by the Dockerfile; this script
applies the three small in-tree edits the addon depends on:

  * mitmproxy/addons/__init__.py  - import and register the addon
  * mitmproxy/tools/cmdline.py    - expose the --boringfail flag
  * mitmproxy/net/tls.py          - let create_client_proxy_context serve a
                                    caller-supplied (malformed) chain + key

Each edit is anchored on text from the pinned base image and applied exactly
once; if an anchor is missing the script fails loudly, so bumping the base image
cannot silently drop the patch. It is also idempotent: if the marker string is
already present the edit is skipped.
"""

from __future__ import annotations

import sys
from pathlib import Path

MITMPROXY = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(
    "/usr/local/lib/python3.15/site-packages/mitmproxy"
)


def edit(rel: str, marker: str, old: str, new: str) -> None:
    path = MITMPROXY / rel
    text = path.read_text()
    if marker in text:
        print(f"[boringfail] {rel}: already patched, skipping")
        return
    count = text.count(old)
    if count != 1:
        raise SystemExit(
            f"[boringfail] {rel}: anchor found {count} times (expected 1); "
            f"the base image changed and the patch needs review:\n{old!r}"
        )
    path.write_text(text.replace(old, new))
    print(f"[boringfail] {rel}: patched")


# 1) addons/__init__.py: import the module.
edit(
    "addons/__init__.py",
    marker="from mitmproxy.addons import boringfail\n",
    old="from mitmproxy.addons import blocklist\n",
    new="from mitmproxy.addons import blocklist\nfrom mitmproxy.addons import boringfail\n",
)

# 2) addons/__init__.py: register the addon before TlsConfig so its
#    tls_start_client hook runs first.
edit(
    "addons/__init__.py",
    marker="boringfail.Boringfail(),",
    old="        savehar.SaveHar(),\n        tlsconfig.TlsConfig(),",
    new=(
        "        savehar.SaveHar(),\n"
        "        # Must be registered before TlsConfig so tls_start_client can provide\n"
        "        # the CVE-2026-114015 malformed-leaf chain for HTTPS hosts.\n"
        "        boringfail.Boringfail(),\n"
        "        tlsconfig.TlsConfig(),"
    ),
)

# 3) tools/cmdline.py: expose the command-line flag.
edit(
    "tools/cmdline.py",
    marker='opts.make_parser(group, "boringfail")',
    old='    opts.make_parser(group, "emudhra_old")\n',
    new='    opts.make_parser(group, "emudhra_old")\n    opts.make_parser(group, "boringfail")\n',
)

# 4) net/tls.py: import the exception the new key-loading path raises.
edit(
    "net/tls.py",
    marker="from cryptography.exceptions import UnsupportedAlgorithm",
    old="import certifi\nimport OpenSSL\n",
    new="import certifi\nimport OpenSSL\nfrom cryptography.exceptions import UnsupportedAlgorithm\n",
)

# 5) net/tls.py: make dhparams optional and accept a server chain file + key.
edit(
    "net/tls.py",
    marker="server_chain_file: Path | None = None,",
    old=(
        "    extra_chain_certs: tuple[certs.Cert, ...],\n"
        "    dhparams: certs.DHParams,\n"
        ") -> SSL.Context:"
    ),
    new=(
        "    extra_chain_certs: tuple[certs.Cert, ...],\n"
        "    dhparams: certs.DHParams | None,\n"
        "    server_chain_file: Path | None = None,\n"
        "    server_private_key: bytes | None = None,\n"
        ") -> SSL.Context:"
    ),
)

# 6) net/tls.py: load the caller-supplied chain/key when provided.
edit(
    "net/tls.py",
    marker="if server_chain_file is not None:",
    old=(
        "            raise RuntimeError(f\"Cannot load certificate chain ({chain_file}).\") from e\n"
        "\n"
        "    if alpn_select_callback is not None:"
    ),
    new=(
        "            raise RuntimeError(f\"Cannot load certificate chain ({chain_file}).\") from e\n"
        "\n"
        "    if server_chain_file is not None:\n"
        "        try:\n"
        "            # OpenSSL's chain loader accepts the corrupted validity that\n"
        "            # cryptography's X.509 parser rejects.\n"
        "            context.use_certificate_chain_file(str(server_chain_file))\n"
        "        except SSL.Error as e:\n"
        "            raise RuntimeError(\n"
        "                f\"Cannot load server certificate chain ({server_chain_file}).\"\n"
        "            ) from e\n"
        "\n"
        "    if server_private_key is not None:\n"
        "        try:\n"
        "            key = certs.load_pem_private_key(server_private_key, None)\n"
        "            context.use_privatekey(key)\n"
        "        except (ValueError, TypeError, UnsupportedAlgorithm, SSL.Error) as e:\n"
        "            raise RuntimeError(\"Cannot load server private key.\") from e\n"
        "\n"
        "    if alpn_select_callback is not None:"
    ),
)

print("[boringfail] all edits applied")

"""Container entrypoint for vendor API mock servers (M09-15)."""

from __future__ import annotations

import os

import uvicorn

from .app import VENDOR_PORTS, create_all_vendors_app, create_vendor_app


def main() -> None:
    vendor = os.environ.get("MOCK_VENDOR", "all").strip().lower()
    if vendor == "all":
        app = create_all_vendors_app()
        default_port = 18080
    else:
        app = create_vendor_app(vendor)
        default_port = VENDOR_PORTS[vendor]
    port = int(os.environ.get("MOCK_PORT") or os.environ.get("HTTP_PORT") or str(default_port))
    uvicorn.run(app, host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()

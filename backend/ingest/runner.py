"""CLI stub: choose a site adapter and novel URL or IDs. Scraping is not implemented."""

from __future__ import annotations

import argparse

from ingest.adapters.base import SiteAdapter
from ingest.adapters.example_site import ExampleSiteAdapter

ADAPTERS: dict[str, type[SiteAdapter]] = {
    ExampleSiteAdapter.key: ExampleSiteAdapter,
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="RightR ingest runner (stub)")
    parser.add_argument("--adapter", required=True, choices=sorted(ADAPTERS))
    parser.add_argument("--url", help="Novel source URL")
    parser.add_argument("--ids", nargs="*", help="Optional novel or chapter IDs")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    adapter_cls = ADAPTERS[args.adapter]
    adapter = adapter_cls()
    raise NotImplementedError(
        f"Ingest is not implemented. Adapter={adapter.key!r} url={args.url!r} ids={args.ids!r}"
    )


if __name__ == "__main__":
    raise SystemExit(main())

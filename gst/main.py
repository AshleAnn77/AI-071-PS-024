"""Command-line entry point for the GST compliance engine."""
import argparse
import sys

from gst.pipeline import GstEngine


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="gst",
        description="GST Invoicing, E-Invoice Validation and GSTR-2B ITC Reconciliation Engine",
    )
    parser.add_argument(
        "command_file",
        help="Path to the command file driving the GST workflow",
    )
    args = parser.parse_args(argv)

    engine = GstEngine()
    outputs = engine.run_command_file(args.command_file)
    if outputs:
        print("\n\n".join(outputs))
    return 0


if __name__ == "__main__":
    sys.exit(main())

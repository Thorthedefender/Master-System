"""Fixed redacted parse-error surface for manual local diagnostic commands."""
import argparse
import sys


class DiagnosticArgumentParser(argparse.ArgumentParser):
    """Never include raw argument values or invoking filesystem path in errors.

    Use with a fixed, source-declared program label and source-declared
    positional/options/help text. This does not sanitize application errors,
    logs, shell history or other commands.
    """
    def __init__(self, *, prog, **kwargs):
        super().__init__(prog=prog, **kwargs)

    def error(self, message):
        # argparse's message can contain input strings, unknown option names,
        # and arbitrary paths. Preserve only static usage and a typed error.
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: invalid_arguments\n")

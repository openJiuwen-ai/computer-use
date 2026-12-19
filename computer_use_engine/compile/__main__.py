# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Local commands accompanying the compile-app Skill."""

import argparse
import json
import sys
from functools import partial
from pathlib import Path

from computer_use.session.results import display_read_results, print_read_result
from computer_use.skills import compile_skill_directory

from .store import ExperienceLibrary
from .verification import verify
from .workspace import editable_source, locked, publish, rollback


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("skill", help="print the packaged Skill directory for installation in a host")
    path = commands.add_parser("path", help="print the stable editable Python path, seeding it on first use")
    path.add_argument("app", help="stable application identifier from computer.list_apps()")
    path.add_argument("--onto", help="acknowledge the current revision after manually merging a changed base")
    run = commands.add_parser("verify", help="execute one example and check its actual effect")
    run.add_argument("app")
    run.add_argument("method")
    run.add_argument("--args", default="{}", type=json.loads, metavar="JSON")
    run.add_argument("--check", required=True, type=Path, metavar="FILE")
    run.add_argument("--output", type=Path, metavar="FILE", help="pass observed file bytes to check as output=")
    run.add_argument("--rerun", action="store_true", help="start a new execution after reconciling a previous attempt")
    release = commands.add_parser("publish", help="activate a verified source revision")
    release.add_argument("app")
    release.add_argument("revision")
    release.add_argument("--alias", action="append", default=[], help="an installed display name for discovery")
    release.add_argument("--remove", action="append", default=[], help="confirm removal of this public method")
    restore = commands.add_parser("rollback", help="reactivate an immutable published revision")
    restore.add_argument("app")
    restore.add_argument("revision")
    args = parser.parse_args(argv)
    if args.command == "skill":
        return str(compile_skill_directory())
    library = ExperienceLibrary()
    if args.command == "path":
        with locked(library.app_directory(args.app)):
            source, _ = editable_source(library, args.app, initialize=True, onto=args.onto)
        return str(source.resolve())
    if args.command == "verify":
        result = verify(library, args.app, args.method, args.args, args.check, output=args.output, rerun=args.rerun)
    elif args.command == "publish":
        result = publish(library, args.app, args.revision, aliases=args.alias, remove=args.remove)
    else:
        result = rollback(library, args.app, args.revision)
    return json.dumps(result, ensure_ascii=False)


def cli(output=None):
    """Write the command result as one line for the calling shell or host."""
    stream = sys.stdout if output is None else output
    try:
        with display_read_results(partial(print_read_result, file=sys.stderr)):
            result = main()
        stream.write(f"{result}\n")
    except Exception as failure:  # noqa: BLE001 - CLI returns a concise diagnostic, including the recorded input state
        sys.exit("\n".join([f"{type(failure).__name__}: {failure}", *getattr(failure, "__notes__", ())]))


if __name__ == "__main__":
    cli()

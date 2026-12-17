"""Check that every published fact is the same everywhere.

facts.json is the single source of truth. The rules live in facts.json
("spread", "stale", "watch", "known_numbers"); this package only carries them
out:

    python tools/check_consistency.py

Exit code 0 when everything agrees, 1 when something does not.
"""
import argparse
import sys

from .checks import (check_builder_is_clean, check_demo_assets, check_facts_shape,
                     check_inventory_against_facts, check_inventory_internally,
                     check_online, check_site_stamp, check_spread, check_stale,
                     check_unknown_facts, check_unknown_numbers, check_watch)
from .config import FACTS, INVENTORY, load_facts, load_inventory
from .report import Issue, print_report


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true",
                        help="treat warnings as errors")
    parser.add_argument("--quiet", action="store_true",
                        help="print only the summary")
    parser.add_argument("--online", action="store_true",
                        help="also compare facts and pinned demo commits with Hugging Face")
    args = parser.parse_args(argv)

    issues = []
    if not FACTS.is_file():
        print("ERROR facts.json: file is missing", file=sys.stderr)
        return 1
    try:
        facts = load_facts()
    except ValueError as exc:
        print("ERROR facts.json: %s" % exc, file=sys.stderr)
        return 1
    inventory = {}
    if INVENTORY.is_file():
        try:
            inventory = load_inventory()
        except ValueError as exc:
            issues.append(Issue("ERROR", "dataset/dataset_inventory.json", str(exc)))
    else:
        issues.append(Issue("ERROR", "dataset/dataset_inventory.json", "file is missing"))

    check_facts_shape(facts, issues)
    if inventory:
        check_inventory_against_facts(facts, inventory, issues)
        check_inventory_internally(inventory, issues)
    check_spread(facts, issues)
    check_unknown_facts(facts, issues)
    if inventory:
        check_site_stamp(facts, inventory, issues)
    check_builder_is_clean(facts, issues)
    check_stale(facts, issues)
    check_unknown_numbers(facts, issues)
    check_watch(facts, issues)
    check_demo_assets(facts, issues)
    if args.online:
        check_online(facts, issues)

    errors, warnings = print_report(issues, quiet=args.quiet)
    if errors or (args.strict and warnings):
        print("FAIL: the published facts are not the same everywhere")
        return 1
    print("OK: facts.json, the dataset inventory and the published files agree")
    return 0

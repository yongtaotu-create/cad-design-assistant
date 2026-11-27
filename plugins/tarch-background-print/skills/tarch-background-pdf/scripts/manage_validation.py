"""Explicit local preservation of an existing verified 2020/V7 baseline."""
import argparse
from detect_environment import inventory
from print_set import select_environment
from validation import preserve_legacy


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--environment', required=True)
    parser.add_argument('--baseline-scripts', required=True)
    parser.add_argument('--runtime', required=True)
    parser.add_argument('--provenance', required=True)
    args = parser.parse_args()
    env = select_environment(inventory(), args.environment, trial=True)
    print(preserve_legacy(env, args.baseline_scripts, args.runtime, args.provenance))


if __name__ == '__main__':
    main()

"""Run a separately frozen native suite while preserving the original M4 runner.

The revision entry point itself is included in the evaluator hash manifest.
"""
import argparse,sys
from pathlib import Path
import evaluate_native_m4 as evaluation


def main():
 p=argparse.ArgumentParser(add_help=False);p.add_argument('--suite',type=Path,required=True)
 args,remaining=p.parse_known_args();evaluation.SUITE=args.suite.resolve()
 original=evaluation.evaluation_hashes
 def hashes():return {**original(),str(Path(__file__).resolve().relative_to(evaluation.ROOT)):evaluation.sha(__file__)}
 evaluation.evaluation_hashes=hashes
 sys.argv=[sys.argv[0],*remaining]
 evaluation.main()


if __name__=='__main__':main()

"""Train the finder again, on the development contracts only.

    python scripts/train_finder.py CUAD_FOLDER            # cross-validate, then write finder.npz
    python scripts/train_finder.py CUAD_FOLDER --check    # train and compare with the saved model, write nothing
    python scripts/train_finder.py CUAD_FOLDER --also "Anti-Assignment"    # how would a new question do?

The locked contracts are never read here.
"""
import argparse
import random
from pathlib import Path

import numpy as np

from renewal_desk import cuad, finder, reader
from renewal_desk.passages import passages


def cross_validate(contracts: list, questions: list[str], folds: int = 5, top: int = 3) -> dict[str, tuple[int, int]]:
    """Train on four fifths, look for the lawyers' passage in the rest, five times."""
    mixed = random.Random(1).sample(contracts, len(contracts))
    found = {q: [0, 0] for q in questions}
    for k in range(folds):
        model = finder.train([c for i, c in enumerate(mixed) if i % folds != k], questions)
        for c in mixed[k::folds]:
            cut = passages(c.text)
            for q in questions:
                if c.marks.get(q):
                    found[q][1] += 1
                    found[q][0] += any(finder.touches(h.passage, c.marks[q]) for h in model.find(cut, q, top))
    return {q: (a, b) for q, (a, b) in found.items()}


def main() -> None:
    args = argparse.ArgumentParser()
    args.add_argument("folder", type=Path)
    args.add_argument("--check", action="store_true")
    args.add_argument("--also", action="append", default=[], help="another CUAD question to try, without saving it")
    a = args.parse_args()
    development, _ = cuad.split(cuad.load(a.folder), a.folder)
    if not a.check:
        for q, (right, of) in cross_validate(development, reader.QUESTIONS + a.also).items():
            print(f"{q:32} the right passage is in the first three: {right} of {of} ({right / of:.1%})")
    if a.also:
        return
    model = finder.train(development, reader.QUESTIONS)
    if a.check:
        saved = finder.Finder.load()
        same = model.vocabulary == saved.vocabulary and np.allclose(model.weights, saved.weights, atol=0.01)
        print("The saved model comes from this code and these contracts." if same else "The saved model is different.")
        raise SystemExit(0 if same else 1)
    model.save()
    print(f"Saved {finder.MODEL.name}, {finder.MODEL.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()

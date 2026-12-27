"""Finds the few passages of a contract that could answer a question.

A linear model over words and word pairs, trained on the lawyers' marks. It is small enough to
ship in the repo, runs without a network, and can say which words made it pick a passage.
Training needs scikit-learn; using the model needs only numpy.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from renewal_desk.passages import Passage

MODEL = Path(__file__).with_name("finder.npz")
_WORD = re.compile(r"[a-z]+|\d+")


def tokens(text: str) -> list[str]:
    """Words and word pairs. Every number becomes one token, so no date or amount is learned by heart."""
    words = ["<n>" if w.isdigit() else w for w in _WORD.findall(text.lower())]
    return words + [f"{a} {b}" for a, b in zip(words, words[1:], strict=False)]


@dataclass(frozen=True)
class Hit:
    passage: Passage
    score: float  # 0 to 1


class Finder:
    def __init__(self, vocabulary: list[str], idf: np.ndarray, weights: np.ndarray, bias: np.ndarray, questions: list[str]):
        self.index = {word: i for i, word in enumerate(vocabulary)}
        self.vocabulary, self.idf, self.weights, self.bias, self.questions = vocabulary, idf, weights, bias, questions

    def _features(self, text: str) -> tuple[np.ndarray, np.ndarray]:
        counts = Counter(i for t in tokens(text) if (i := self.index.get(t)) is not None)
        if not counts:
            return np.empty(0, int), np.empty(0)
        ids = np.fromiter(counts, int, len(counts))
        values = (1 + np.log(np.fromiter(counts.values(), float, len(counts)))) * self.idf[ids]
        return ids, values / np.linalg.norm(values)

    def score(self, texts: list[str]) -> np.ndarray:
        """One row per text, one column per question."""
        out = np.empty((len(texts), len(self.questions)))
        for row, text in enumerate(texts):
            ids, values = self._features(text)
            out[row] = values @ self.weights[ids] + self.bias
        return 1 / (1 + np.exp(-out))

    def find(self, passages: list[Passage], question: str, top: int = 5) -> list[Hit]:
        return self.find_all(passages, top)[question]

    def find_all(self, passages: list[Passage], top: int = 5) -> dict[str, list[Hit]]:
        scores = self.score([p.text for p in passages])
        return {q: [Hit(passages[i], float(scores[i, j])) for i in np.argsort(-scores[:, j], kind="stable")[:top]]
                for j, q in enumerate(self.questions)}

    def why(self, text: str, question: str, top: int = 6) -> list[str]:
        """The words that spoke most strongly for this passage."""
        ids, values = self._features(text)
        parts = values * self.weights[ids, self.questions.index(question)]
        return [self.vocabulary[ids[i]] for i in np.argsort(-parts)[:top] if parts[i] > 0]

    def save(self, path: Path = MODEL) -> None:
        np.savez_compressed(path, vocabulary=json.dumps(self.vocabulary), questions=json.dumps(self.questions),
                            idf=self.idf.astype(np.float32), weights=self.weights.astype(np.float16), bias=self.bias)

    @classmethod
    def load(cls, path: Path = MODEL) -> Finder:
        with np.load(path, allow_pickle=False) as f:
            return cls(json.loads(str(f["vocabulary"])), f["idf"].astype(float), f["weights"].astype(float),
                       f["bias"], json.loads(str(f["questions"])))


def train(contracts, questions: list[str], features: int = 40_000) -> Finder:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression

    from renewal_desk.passages import passages

    texts, labels = [], []
    for contract in contracts:
        for p in passages(contract.text):
            texts.append(p.text)
            labels.append([touches(p, contract.marks.get(q, [])) for q in questions])
    y = np.array(labels)
    vectorizer = TfidfVectorizer(analyzer=tokens, min_df=3, max_features=features, sublinear_tf=True)
    x = vectorizer.fit_transform(texts)
    models = [LogisticRegression(C=20, class_weight={0: 1, 1: 8}, solver="liblinear").fit(x, y[:, j]) for j in range(len(questions))]
    return Finder(list(vectorizer.get_feature_names_out()), vectorizer.idf_,
                  np.stack([m.coef_[0] for m in models], axis=1), np.array([m.intercept_[0] for m in models]), questions)


def touches(p: Passage, marks: list[tuple[int, int]]) -> bool:
    """Does the passage share a meaningful stretch with something a lawyer marked?"""
    return any(min(p.end, e) - max(p.start, s) >= min(20, e - s) for s, e in marks)

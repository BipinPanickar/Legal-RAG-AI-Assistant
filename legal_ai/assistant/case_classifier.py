"""Small local topic classifier. Confidence estimates topic fit, never legal correctness."""

import csv
from functools import lru_cache
from threading import Lock
from .config import DATASET

LABELS = {"Criminal", "Corporate", "Family", "Civil"}
MIN_PROBABILITY = 0.50
MIN_GAP = 0.12
_lock = Lock()


def examples():
    rows = {}
    with DATASET.open(encoding="utf-8-sig", newline="") as fp:
        for row in csv.DictReader(fp):
            text = " ".join(row["text"].lower().split())
            label = row["label"].strip().capitalize()
            if not text or label not in LABELS or rows.setdefault(text, label) != label:
                raise ValueError("Invalid or contradictory training example")
    return list(rows), list(rows.values())


def make_model():
    from sklearn.calibration import CalibratedClassifierCV
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.model_selection import StratifiedKFold
    from sklearn.pipeline import make_pipeline
    from sklearn.svm import LinearSVC

    # Fit vocabulary inside every fold. No pickled estimator executes during startup.
    base = make_pipeline(
        TfidfVectorizer(
            stop_words="english",
            sublinear_tf=True,
            ngram_range=(1, 2),
            max_features=15000,
            max_df=0.95,
        ),
        LinearSVC(random_state=42),
    )
    folds = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    return CalibratedClassifierCV(base, method="sigmoid", cv=folds, ensemble=False)


@lru_cache(maxsize=1)
def fitted():
    return make_model().fit(*examples())


def estimate(model, text):
    from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS
    import re

    words = set(re.findall(r"\b\w\w+\b", text.lower())) - ENGLISH_STOP_WORDS
    vocabulary = model.calibrated_classifiers_[0].estimator.steps[0][1].vocabulary_
    if not words.intersection(vocabulary):
        return "Uncertain", None
    probabilities = model.predict_proba([text])[0]
    best, runner = probabilities.argsort()[-2:][::-1]
    prob = float(probabilities[best])
    accepted = prob >= MIN_PROBABILITY and prob - probabilities[runner] >= MIN_GAP
    return str(model.classes_[best]) if accepted else "Uncertain", round(prob, 3)


def classify_case(query):
    try:
        with _lock:
            model = fitted()
        label, confidence = estimate(model, query)
        return dict(case_type=label, confidence=confidence, method="Calibrated linear SVM")
    except (OSError, KeyError, ImportError, ValueError, RuntimeError):
        return dict(case_type="Unavailable", confidence=None, method="No classifier")


def evaluate():
    from sklearn.model_selection import StratifiedKFold

    texts, labels = examples()
    correct = accepted = 0
    folds = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    for train, test in folds.split(texts, labels):
        clf = make_model().fit([texts[i] for i in train], [labels[i] for i in train])
        for i in test:
            guess, _ = estimate(clf, texts[i])
            accepted += guess != "Uncertain"
            correct += guess == labels[i]
    print(
        f"Five-fold topic evaluation: {correct}/{len(texts)} correct, "
        f"{accepted - correct} wrong, {len(texts) - accepted} uncertain."
    )
    print("This measures routing on the project's small labelled dataset only.")

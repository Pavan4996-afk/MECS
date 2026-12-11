from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from mecs.application.ports import Embedder
from mecs.ml.classifier import RelationClassifier
from mecs.ml.dataset import generate_synthetic, load_jsonl, split_dataset
from mecs.ml.evaluation import evaluate
from mecs.ml.registry import ModelRegistry


def run_training(
    n_examples: int,
    seed: int,
    embedder: Embedder,
    registry: ModelRegistry,
    extra_jsonl: Path | None = None,
) -> tuple[str, dict[str, Any]]:
    examples = generate_synthetic(n_examples, seed)
    if extra_jsonl is not None:
        examples = examples + load_jsonl(extra_jsonl)
    train, val, test = split_dataset(examples, seed)
    classifier = RelationClassifier.train(train, embedder, seed, val=val)
    metrics = evaluate(classifier, test)
    metrics["val_macro_f1"] = classifier.chosen["val_macro_f1"]
    metrics["chosen_model"] = classifier.chosen["model"]
    metrics["chosen_params"] = classifier.chosen["params"]
    manifest = {
        "seed": seed,
        "n_examples": len(examples),
        "n_train": len(train),
        "n_test": len(test),
        "relations": classifier.relations,
    }
    version = registry.save(classifier, metrics, manifest)
    return version, metrics


def main() -> int:
    parser = argparse.ArgumentParser(description="Train the MECS relation classifier.")
    parser.add_argument("--examples", type=int, default=12000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--jsonl", type=Path, default=None)
    args = parser.parse_args()

    from mecs.config import load_settings
    from mecs.infrastructure.embeddings import SentenceTransformerEmbedder

    settings = load_settings()
    registry = ModelRegistry(settings.data_dir / "models")
    embedder = SentenceTransformerEmbedder()
    print(f"Training on {args.examples} examples (seed={args.seed})...")
    version, metrics = run_training(args.examples, args.seed, embedder, registry, args.jsonl)
    print(f"Saved model version {version}")
    print(f"chosen model = {metrics['chosen_model']}  val macro F1 = {metrics['val_macro_f1']}")
    print(f"macro F1 = {metrics['macro_f1']}  micro F1 = {metrics['micro_f1']}")
    for relation, scores in metrics["per_relation"].items():
        print(f"  {relation:<18} P={scores['precision']} R={scores['recall']} F1={scores['f1']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

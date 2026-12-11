"""Download and convert REAL public relation-extraction datasets.

This module mixes two free, public datasets into the MECS training set so the
relation classifier learns from genuine human language, not only the synthetic
forensic generator:

* **SemEval-2010 Task 8** — 8,000 train sentences, 19 semantic-relation labels.
  Source: the canonical HuggingFace repo's auto-published **parquet** files
  (plain data download — no remote code is executed).
* **Wiki80** — 56,000 sentences (50,400 train + 5,600 val), 80 Wikidata
  relations. Source: the THUNLP/OpenNRE public mirror (JSON-lines).

Both are converted to the ``{text, subject, object, relation}`` JSONL schema
that :func:`mecs.ml.dataset.load_jsonl` already reads, with their native labels
mapped onto the forensic :data:`mecs.ml.dataset.RELATIONS` schema. Labels with
no forensic analogue map to ``no_relation`` — which is correct (they become
useful hard negatives), so realistic metrics (F1 < 1.0) are the expected result.

**This module is intentionally OUT of the pytest gate.** The pure parsing/
mapping helpers are unit-tested on fixtures (``tests/test_datasets_external.py``);
the download functions hit the network and are run by hand:

    python -m mecs.ml.datasets_external --out data/external/real.jsonl

Then train with the converted file:

    python -m mecs.ml.train --examples 12000 --jsonl data/external/real.jsonl
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import requests

from mecs.ml.dataset import RelationExample

# --------------------------------------------------------------------------- #
# Sources (verified reachable 2026-06-29; plain data files, no code execution) #
# --------------------------------------------------------------------------- #
SEMEVAL_PARQUET_URLS: tuple[str, ...] = (
    "https://huggingface.co/datasets/SemEvalWorkshop/sem_eval_2010_task_8/"
    "resolve/main/data/train-00000-of-00001.parquet",
    "https://huggingface.co/datasets/SemEvalWorkshop/sem_eval_2010_task_8/"
    "resolve/main/data/test-00000-of-00001.parquet",
)
WIKI80_URLS: tuple[str, ...] = (
    "https://thunlp.oss-cn-qingdao.aliyuncs.com/opennre/benchmark/wiki80/wiki80_train.txt",
    "https://thunlp.oss-cn-qingdao.aliyuncs.com/opennre/benchmark/wiki80/wiki80_val.txt",
)

# The SemEval ``relation`` column is an integer ClassLabel; this is its name
# order, read from the parquet schema metadata (index 3 == Component-Whole(e2,e1),
# matching the canonical first training example).
SEMEVAL_LABEL_NAMES: tuple[str, ...] = (
    "Cause-Effect(e1,e2)",
    "Cause-Effect(e2,e1)",
    "Component-Whole(e1,e2)",
    "Component-Whole(e2,e1)",
    "Content-Container(e1,e2)",
    "Content-Container(e2,e1)",
    "Entity-Destination(e1,e2)",
    "Entity-Destination(e2,e1)",
    "Entity-Origin(e1,e2)",
    "Entity-Origin(e2,e1)",
    "Instrument-Agency(e1,e2)",
    "Instrument-Agency(e2,e1)",
    "Member-Collection(e1,e2)",
    "Member-Collection(e2,e1)",
    "Message-Topic(e1,e2)",
    "Message-Topic(e2,e1)",
    "Product-Producer(e1,e2)",
    "Product-Producer(e2,e1)",
    "Other",
)

# --------------------------------------------------------------------------- #
# Relation maps onto the forensic schema. Anything not listed -> no_relation.  #
# These are deliberately conservative: the forensic schema is about people,    #
# orgs, money, contact and places, so most general-language relations have no  #
# true analogue and (correctly) become no_relation / hard negatives.           #
# --------------------------------------------------------------------------- #
# SemEval is keyed on the relation *family* (direction-insensitive): a
# part/membership relation reads as "associated", a destination/containment
# relation reads as a location.
SEMEVAL_FAMILY_MAP: dict[str, str] = {
    "Entity-Destination": "located_at",
    "Content-Container": "located_at",
    "Member-Collection": "associated_with",
    "Component-Whole": "associated_with",
}

# Wiki80 keys are Wikidata property labels.
WIKI80_RELATION_MAP: dict[str, str] = {
    # employment / service in an organisation
    "employer": "employed_by",
    "military branch": "employed_by",
    # places / containment
    "headquarters location": "located_at",
    "location": "located_at",
    "located in the administrative territorial entity": "located_at",
    "located on terrain feature": "located_at",
    "located in or next to body of water": "located_at",
    "residence": "located_at",
    "work location": "located_at",
    "country": "located_at",
    "country of origin": "located_at",
    "country of citizenship": "located_at",
    # affiliation / membership / ownership / part-of / family ties
    "member of": "associated_with",
    "member of political party": "associated_with",
    "part of": "associated_with",
    "has part": "associated_with",
    "owned by": "associated_with",
    "subsidiary": "associated_with",
    "operator": "associated_with",
    "spouse": "associated_with",
    "child": "associated_with",
    "father": "associated_with",
    "mother": "associated_with",
    "sibling": "associated_with",
}

_E1 = re.compile(r"<e1>(.*?)</e1>", re.DOTALL)
_E2 = re.compile(r"<e2>(.*?)</e2>", re.DOTALL)
_TAGS = re.compile(r"</?e[12]>")


# --------------------------------------------------------------------------- #
# Pure converters (unit-tested, no network)                                   #
# --------------------------------------------------------------------------- #
def strip_semeval_tags(sentence: str) -> tuple[str, str, str]:
    """Return (clean_text, e1, e2) from a tagged SemEval sentence."""
    m1 = _E1.search(sentence)
    m2 = _E2.search(sentence)
    e1 = m1.group(1).strip() if m1 else ""
    e2 = m2.group(1).strip() if m2 else ""
    text = _TAGS.sub("", sentence).strip()
    return text, e1, e2


def map_semeval_relation(name: str) -> str:
    """Map a SemEval label (e.g. ``Member-Collection(e2,e1)``) to a forensic one."""
    family = name.split("(", 1)[0]
    return SEMEVAL_FAMILY_MAP.get(family, "no_relation")


def semeval_row_to_example(sentence: str, relation_name: str) -> RelationExample:
    text, e1, e2 = strip_semeval_tags(sentence)
    return RelationExample(text, e1, e2, map_semeval_relation(relation_name))


def map_wiki80_relation(name: str) -> str:
    """Map a Wiki80 Wikidata property label to a forensic relation."""
    return WIKI80_RELATION_MAP.get(name, "no_relation")


def wiki80_obj_to_example(obj: dict) -> RelationExample:
    text = " ".join(obj["token"])
    subject = obj["h"]["name"]
    obj_name = obj["t"]["name"]
    return RelationExample(text, subject, obj_name, map_wiki80_relation(obj["relation"]))


def write_jsonl(examples: list[RelationExample], path: Path) -> int:
    """Write examples as ``{text, subject, object, relation}`` JSON-lines."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for ex in examples:
            fh.write(
                json.dumps(
                    {
                        "text": ex.text,
                        "subject": ex.subject,
                        "object": ex.object,
                        "relation": ex.relation,
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
    return len(examples)


# --------------------------------------------------------------------------- #
# Network downloads (NOT in the gate)                                          #
# --------------------------------------------------------------------------- #
def _download(url: str, dest: Path, timeout: int = 120) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    print(f"  downloading {url}")
    with requests.get(url, stream=True, timeout=timeout) as resp:
        resp.raise_for_status()
        with dest.open("wb") as fh:
            for chunk in resp.iter_content(chunk_size=1 << 16):
                fh.write(chunk)
    return dest


def load_semeval(cache_dir: Path) -> list[RelationExample]:
    """Download + convert SemEval-2010 Task 8 (train + test parquet)."""
    import pyarrow.parquet as pq

    out: list[RelationExample] = []
    for url in SEMEVAL_PARQUET_URLS:
        dest = cache_dir / Path(url).name
        _download(url, dest)
        table = pq.read_table(dest)
        sentences = table.column("sentence").to_pylist()
        relations = table.column("relation").to_pylist()
        for sentence, rel_id in zip(sentences, relations, strict=True):
            name = SEMEVAL_LABEL_NAMES[rel_id]
            out.append(semeval_row_to_example(sentence, name))
    return out


def load_wiki80(cache_dir: Path) -> list[RelationExample]:
    """Download + convert Wiki80 (train + val JSON-lines)."""
    out: list[RelationExample] = []
    for url in WIKI80_URLS:
        dest = cache_dir / Path(url).name
        _download(url, dest)
        for line in dest.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            out.append(wiki80_obj_to_example(json.loads(line)))
    return out


def build_external_jsonl(out_path: Path, cache_dir: Path) -> int:
    """Download both datasets, convert, and write the combined JSONL."""
    print("Loading SemEval-2010 Task 8 ...")
    examples = load_semeval(cache_dir)
    print(f"  {len(examples)} SemEval examples")
    print("Loading Wiki80 ...")
    wiki = load_wiki80(cache_dir)
    print(f"  {len(wiki)} Wiki80 examples")
    examples.extend(wiki)
    n = write_jsonl(examples, out_path)
    print(f"Wrote {n} real examples -> {out_path}")
    return n


def main() -> int:
    parser = argparse.ArgumentParser(description="Download + convert real RE datasets.")
    parser.add_argument("--out", type=Path, default=Path("data/external/real.jsonl"))
    parser.add_argument("--cache", type=Path, default=Path("data/external/cache"))
    args = parser.parse_args()
    build_external_jsonl(args.out, args.cache)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

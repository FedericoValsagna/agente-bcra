"""Measures search_variables alone, without Claude: free, and fast after the first run.

For each query in retrieval_cases.json, checks whether one of the expected series
comes first (hit@1) or among the first three (hit@3), with each search mode.

    python evals/retrieval.py
    python evals/retrieval.py --model sentence-transformers/paraphrase-multilingual-mpnet-base-v2
    python evals/retrieval.py --scores "ajuste de alquileres"   # similarity of every series
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from agente_bcra.bcra import BcraClient
from agente_bcra.search import MODES, CatalogSearch, FastEmbedEmbedder, VectorCache

ROOT = Path(__file__).resolve().parent.parent
CASES = ROOT / "evals" / "retrieval_cases.json"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", help="fastembed model name (default: the one search.py uses)")
    parser.add_argument("--scores", metavar="QUERY", help="print every series' similarity")
    args = parser.parse_args()

    catalog = BcraClient(ROOT / "fixtures").catalog
    embedder, cache = FastEmbedEmbedder(args.model), VectorCache()
    print(f"Embeddings model: {embedder.model}\n")

    if args.scores:
        search = CatalogSearch(catalog, "semantic", embedder, cache)
        for score, variable in search.similarities(args.scores):
            print(f"{score:.3f}  {variable.id:>5}  {variable.description}")
        return

    cases = json.loads(CASES.read_text(encoding="utf-8"))
    rows = {mode: [] for mode in MODES}
    for mode in MODES:
        search = CatalogSearch(catalog, mode, None if mode == "keyword" else embedder, cache)
        for case in cases:
            ids = [v.id for v in search.search(case["query"], limit=3)]
            rows[mode].append((ids[:1], ids, case))

    width = max(len(c["query"]) for c in cases)
    print(f"{'query':<{width}}  " + "  ".join(f"{m:>16}" for m in MODES))
    for i, case in enumerate(cases):
        cells = []
        for mode in MODES:
            _, top3, _ = rows[mode][i]
            mark = _mark(top3, case["expect"])
            cells.append(f"{mark} {','.join(map(str, top3)) or '-':>14}")
        print(f"{case['query']:<{width}}  " + "  ".join(cells))

    print()
    for mode in MODES:
        hit1 = sum(_hit(top1, c["expect"]) for top1, _, c in rows[mode])
        hit3 = sum(_hit(top3, c["expect"]) for _, top3, c in rows[mode])
        print(f"{mode:>8}: hit@1 {hit1}/{len(cases)}   hit@3 {hit3}/{len(cases)}")


def _hit(ids: list[int], expected: list[int]) -> bool:
    return any(i in expected for i in ids)


def _mark(top3: list[int], expected: list[int]) -> str:
    if top3[:1] and top3[0] in expected:
        return "1"
    return "3" if _hit(top3, expected) else "x"


if __name__ == "__main__":
    main()

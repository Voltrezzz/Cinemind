"""Measure exact-neighbor recall and latency for the actual exported sparse vectors."""
import argparse
import json
import random
from pathlib import Path
from statistics import mean, median
from time import perf_counter

from cinemind.ann import SparseLSH, top_k


def percentile(values, p):
    return sorted(values)[min(len(values)-1, int((len(values)-1)*p))]


def benchmark(data, queries=100, k=10):
    vectors = {int(mid): vector for mid, vector in data["vectors"].items()}
    votes = {m["id"]: m["vote_count"] for m in data["movies"]}
    if set(vectors) != set(votes) or len(vectors) < 2 or queries < 1 or k < 1:
        raise ValueError("Benchmark requires a valid catalog and query budget")
    seeds = random.Random(42).sample(sorted(vectors), min(queries,len(vectors)))
    started=perf_counter(); index=SparseLSH(vectors); build_ms=(perf_counter()-started)*1000
    exact, exact_ms = {}, []
    for mid in seeds:
        started=perf_counter(); exact[mid]=top_k(vectors,mid,vectors,votes,k); exact_ms.append((perf_counter()-started)*1000)
    results=[]
    for probes in (0,1):
        recalls, durations, sizes=[] ,[], []
        for mid in seeds:
            started=perf_counter(); candidates=index.candidates(mid,probes=probes)
            rows=top_k(vectors,mid,candidates,votes,k); durations.append((perf_counter()-started)*1000)
            truth={i for i,_ in exact[mid]}
            if truth:
                recalls.append(len(truth & {i for i,_ in rows})/len(truth))
            sizes.append(len(candidates))
        results.append({"multiprobe_bits":probes,"mean_recall_at_k":mean(recalls) if recalls else None,
                        "mean_candidates":mean(sizes),"candidate_fraction":mean(sizes)/(len(vectors)-1),
                        "p50_ms":median(durations),"p95_ms":percentile(durations,.95),"evaluated_queries":len(recalls)})
    return {"method":"sparse-random-hyperplane-lsh-v1","source":data.get("source"),"movies":len(vectors),
            "queries":len(seeds),"k":k,"seed":42,"bands":index.bands,"bits":index.bits,"build_ms":build_ms,
            "exact_p50_ms":median(exact_ms),"exact_p95_ms":percentile(exact_ms,.95),"variants":results,
            "quality_evaluation":False,"production_enabled":False}


if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("catalog",type=Path);parser.add_argument("--output",type=Path)
    args=parser.parse_args(); report=benchmark(json.loads(args.catalog.read_text(encoding="utf-8")))
    print("ANN benchmark "+json.dumps(report,sort_keys=True))
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")

"""Versioned public release manifest: canonical component hashes and byte identity."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

DATASET_FILES=("movies.csv","ratings.csv","links.csv")
MODELS=("collaborative","matrix","hybrid","learning_to_rank")


def digest(raw):return sha256(raw).hexdigest()


def canonical(value):
    return digest(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode("utf-8"))


def build_manifest(catalog_raw,license_raw,commit,run_id,dataset_hashes=None):
    if not re.fullmatch(r"[0-9a-f]{40}",commit) or not re.fullmatch(r"[0-9]{1,20}",run_id):
        raise ValueError("Expected CI commit SHA and run ID")
    data=json.loads(catalog_raw)
    if data.get("source")!="tmdb" or not data.get("movies"):
        raise ValueError("Expected real TMDB release")
    ids=[m.get("id") for m in data["movies"]]
    if any(type(mid) is not int or mid<=0 for mid in ids) or len(set(ids))!=len(ids) or any(m.get("source")!="tmdb" for m in data["movies"]):
        raise ValueError("Invalid catalog identities")
    if set(data["vectors"])!={str(mid) for mid in ids}:raise ValueError("Content vector cohort mismatch")
    reference=data["collaborative"]["file_sha256"]
    origin=data["collaborative"]["source"]
    if set(reference)!=set(DATASET_FILES) or any(not isinstance(v,str) or not re.fullmatch(r"[0-9a-f]{64}",v) for v in reference.values()):
        raise ValueError("Invalid dataset fingerprint")
    if dataset_hashes is not None and reference!=dataset_hashes:raise ValueError("Dataset bytes differ from exported model fingerprints")
    models={}
    for key in MODELS:
        model=data[key]
        if model.get("source")!=origin or model.get("file_sha256")!=reference or model.get("noncommercial_only") is not True or model.get("license")!="movielens-license.txt":
            raise ValueError("Model provenance or license mismatch")
        models[key]={"method":model["method"],"sha256":canonical(model)}
    models["content"]={"method":data["method"],"sha256":canonical(data["vectors"])}
    return {"schema_version":1,"release_id":digest(catalog_raw),"source_commit":commit,"workflow_run_id":run_id,
            "catalog":{"source":"tmdb","movies":len(ids),"metadata_sha256":canonical(data["movies"]),
                       "bytes":len(catalog_raw),"sha256":digest(catalog_raw),"updated_at":data["updated_at"]},
            "dataset":{"origin":origin,"file_sha256":reference,"license_sha256":digest(license_raw),"noncommercial_only":True},
            "models":models,"integrity_method":"sha256-exact-bytes-and-canonical-json-v1","signed":False}


def verify_manifest(manifest,catalog_raw,license_raw):
    expected=build_manifest(catalog_raw,license_raw,manifest["source_commit"],manifest["workflow_run_id"])
    if expected!=manifest:raise ValueError("Release integrity manifest mismatch")
    return expected


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("action",choices=("create","verify"));parser.add_argument("--catalog",type=Path,required=True)
    parser.add_argument("--dataset",type=Path);parser.add_argument("--commit");parser.add_argument("--run-id")
    args=parser.parse_args();manifest_path=args.catalog.parent/"release-manifest.json";license_path=args.catalog.parent/"movielens-license.txt"
    raw=args.catalog.read_bytes();license_raw=license_path.read_bytes()
    try:
        if args.action=="create":
            if not args.dataset or not args.commit or not args.run_id:parser.error("create requires dataset, commit and run-id")
            hashes={name:digest((args.dataset/name).read_bytes()) for name in DATASET_FILES}
            if license_raw!=(args.dataset/"README.txt").read_bytes():raise ValueError("Published license does not match source")
            result=build_manifest(raw,license_raw,args.commit,args.run_id,hashes)
            tmp=manifest_path.with_suffix(".tmp");tmp.write_text(json.dumps(result,indent=2,sort_keys=True)+"\n",encoding="utf-8");tmp.replace(manifest_path)
        else:result=verify_manifest(json.loads(manifest_path.read_text(encoding="utf-8")),raw,license_raw)
    except (ValueError,KeyError,TypeError) as exc:parser.exit(1,f"Release manifest validation failed: {type(exc).__name__}\n")
    print("Release provenance "+json.dumps(result,sort_keys=True))


if __name__=="__main__":main()

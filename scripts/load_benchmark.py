"""Bounded HTTP load test against an isolated loopback Uvicorn instance only."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from math import ceil
from pathlib import Path
import socket
from statistics import median
import tempfile
from threading import Thread
from time import perf_counter, sleep
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler

from cinemind.catalog import Catalog
from cinemind.demo import DEMO_MOVIES
from cinemind.models import Movie


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def http_request(base, path):
    # Never follow redirects or environment proxy settings; this harness owns the server.
    try:
        with build_opener(ProxyHandler({}), NoRedirect()).open(base+path, timeout=10) as res:
            return res.status, json.load(res)
    except HTTPError as exc:
        code=exc.code;exc.close();return code,None


def workload(movies, repeats=8):
    ids=sorted(m.id for m in movies)
    if not ids or not 1 <= repeats <= 8:
        raise ValueError("Empty catalog or invalid workload budget")
    source=movies[0].source
    return [(kind,path) for i in range(repeats) for kind,path in (
        ("browse",f"/api/movies?source={source}&page_size=12&sort=popular"),
        ("detail",f"/api/movies/{ids[i%len(ids)]}"),
        ("related",f"/api/movies/{ids[i%len(ids)]}/recommendations?limit=5"),
        ("feed",f"/api/catalog/feed?source={source}&limit=12"),
        ("genres",f"/api/genres?source={source}"),
        ("browse",f"/api/movies?source={source}&sort=rating&page_size=12"),
    )]


def valid_payload(kind, payload):
    if not isinstance(payload,dict):return False
    if kind=="detail":return type(payload.get("id")) is int and isinstance(payload.get("title"),str)
    return isinstance(payload.get("items"),list)


def summarize(rows):
    durations=sorted(row[2] for row in rows)
    # Nearest-rank percentile, including the maximum for samples under 20.
    p95=durations[ceil(.95*len(durations))-1]
    return {"requests":len(rows),"successful":sum(row[1]==200 for row in rows),
            "p50_ms":round(median(durations),3),"p95_ms":round(p95,3),
            "statuses":dict(Counter(str(row[1]) for row in rows))}


def run_stage(request, routes, concurrency):
    if not routes or len(routes)>48 or concurrency not in (1,4,8):
        raise ValueError("Invalid bounded workload")
    def one(route):
        kind,path=route;started=perf_counter()
        try:
            status,payload=request(path)
            if status==200 and not valid_payload(kind,payload):status="invalid_payload"
        except (OSError,ValueError,TimeoutError):status="transport_error"
        return kind,status,(perf_counter()-started)*1000
    started=perf_counter()
    with ThreadPoolExecutor(max_workers=concurrency) as pool:rows=list(pool.map(one,routes))
    elapsed=perf_counter()-started
    return {"concurrency":concurrency,"elapsed_seconds":round(elapsed,4),
            "requests_per_second":round(len(rows)/max(elapsed,.000001),2),**summarize(rows),
            "routes":{kind:summarize([row for row in rows if row[0]==kind]) for kind in sorted({row[0] for row in rows})}}


def load_movies(path):
    if path is None:return DEMO_MOVIES
    data=json.loads(path.read_text(encoding="utf-8"))
    if data.get("source")!="tmdb" or not 1 <= len(data.get("movies",[])) <= 10000:
        raise ValueError("Expected bounded public TMDB catalog")
    movies=[]
    for row in data["movies"]:
        if row.get("source")!="tmdb" or type(row.get("id")) is not int or row["id"]<=0:raise ValueError("Invalid movie source")
        movies.append(Movie(row["id"],row["title"],row["overview"],row["release_year"],row["rating"],row["vote_count"],None,tuple(row["genres"])))
    if len({m.id for m in movies})!=len(movies):raise ValueError("Duplicate movie IDs")
    return movies


def benchmark(movies):
    import uvicorn
    from cinemind.api import create_app
    with tempfile.TemporaryDirectory() as tmp:
        db=Catalog("sqlite:///"+str(Path(tmp)/"isolated.sqlite3"));db.init();db.upsert(movies)
        sock=socket.socket();sock.bind(("127.0.0.1",0));sock.listen(128)
        base=f"http://127.0.0.1:{sock.getsockname()[1]}"
        server=uvicorn.Server(uvicorn.Config(create_app(db),log_level="warning",access_log=False))
        worker=Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True);worker.start()
        try:
            for _ in range(100):
                if server.started:break
                if not worker.is_alive():raise RuntimeError("Isolated test app failed to start")
                sleep(.05)
            else:raise RuntimeError("Isolated test app startup timed out")
            routes=workload(movies)
            # Warm one complete route mix, then use the same 48 requests per stage.
            request=lambda path:http_request(base,path)
            warm=run_stage(request,routes[:6],1)
            stages=[run_stage(request,routes,n) for n in (1,4,8)]
            return {"method":"loopback-http-closed-loop-v1","source":movies[0].source,"movies":len(movies),
                    "isolated":True,"rate_limits_enabled":True,"warmup":warm,"stages":stages,
                    "passed":all(r["successful"]==r["requests"] for r in [warm,*stages]),"production_sla":False}
        finally:
            server.should_exit=True;worker.join(10);sock.close()


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--catalog",type=Path);parser.add_argument("--output",type=Path)
    args=parser.parse_args();report=benchmark(load_movies(args.catalog));print("HTTP load benchmark "+json.dumps(report,sort_keys=True))
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    if not report["passed"]:raise SystemExit("Load benchmark had failed or invalid requests")

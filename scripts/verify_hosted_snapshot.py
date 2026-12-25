"""CI checks real published-format metadata against the hosted bootstrap path."""
import argparse
import json
from pathlib import Path
import tempfile
from cinemind.catalog import Catalog
from cinemind.hosted import decode_release,import_release
from cinemind.profiles import Profiles


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('release',type=Path);args=parser.parse_args()
    root=args.release
    snapshot=decode_release((root/'catalog.json').read_bytes(),(root/'release-manifest.json').read_bytes(),(root/'movielens-license.txt').read_bytes())
    with tempfile.TemporaryDirectory() as tmp:
        db=Catalog('sqlite:///'+str(Path(tmp)/'private.db'));db.init()
        first=import_release(db,snapshot);assert first['inserted']==len(snapshot.movies)
        profile=Profiles(db);mid=snapshot.movies[0].id;pid=profile.register('ci_fixture','fixture-password-123')['id'];profile.save(pid,mid,4.5,False,True)
        revision=db.revision_and_source('tmdb')[0];replay=import_release(db,snapshot)
        assert replay['unchanged']==len(snapshot.movies) and db.revision_and_source('tmdb')[0]==revision
        assert profile.preferences(pid)[mid]=={'rating':4.5,'watchlisted':False,'seen':True}
        print('Verified hosted snapshot '+json.dumps({'movies':len(snapshot.movies),'details':len(snapshot.details),'replay':replay,'private_preferences_preserved':True}))


if __name__=='__main__':main()

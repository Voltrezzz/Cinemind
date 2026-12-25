"""Isolated Chromium test of the real-snapshot hosted edition (two accounts)."""
import argparse
from pathlib import Path
import re
import socket
import tempfile
from threading import Thread
import time
from urllib.request import urlopen

import uvicorn
from playwright.sync_api import expect,sync_playwright
from cinemind.api import create_app
from cinemind.catalog import Catalog
from cinemind.config import Settings
from cinemind.hosted import decode_release,import_release


def register(page,url,name):
    page.goto(url);expect(page.locator('.movie-card').first).to_be_visible(timeout=20000)
    page.get_by_role('button',name='Sign in',exact=True).click()
    page.get_by_label('Username',exact=True).fill(name)
    page.get_by_label('Password',exact=True).fill('fixture-password-123')
    page.get_by_role('button',name='Create account').click()
    expect(page.get_by_role('button',name=name,exact=True)).to_be_visible()


def exercise(url):
    with sync_playwright() as playwright:
        browser=playwright.chromium.launch()
        a,b=[browser.new_context(viewport={'width':1400,'height':900}) for _ in range(2)]
        for context in (a,b):context.route('https://image.tmdb.org/**',lambda route:route.abort())
        pa,pb=a.new_page(),b.new_page()
        for p in (pa,pb):p.set_default_timeout(15000)
        register(pa,url,'hosted_alice');register(pb,url,'hosted_bob')
        pa.get_by_role('button',name='Friends',exact=True).click()
        pa.get_by_label("Friend's username").fill('hosted_bob')
        pa.get_by_role('button',name='Send request').click()
        expect(pa.get_by_text('Pending acceptance',exact=True)).to_be_visible()
        pb.get_by_role('button',name='Friends',exact=True).click()
        pb.get_by_role('button',name='Accept',exact=True).click()
        expect(pb.get_by_text('Friends',exact=True).last).to_be_visible()
        pa.get_by_role('button',name='Discover',exact=True).click()
        card=pa.locator('.movie-card').first;expect(card).to_be_visible()
        card.click();dialog=pa.get_by_role('dialog')
        dialog.get_by_role('button',name='4.5 stars',exact=True).click()
        expect(dialog.get_by_text('4.50 / 5',exact=True)).to_be_visible()
        dialog.get_by_role('button',name='Seen this film',exact=True).click()
        expect(dialog.get_by_role('button',name=re.compile('Seen this film'))).to_have_attribute('aria-pressed','true')
        dialog.get_by_label('Suggest to a friend').select_option('hosted_bob')
        dialog.get_by_role('button',name='Send suggestion').click()
        expect(dialog.get_by_text('Film suggestion sent.',exact=True)).to_be_visible()
        pb.get_by_role('button',name='Refresh',exact=True).click()
        expect(pb.get_by_text('@hosted_alice suggested',exact=True)).to_be_visible()
        expect(pb.get_by_text('@hosted_alice watched',exact=True)).to_be_visible()
        pb.get_by_text('@hosted_alice suggested',exact=True).click()
        other=pb.get_by_role('dialog');other.get_by_role('button',name='3.5 stars',exact=True).click()
        expect(other.get_by_text('4.00 / 5',exact=True)).to_be_visible()
        dialog.get_by_role('button',name='Close movie details').click()
        pa.get_by_role('button',name='Watched',exact=True).click();expect(pa.locator('.movie-card')).to_have_count(1)
        pa.get_by_role('button',name='For you',exact=True).click()
        expect(pa.get_by_role('combobox',name='Recommendation method')).to_have_value('hybrid')
        expect(pa.locator('.movie-card').first).to_be_visible()
        browser.close()
        print('Hosted browser: two separate accounts, mutual friends, watched diary, suggestions, real mean and hybrid model passed.')


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('release',type=Path);root=parser.parse_args().release
    release=decode_release((root/'catalog.json').read_bytes(),(root/'release-manifest.json').read_bytes(),(root/'movielens-license.txt').read_bytes())
    with tempfile.TemporaryDirectory() as tmp:
        db=Catalog('sqlite:///'+str(Path(tmp)/'hosted.db'));db.init();import_release(db,release)
        sock=socket.socket();sock.bind(('127.0.0.1',0));sock.listen(128);port=sock.getsockname()[1]
        server=uvicorn.Server(uvicorn.Config(create_app(db,settings=Settings(db.url,'',False),public_release=release),log_level='error',proxy_headers=False))
        thread=Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True);thread.start()
        url=f'http://127.0.0.1:{port}/'
        try:
            for _ in range(50):
                try:
                    with urlopen(url+'api/health',timeout=1) as response:
                        if response.status==200:break
                except OSError:time.sleep(.1)
            else:raise RuntimeError('Hosted fixture server did not start')
            exercise(url)
        finally:
            server.should_exit=True;thread.join(timeout=10);sock.close()


if __name__=='__main__':main()

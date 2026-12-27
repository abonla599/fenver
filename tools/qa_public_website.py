#!/usr/bin/env python3
"""Real browser QA for the static Fenver public site. No API or production server.

Run: python -m pip install playwright && python -m playwright install chromium
     python tools/qa_public_website.py --repo /path/to/fenver --out ./website-qa-report
Optionally use runner's Chrome executable with --executable /path/to/chrome.
The browser uses a temporary context; external network is blocked and recorded.
"""
from __future__ import annotations
import argparse
import json
import functools
import hashlib
import subprocess
import http.server
from pathlib import Path
import threading
import traceback
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright, expect

VIEWPORTS = [(320, 568), (390, 844), (768, 1024), (1024, 768), (1440, 900)]

class SiteHandler(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):
        path = urlparse(path).path
        aliases = {'/': '/index.html', '/changelog': '/changelog.html', '/privacy': '/privacy.html', '/probe': '/probe.html'}
        if path.startswith('/site/'):
            path = path.removeprefix('/site')
        path = aliases.get(path, path)
        return super().translate_path(path)
    def log_message(self, *_): pass


def no_overlap(page, a, b):
    if page.locator(a).count() == 0 or page.locator(b).count() == 0:
        return
    first = page.locator(a).first.bounding_box()
    second = page.locator(b).first.bounding_box()
    if first is None or second is None:
        return
    iw = min(first['x']+first['width'], second['x']+second['width'])-max(first['x'],second['x'])
    ih = min(first['y']+first['height'], second['y']+second['height'])-max(first['y'],second['y'])
    assert iw < 2 or ih < 2, f'{a} and {b} overlap {iw:.1f}×{ih:.1f}px'


def layout(page):
    result = page.evaluate("""() => {
      const d=document.documentElement, w=d.clientWidth;
      const rects=[...document.querySelectorAll('main > section, .hero, .product-intro, .demo-phone, .preview-stage')]
        .filter(el => el.getClientRects().length)
        .map(el=>{ const r=el.getBoundingClientRect(); return {selector:el.id||el.className||el.tagName,x:r.x,right:r.right,width:r.width,height:r.height}; });
      const major=rects.filter(r=>r.x<-2||r.right>w+2);
      return {viewport:w,document:d.scrollWidth,body:document.body.scrollWidth,major,
        colors:{background:getComputedStyle(document.body).backgroundColor,text:getComputedStyle(document.body).color},rects};
    }""")
    assert result['document'] <= result['viewport'] + 1, f'document has horizontal overflow: {result}'
    assert result['body'] <= result['viewport'] + 1, f'body has horizontal overflow: {result}'
    assert not result['major'], f'major elements out of viewport: {result["major"]}'
    return result


def stable(page):
    # Wait for finite CSS entry animations (not intentional infinite decoration).
    page.wait_for_function("""() => document.getAnimations().filter(a=>{const e=a.effect?.getComputedTiming();return a.playState==='running'&&e&&Number.isFinite(e.endTime)&&e.endTime<=2000}).length===0""", timeout=5000)


def inspect_home(page, out, name, demo=True, reduced=False):
    page.goto('/')
    expect(page.locator('main h1').first).to_be_visible()
    stable(page)
    initial=layout(page)
    no_overlap(page, '.hero', '.preview-stage')
    no_overlap(page, '.hero', '.demo-phone')
    no_overlap(page, '.hero', '.demo-panel')
    if reduced:
        assert page.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches")
        assert page.evaluate("document.getAnimations().filter(a=>a.playState==='running').length") == 0, "motion rendered despite reduced-motion"
    if demo:
        for selector in ('#motionToggle', '#progressBar', '.ambient-field', '#different'):
            expect(page.locator(selector)).to_have_count(0)
        assert page.evaluate("document.getAnimations().length") == 0
        assert page.evaluate("getComputedStyle(document.documentElement).scrollBehavior") == "auto"
        assert page.evaluate("""() => [...document.querySelectorAll('*')].every(el => {
            const css = getComputedStyle(el);
            return !css.backgroundImage.includes('gradient') && css.backdropFilter === 'none';
        })""")
        expect(page.locator('footer a[href="/site/privacy.html"]')).to_have_count(1)
        expect(page.locator('main a[href="/site/privacy.html"]')).to_have_count(1)
        expect(page.locator('#faq a[href="/site/privacy.html"]')).to_have_count(1)
    page.screenshot(path=str(out/f'{name}-home.png'))
    if name.startswith(('390-', '1440-')):
        page.screenshot(path=str(out/f'{name}-full.png'), full_page=True)
    menu=page.locator('#menuBtn')
    if menu.count() and menu.is_visible():
        menu.click(); expect(menu).to_have_attribute('aria-expanded','true')
        expect(page.locator('#navlinks')).to_be_visible()
        page.keyboard.press('Escape'); expect(menu).to_have_attribute('aria-expanded','false')
        expect(menu).to_be_focused()
        menu.click(); expect(menu).to_have_attribute('aria-expanded','true')
        page.locator('#navlinks a[href="#shots"]').click()
        expect(menu).to_have_attribute('aria-expanded','false')
    else:
        page.locator('#navlinks a[href="#shots"]').click()
    page.wait_for_function("location.hash === '#shots'")
    page.locator('#shots').scroll_into_view_if_needed(); stable(page)
    expect(page.locator('#shots')).to_be_visible(); layout(page)
    title = page.locator('#shots h2').first.bounding_box(); nav = page.locator('.topbar').first.bounding_box()
    assert title and nav and title['y'] + 2 >= nav['y'] + nav['height'], 'demo heading obscured by sticky nav'
    page.screenshot(path=str(out/f'{name}-demo.png'))
    if demo:
        phone=page.locator('.demo-phone'); expect(phone).to_be_visible()
        expect(phone.locator('img')).to_have_count(0)
        no_overlap(page, ".demo-top", ".demo-main")
        no_overlap(page, ".demo-main", ".demo-bottom")
        expect(page.locator('#shots img[src$=".jpg"]')).to_have_count(0)
        home=page.locator('#demoHome'); profile=page.locator('#demoProfile')
        deck=page.locator('#demoDeckToggle'); deck_list=page.locator('#demoDeckList')
        inp=page.locator('#demoInput'); clear=page.locator('#demoClear')
        expect(home).to_be_visible(); expect(profile).to_be_hidden()
        expect(deck_list).to_be_hidden(); expect(deck).to_have_attribute('aria-expanded','false')
        deck.click(); expect(deck_list).to_be_visible(); expect(deck).to_have_attribute('aria-expanded','true')
        stable(page); layout(page)
        page.screenshot(path=str(out/f'{name}-deck-expanded.png'))
        prompt=deck_list.locator('[data-demo-prompt]').first
        if not prompt.count(): prompt=page.locator('[data-demo-prompt]:visible').first
        expect(prompt).to_be_visible()
        value=prompt.get_attribute('data-demo-prompt')
        prompt.click()
        if value:
            expect(inp).to_have_value(value)
        else:
            assert inp.input_value().strip(), 'prompt did not fill demo input'
        page.screenshot(path=str(out/f'{name}-prompt-filled.png'))
        clear.click(); expect(inp).to_have_value('')
        # Test deck collapse even if prompt selection already collapsed it.
        if deck_list.is_visible(): deck.click()
        expect(deck_list).to_be_hidden(); expect(deck).to_have_attribute('aria-expanded','false')
        inp.fill('浏览器 QA 未发送草稿')
        page.locator('#demoAvatar').click(); expect(profile).to_be_visible(); expect(home).to_be_hidden()
        stable(page); layout(page)
        page.screenshot(path=str(out/f'{name}-profile.png'))
        page.locator('#demoProfileClose').click(); expect(profile).to_be_hidden(); expect(home).to_be_visible()
        expect(inp).to_have_value('浏览器 QA 未发送草稿'); clear.click(); expect(inp).to_have_value('')
        # Keyboard access to the actual interactive control, without sending data.
        deck.focus(); page.keyboard.press('Enter'); expect(deck_list).to_be_visible()
        deck.focus(); page.keyboard.press('Enter'); expect(deck_list).to_be_hidden()
    if demo:
        android = page.locator('#shell-only')
        android.scroll_into_view_if_needed()
        assert android.locator('.mobile-list li').last.evaluate("(el) => getComputedStyle(el).borderBottomWidth") == "0px"
        assert page.locator('#not-now').evaluate("(el) => getComputedStyle(el).borderTopWidth") == "0px"
        gap = page.evaluate("""() => document.querySelector('#not-now').getBoundingClientRect().top -
            document.querySelector('#shell-only').getBoundingClientRect().bottom""")
        assert gap >= 24, f'Android panel too close to following section: {gap}'
        initial['androidGap'] = gap
        android.screenshot(path=str(out/f'{name}-android.png'))
    summary=page.locator('#faq details summary').first
    expect(summary).to_be_visible(); summary.click()
    expect(summary.locator('..')).to_have_attribute('open','')
    summary.click(); assert summary.locator('..').get_attribute('open') is None
    page.evaluate('window.scrollTo(0,document.documentElement.scrollHeight)')
    expect(page.locator('#topBtn')).to_be_visible(); layout(page)
    page.screenshot(path=str(out/f'{name}-bottom.png'))
    page.locator('#topBtn').click()
    page.wait_for_function('window.scrollY < 2',timeout=5000)
    if not reduced and demo:
        page.emulate_media(reduced_motion='reduce'); stable(page)
        page.wait_for_function("() => document.getAnimations().filter(a=>a.playState==='running').length === 0", timeout=3000)
        page.emulate_media(reduced_motion='no-preference')
    return initial


def filter_archive(page):
    expect(page.locator('#logControls')).to_be_visible()
    items=page.locator('#logList article')
    count=items.count(); assert count>1, 'changelog failed to populate'
    search=page.locator('#logSearch'); kind=page.locator('#logKind')
    search.fill('__QA_nonexistent_release__')
    assert page.locator('#logList article:visible').count()==0
    assert '没有符合条件' in page.locator('#logMatches').inner_text()
    page.locator('#logClear').click(); expect(search).to_have_value(''); expect(search).to_be_focused()
    assert page.locator('#logList article:visible').count()==count
    kind.select_option('server')
    assert page.locator('#logList article[data-kind="android"]:visible').count()==0
    assert page.locator('#logList article[data-kind="server"]:visible').count()>0
    kind.select_option('android')
    assert page.locator('#logList article[data-kind="server"]:visible').count()==0
    assert page.locator('#logList article[data-kind="android"]:visible').count()>0
    page.locator('#logClear').click(); expect(kind).to_have_value('all')
    assert page.locator('#logList article:visible').count()==count
    return count


def main():
    p=argparse.ArgumentParser(); p.add_argument('--repo',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--executable');p.add_argument('--case',help='Optional single case, e.g. 320-motion');p.add_argument('--baseline',action='store_true',help='Old layout without interactive demo')
    args=p.parse_args(); valid_cases={f'{width}-{mode}' for width,_ in VIEWPORTS for mode in ('motion','reduce')}
    if args.case and args.case not in valid_cases: p.error(f'Unknown --case, choose one of {sorted(valid_cases)}')
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    site=args.repo.resolve()/'backend/app/web/site'
    assert (site/'index.html').is_file()
    def file_hashes(): return {name:hashlib.sha256((site/name).read_bytes()).hexdigest() for name in ('index.html','site.css','site.js','changelog.html','changelog.json','privacy.html')}
    source_hashes=file_hashes()
    sha=subprocess.check_output(['git','-C',str(args.repo.resolve()),'rev-parse','HEAD'],text=True).strip()
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(SiteHandler,directory=str(site)))
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    origin=f'http://127.0.0.1:{server.server_port}'
    results=[]; errors=[]
    try:
        with sync_playwright() as pw:
            launch={'headless': True, 'chromium_sandbox': True}
            if args.executable: launch['executable_path']=args.executable
            browser=pw.chromium.launch(**launch)
            for width,height in VIEWPORTS:
                for reduced in (False,True):
                    name=f'{width}-{"reduce" if reduced else "motion"}'
                    if args.case and args.case != name: continue
                    with browser.new_context(base_url=origin,viewport={'width':width,'height':height},
                                             reduced_motion='reduce' if reduced else 'no-preference') as context:
                        external=[]; failed=[]; page_errors=[]
                        def guard(route):
                            url=route.request.url
                            if url.startswith(origin+'/') or url.startswith(('data:','blob:')):route.continue_()
                            else:external.append(url);route.abort()
                        context.route('**/*',guard)
                        page=context.new_page();page.on('pageerror',lambda e:page_errors.append(str(e)))
                        page.on('response',lambda r:failed.append(f'{r.status} {r.url}') if r.status>=400 and not r.url.endswith('/favicon.ico') else None)
                        try:
                            res=inspect_home(page,out,name,demo=not args.baseline,reduced=reduced)
                            for path,slug in [('/changelog','changelog'),('/site/privacy.html','privacy')]:
                                page.goto(path);stable(page);res[slug]=layout(page)
                                if slug=='changelog': res[slug]['releaseCount']=filter_archive(page)
                                if width in (390,1440):page.screenshot(path=str(out/f'{name}-{slug}.png'))
                            if reduced:
                                assert page.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches")
                                assert page.evaluate("document.getAnimations().filter(a=>a.playState==='running').length") == 0
                            assert not external, f'Unexpected external requests: {external}'
                            assert not page_errors, f'JavaScript errors: {page_errors}'
                            assert not failed, f'Static asset errors: {failed}'
                            results.append({'case':name,'status':'pass','measurements':res})
                        except Exception as e:
                            page.screenshot(path=str(out/f'{name}-FAILED.png'))
                            errors.append({'case':name,'error':str(e),'traceback':traceback.format_exc(),'requests':external,'failed':failed,'page_errors':page_errors})
                        print(f'{name}: {"FAIL" if errors and errors[-1]["case"]==name else "PASS"}',flush=True)
            browser.close()
    finally:
        server.shutdown(); server.server_close()
        final_hashes=file_hashes()
        if source_hashes!=final_hashes: errors.append({'case':'source','error':'site files changed during run'})
        (out/'report.json').write_text(json.dumps({'commit':sha,'source_sha256':source_hashes,'final_sha256':final_hashes,'results':results,'errors':errors},ensure_ascii=False,indent=2))
    print(f'{len(results)} cases passed, {len(errors)} failed. Evidence: {out}')
    return 1 if errors else 0

if __name__=='__main__': raise SystemExit(main())

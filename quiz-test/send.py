import time, json, subprocess, sys
from playwright.sync_api import sync_playwright
D = "W:/claude-reel-push/quiz-test/"
text = open(D+"notes.txt", encoding="utf-8").read().strip() + "\n\n" + open(D+"prompt.txt", encoding="utf-8").read().strip()
open(D+"clip.txt","w",encoding="utf-8").write(text)
subprocess.run(["powershell","-NoProfile","-Command",f"Get-Content -Raw -Encoding UTF8 '{D}clip.txt' | Set-Clipboard"],check=True)
JS = r"""() => { const stop=[...document.querySelectorAll('button')].some(b=>/stop/i.test(b.getAttribute('aria-label')||''));
 const st=!!document.querySelector('[data-is-streaming="true"]'); const m=document.querySelectorAll('[data-is-streaming]');
 const l=m.length?m[m.length-1]:null; return {stop, st, text: l?l.innerText:''}; }"""
log=open(D+"send.log","w")
with sync_playwright() as p:
    b=p.chromium.connect_over_cdp("http://127.0.0.1:9333"); ctx=b.contexts[0]; pg=ctx.pages[0]
    cdp=ctx.new_cdp_session(pg); cdp.send("Emulation.setDeviceMetricsOverride",{"width":430,"height":932,"deviceScaleFactor":0,"mobile":False})
    pg.goto("https://claude.ai/new", wait_until="domcontentloaded")
    inp=pg.locator('div[contenteditable="true"]').first; inp.wait_for(timeout=60000); time.sleep(2)
    inp.click(); pg.keyboard.press("Control+V"); pg.wait_for_timeout(1500)
    got=pg.evaluate("()=>document.querySelector('div[contenteditable=\"true\"]').innerText")
    log.write("pasted chars %d of %d\n"%(len(got),len(text))); log.flush()
    if "harder round" not in got: log.write("PASTE FAILED\n"); sys.exit(1)
    pg.keyboard.press("Enter"); t0=time.time(); log.write("ENTER %s\n"%time.ctime(t0)); log.flush()
    last=None; since=None; started=False
    while time.time()-t0<900:
        pg.wait_for_timeout(500); s=pg.evaluate(JS)
        if s["stop"] or s["st"] or s["text"]: started=True
        busy=s["stop"] or s["st"]
        if started and not busy and s["text"]:
            if s["text"]==last:
                if since and time.time()-since>=3: break
            else: since=time.time()
        else: since=None
        last=s["text"]
    t_done=since or time.time()
    log.write("DONE elapsed %.2f url %s\n"%(t_done-t0, pg.url)); log.flush()
    open(D+"answer.txt","w",encoding="utf-8").write(last or "")
    pg.screenshot(path=D+"after_answer.png")
    model=pg.evaluate("()=>[...document.querySelectorAll('button')].map(b=>(b.getAttribute('aria-label')||'')).filter(s=>/model/i.test(s))")
    log.write("model %s\n"%model)
    json.dump({"elapsed":t_done-t0,"url":pg.url,"model":model},open(D+"result.json","w"))

import json, base64, time
from playwright.sync_api import sync_playwright
D="W:/claude-reel-push/quiz-test/"; R={"console":[]}
with sync_playwright() as p:
    b=p.chromium.connect_over_cdp("http://127.0.0.1:9333"); ctx=b.contexts[0]; pg=ctx.pages[0]
    cdp=ctx.new_cdp_session(pg); cdp.send("Emulation.setDeviceMetricsOverride",{"width":430,"height":932,"deviceScaleFactor":2,"mobile":False})
    pg.on("console", lambda m: R["console"].append([m.type, m.text[:200]]) if m.type in ("error","warning") else None)
    pg.on("pageerror", lambda e: R["console"].append(["pageerror", str(e)[:200]]))
    def shot(n):
        r=cdp.send("Page.captureScreenshot",{"format":"png"}); open(D+n,"wb").write(base64.b64decode(r["data"]))
    f=[x for x in pg.frames if "claudeusercontent" in x.url][0]
    ev=lambda js,*a: f.evaluate(js,*a)
    shot("02_start_screen.png")
    R["start"]=ev("()=>({title:document.querySelector('h1,h2')?.innerText, info:document.getElementById('startInfo')?.innerText, startBtn:!!document.getElementById('startBtn')})")
    R["mobile"]=ev("()=>({sw:document.documentElement.scrollWidth, iw:innerWidth, bodyFont:getComputedStyle(document.body).fontSize})")
    f.click("#timerToggle"); time.sleep(0.4); shot("05a_timer_switch_on.png")
    f.click("#startBtn"); time.sleep(1.2)
    order=[]; positions=[]; steps=[]
    plan={0:"right",1:"wrong",2:"wrong",3:"timeout",4:"wrong"}
    for i in range(10):
        st=ev("()=>({id:pool[idx].id, type:pool[idx].type, ans:pool[idx].answer, prog:document.getElementById('progressText').innerText, score:document.getElementById('liveScore').innerText, timer:document.getElementById('timer').innerText, timerVisible:!document.getElementById('timer').classList.contains('hidden'), opts:[...document.querySelectorAll('#options .opt')].map(b=>b.dataset.val)})")
        order.append(st["id"]); positions.append(st["opts"].index(st["ans"]))
        if i==0: shot("05b_timer_running.png")
        act=plan.get(i,"right")
        if act=="timeout":
            time.sleep(31.5)
        else:
            val=st["ans"] if act=="right" else [o for o in st["opts"] if o!=st["ans"]][0]
            f.locator("#options .opt", has_text=val).first.click()
        time.sleep(0.6)
        res=ev("()=>({right:[...document.querySelectorAll('.opt.right')].map(b=>[b.innerText,getComputedStyle(b).backgroundColor]), wrong:[...document.querySelectorAll('.opt.wrong')].map(b=>[b.innerText,getComputedStyle(b).backgroundColor]), explain:document.getElementById('explain').innerText, next:document.getElementById('nextBtn').innerText, score:document.getElementById('liveScore').innerText})")
        steps.append({"i":i,"act":act,**st,**res})
        if i==0: shot("03_correct_green.png")
        if i==1: shot("04_wrong_red.png")
        if i==3: shot("04b_timeout.png")
        f.click("#nextBtn"); time.sleep(0.5)
    R["steps"]=steps; R["order1"]=order; R["positions"]=positions
    R["end"]=ev("()=>({pct:document.getElementById('pct').innerText, raw:document.getElementById('rawScore').innerText, verdict:document.getElementById('verdict').innerText, missed:document.getElementById('missedList').innerText})")
    shot("06_end_screen.png")
    ev("()=>document.getElementById('missedCard').scrollIntoView({block:'start'})"); time.sleep(0.5); shot("07_missed_list.png")
    ev("()=>window.scrollTo(0,0)")
    f.click("#retryMissedBtn"); time.sleep(0.8)
    R["retry"]=ev("()=>({n:pool.length, ids:pool.map(q=>q.id), prog:document.getElementById('progressText').innerText})")
    shot("09_retry_missed.png")
    for i in range(R["retry"]["n"]):
        a=ev("()=>pool[idx].answer"); f.locator("#options .opt", has_text=a).first.click(); time.sleep(0.3); f.click("#nextBtn"); time.sleep(0.3)
    R["end2"]=ev("()=>({pct:document.getElementById('pct').innerText, verdict:document.getElementById('verdict').innerText, retryHidden:document.getElementById('retryMissedBtn').classList.contains('hidden')})")
    f.click("#restartBtn"); time.sleep(0.6)
    R["order2"]=ev("()=>pool.map(q=>q.id)"); R["restart_prog"]=ev("()=>document.getElementById('progressText').innerText")
    # dark mode: OS/Chrome emulation first, then the host theme attribute
    cdp.send("Emulation.setEmulatedMedia",{"features":[{"name":"prefers-color-scheme","value":"dark"}]}); time.sleep(0.8)
    R["dark_emul_bg"]=ev("()=>[document.documentElement.dataset.theme, getComputedStyle(document.body).backgroundColor]")
    ev("()=>{document.documentElement.dataset.theme='dark'; document.documentElement.style.colorScheme='dark'}"); time.sleep(0.5)
    f.locator("#options .opt").first.click(); time.sleep(0.5)
    R["dark_attr"]=ev("()=>({bg:getComputedStyle(document.body).backgroundColor, text:getComputedStyle(document.body).color, card:getComputedStyle(document.querySelector('.card')).backgroundColor})")
    shot("10_dark_mode.png")
    ev("()=>{document.documentElement.dataset.theme='light'; document.documentElement.style.colorScheme='light'}")
    cdp.send("Emulation.setEmulatedMedia",{"features":[]})
    R["mobile2"]=ev("()=>({sw:document.documentElement.scrollWidth, iw:innerWidth, optFont:getComputedStyle(document.querySelector('.opt')).fontSize, optH:document.querySelector('.opt').getBoundingClientRect().height})")
json.dump(R,open(D+"test_results.json","w",encoding="utf-8"),indent=1,ensure_ascii=False)

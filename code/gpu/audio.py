import numpy as np, wave
SR=44100; T=41.35; N=int(SR*T); out=np.zeros(N); rng=np.random.default_rng(9)
OLD=[0,2.4,5.8,9.4,12.4,17.0,21.6,26.0,30.6];NEW=[0,2.4,7.9,13.5,17.7,25.5,31.25,36.75,41.35]
def warp(t):
    import bisect
    i=max(0,min(len(OLD)-2,bisect.bisect_right(OLD,t)-1));return NEW[i]+(t-OLD[i])*(NEW[i+1]-NEW[i])/(OLD[i+1]-OLD[i])
def add(sig,t,v=1,_w=True):
    t=warp(t) if _w else t
    i=int(t*SR); j=min(N,i+len(sig)); out[i:j]+=v*sig[:j-i]
f=lambda m:440*2**((m-69)/12)
def lp(x,k): return np.convolve(x,np.ones(k)/k,'same')
bpm=90; beat=60/bpm; bar=4*beat
chords=[[50,57,62,65],[46,53,58,62],[48,55,60,64],[45,52,57,61]]  # Dm Bb C A
t=0;k=0
while t<T:
    n=int(bar*SR); tt=np.arange(n)/SR; pad=np.zeros(n)
    for m in chords[k%4]:
        for d in (-.08,.08): pad+=np.sin(2*np.pi*f(m+d)*tt)+.25*np.sin(2*np.pi*2*f(m+d)*tt)
    pad*=np.minimum(1,tt/.4)*np.minimum(1,(bar-tt)/.4)*.018
    bass=np.sin(2*np.pi*f(chords[k%4][0]-12)*tt)*.08*np.minimum(1,(bar-tt)/.1)
    arp=np.zeros(n)
    for s16 in range(16):
        st=int(s16*beat/4*SR); m=chords[k%4][s16%4]+12; l=int(.18*SR)
        l=min(l,n-st); a=np.arange(l)/SR; arp[st:st+l]+=np.sin(2*np.pi*f(m)*a)*np.exp(-a*18)*.035
    if t>=2.4: add(pad+bass+arp,t,_w=False)
    else: add(pad,t,_w=False)
    t+=bar;k+=1
b=0
while b*beat<T:
    tb=b*beat
    if tb>=2.4 and tb<36.75:
        n=int(.4*SR);tt=np.arange(n)/SR;add(np.sin(2*np.pi*(45+100*np.exp(-tt*28))*tt)*np.exp(-tt*8)*.35,tb,_w=False)
        h=rng.standard_normal(int(.04*SR))*np.exp(-np.arange(int(.04*SR))/SR*110)*.05;add(np.diff(h,prepend=0),tb+beat/2,_w=False)
    b+=1
def whoosh(d=.6,v=.35):
    n=int(d*SR);s=lp(rng.standard_normal(n),10);e=np.sin(np.pi*np.arange(n)/n)**2;return s*e*v
def impact(v=.6):
    n=int(1.2*SR);tt=np.arange(n)/SR;return (np.sin(2*np.pi*(38+80*np.exp(-tt*10))*tt)*np.exp(-tt*3.5)+lp(rng.standard_normal(n),4)*np.exp(-tt*14)*.4)*v
def tone(fr,d,v,dec=8):
    tt=np.arange(int(d*SR))/SR;return np.sin(2*np.pi*fr*tt)*np.exp(-tt*dec)*v*np.minimum(1,tt/.003)
def riser(d,v=.25):
    n=int(d*SR);tt=np.arange(n)/SR;fr=200+1800*(tt/d)**2;return lp(rng.standard_normal(n),6)*(tt/d)**2*v+np.sin(2*np.pi*np.cumsum(fr)/SR)*(tt/d)**2*v*.3
# hook
add(impact(.7),0.0); add(riser(.35,.2),0.0); add(impact(.8),0.38); add(whoosh(.8,.3),1.0)
st={'sand':2.4,'cz':5.8,'slice':9.4,'litho':12.4,'die':17.0,'card':21.6,'end':26.0}
for n,t0 in st.items(): add(whoosh(.55,.4),t0-.3)
# sand hiss then melt roar
add(lp(rng.standard_normal(int(1.4*SR)),3)*.06,2.6)
n=int(1.6*SR);tt=np.arange(n)/SR;add(lp(rng.standard_normal(n),40)*np.sin(np.pi*tt/1.6)*.5,3.7)
add(tone(1320,.6,.15,4)+tone(1980,.6,.08,4),4.75)
# cz hum
n=int(3.4*SR);tt=np.arange(n)/SR;add((np.sin(2*np.pi*55*tt)+.5*np.sin(2*np.pi*110*tt))*.06*np.minimum(1,tt/.3)*np.minimum(1,(3.4-tt)/.3)+lp(rng.standard_normal(n),60)*.12,5.9)
add(tone(880,.5,.12,5),7.8)
# saw buzz
n=int(1.8*SR);tt=np.arange(n)/SR;add(np.sign(np.sin(2*np.pi*(180+40*np.sin(tt*20))*tt))*.04*np.sin(np.pi*tt/1.8)+lp(rng.standard_normal(n),3)*.04,9.6)
for i in range(9): add(tone(2400,.08,.08,40),10.0+i*.12)
add(tone(1760,.5,.12,4),11.2)
# litho zaps
for i in range(14): add(tone(3000-i*60,.07,.07,50)+lp(rng.standard_normal(int(.07*SR)),2)*.03,12.8+i*.15)
add(whoosh(.7,.4),14.9); add(impact(.4),15.0)
for i in range(6): add(tone(500+i*90,.15,.1,20),15.2+i*.12)
# die
for i in range(4): add(lp(rng.standard_normal(int(.25*SR)),2)*np.exp(-np.arange(int(.25*SR))/SR*15)*.12,17.05+i*.12)
add(riser(.9,.18),17.6); add(tone(1320,.7,.15,3)+tone(1760,.7,.1,3),18.5)
# card clunks
for i,tc in enumerate([23.1,23.5,23.9,24.3,24.7,25.1]): 
    nn=int(.25*SR);a=np.arange(nn)/SR;add((np.sin(2*np.pi*90*a)*np.exp(-a*25)+lp(rng.standard_normal(nn),3)*np.exp(-a*40)*.6)*.45,tc)
add(impact(.6),25.4)
add(whoosh(.7,.45),19.9); add(riser(.6,.15),19.5)
for j,fr in enumerate([1568,1976,2349]): add(tone(fr,.5,.08,6),20.3+j*.12)
# end
for j,fr in enumerate([587,740,880,1175]): add(tone(fr,.6,.14,4),26.1+j*.09)
out=out/np.max(np.abs(out))*.9
fd=int(.8*SR);out[-fd:]*=np.linspace(1,0,fd)
w=wave.open('audio.wav','wb');w.setnchannels(1);w.setsampwidth(2);w.setframerate(SR);w.writeframes((out*32767).astype(np.int16).tobytes());w.close()

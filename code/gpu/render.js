const {chromium}=require('playwright');const fs=require('fs');
(async()=>{const mode=process.argv[2]||'test';
const b=await chromium.launch({args:['--allow-file-access-from-files','--use-angle=swiftshader','--enable-unsafe-swiftshader']});
const p=await b.newPage({viewport:{width:1080,height:1920}});p.on('console',m=>console.log('C:',m.text()));p.on('pageerror',e=>console.log('ERR',e.message));
await p.goto('file://'+__dirname+'/gpu.html');await p.waitForFunction('window.ready');await p.evaluate(async()=>{for(const f of ['86px IB','38px IM','30px IS']) await document.fonts.load(f); await document.fonts.ready;});
const total=await p.evaluate('TOTAL');console.log('total',total, JSON.stringify(await p.evaluate('STARTS')));
fs.mkdirSync('frames',{recursive:true});
const times= mode==='test'?[0.0,1.5,3.5,5.5,9,11.5,13.8,15.5,18.5,21.5,24,26.5,29,30.5,33,35.5,38,40.5]:[...Array(Math.round(total*30)).keys()].map(i=>i/30);
const W_=+(process.argv[3]||0),NW=+(process.argv[4]||1);
for(let i=0;i<times.length;i++){if(i%NW!==W_)continue;const fn=`frames/${mode==='test'?'t':'f'}${String(i).padStart(4,'0')}.jpg`;if(mode!=='test'&&fs.existsSync(fn)&&fs.statSync(fn).size>1000)continue;const d=await p.evaluate(t=>{renderFrame(t);return document.getElementById('c').toDataURL('image/jpeg',0.92)},times[i]);
 fs.writeFileSync(`frames/${mode==='test'?'t':'f'}${String(i).padStart(4,'0')}.jpg`,Buffer.from(d.split(',')[1],'base64'));}
await b.close();})();

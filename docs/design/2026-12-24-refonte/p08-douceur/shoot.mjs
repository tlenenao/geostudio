import { chromium } from '/home/lenen/projets/geostudio-design/shell/node_modules/playwright/index.mjs';
import { fileURLToPath } from 'url'; import path from 'path';
const d = path.dirname(fileURLToPath(import.meta.url)); const url = 'file://' + d + '/index.html';
const b = await chromium.launch(); 
async function shot(name, {w=1440,h=900,hash='',dark=false,mobile=false}) {
  const c = await b.newContext({ viewport:{width:w,height:h}, hasTouch:mobile, deviceScaleFactor:1 });
  const p = await c.newPage(); const req=[]; p.on('request',r=>{if(!r.url().startsWith('file:'))req.push(r.url())});
  await p.goto(url + (dark?'?dark':'') + hash); await p.waitForTimeout(700);
  await p.screenshot({ path: d + '/' + name + '.png' }); if(req.length)console.log('NET',req); await c.close();
}
await shot('desktop-catalogue',{});
await shot('desktop-carte',{hash:'#carte'});
await shot('desktop-dashboard',{hash:'#dash'});
await shot('mobile-catalogue',{w:390,h:844,mobile:true});
await shot('mobile-carte',{w:390,h:844,hash:'#carte',mobile:true});
await shot('desktop-catalogue-dark',{dark:true});
await shot('desktop-carte-dark',{dark:true,hash:'#carte'});
await b.close();

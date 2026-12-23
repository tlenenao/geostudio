import { chromium } from '/home/lenen/projets/geostudio-design/shell/node_modules/playwright/index.mjs';
import { pathToFileURL, fileURLToPath } from 'url'; import path from 'path';
const dir = path.dirname(fileURLToPath(import.meta.url));
const url = pathToFileURL(path.join(dir,'index.html')).href;
const b = await chromium.launch();
const net=[];
async function shot(name, hash, w, h, dark, full){
  const c = await b.newContext({viewport:{width:w,height:h}, deviceScaleFactor:1});
  const p = await c.newPage(); p.on('request',r=>{if(!r.url().startsWith('file:'))net.push(r.url())});
  await p.goto(url+'#'+hash); if(dark) await p.evaluate(()=>document.documentElement.dataset.theme='dark');
  await p.waitForTimeout(700);
  await p.screenshot({path:path.join(dir,name+'.png'), fullPage:full}); await c.close();
}
await shot('desktop-catalogue','',1440,900,false,true);
await shot('desktop-carte','carte',1440,900,false,false);
await shot('desktop-dashboard','dash',1440,900,false,true);
await shot('mobile-catalogue','',390,844,false,false);
await shot('mobile-carte','carte',390,844,false,false);
await shot('desktop-catalogue-dark','',1440,900,true,true);
await shot('desktop-carte-dark','carte',1440,900,true,false);
console.log('external requests:',net.length); await b.close();

import {chromium} from '/home/lenen/projets/geostudio-design/shell/node_modules/playwright/index.mjs';
import {fileURLToPath} from 'url';import path from 'path';
const dir=path.dirname(fileURLToPath(import.meta.url));
const b=await chromium.launch();
const shots=[['desktop-catalogue','cat','light',1440,960],['desktop-carte','map','light',1440,900],['desktop-dashboard','dash','light',1440,900],
['desktop-catalogue-dark','cat','dark',1440,960],['desktop-carte-dark','map','dark',1440,900],['desktop-dashboard-dark','dash','dark',1440,900],
['mobile-catalogue','cat','light',390,844],['mobile-carte','map','light',390,844],['mobile-catalogue-dark','cat','dark',390,844],['mobile-carte-dark','map','dark',390,844],['mobile-dashboard','dash','light',390,844]];
for(const [n,s,t,w,h] of shots){
 const ctx=await b.newContext({viewport:{width:w,height:h},deviceScaleFactor:w<500?2:1});const p=await ctx.newPage();
 const reqs=[];p.on('request',r=>{if(!r.url().startsWith('file:'))reqs.push(r.url())});
 await p.goto(`file://${dir}/index.html?screen=${s}&theme=${t}`);await p.waitForTimeout(900);
 await p.screenshot({path:`${dir}/${n}.png`});if(reqs.length)console.log('NET',reqs);await ctx.close()}
{const ctx=await b.newContext({viewport:{width:1440,height:900}});const p=await ctx.newPage();
 await p.goto(`file://${dir}/index.html?screen=map&theme=dark&glass=off`);await p.waitForTimeout(700);await p.screenshot({path:`${dir}/desktop-carte-sans-verre.png`});}
await b.close();

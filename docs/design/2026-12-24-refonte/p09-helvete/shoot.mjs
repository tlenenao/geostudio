import {chromium} from '/home/lenen/projets/geostudio-design/shell/node_modules/playwright/index.mjs';
import path from 'node:path';import {fileURLToPath} from 'node:url';
const d=path.dirname(fileURLToPath(import.meta.url));
const b=await chromium.launch();
const shot=async(name,{w=1440,h=900,tab,dark,full})=>{
  const p=await b.newPage({viewport:{width:w,height:h}});
  await p.goto('file://'+d+'/index.html#'+(dark?'dark':'')); await p.evaluate(([t,dk])=>{if(dk)document.documentElement.dataset.theme='dark';document.getElementById('t-'+t).click()},[tab,dark]);
  await p.waitForTimeout(500); await p.screenshot({path:d+'/'+name+'.png',fullPage:full});await p.close()};
await shot('desktop-catalogue',{tab:'cat',full:true});
await shot('desktop-carte',{tab:'map'});
await shot('desktop-dashboard',{tab:'dash'});
await shot('mobile-catalogue',{w:390,h:844,tab:'cat',full:true});
await shot('mobile-carte',{w:390,h:844,tab:'map'});
await shot('desktop-catalogue-dark',{tab:'cat',dark:true,full:true});
await shot('desktop-carte-dark',{tab:'map',dark:true});
await b.close();

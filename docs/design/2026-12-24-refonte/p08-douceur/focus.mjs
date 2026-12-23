import { chromium } from '/home/lenen/projets/geostudio-design/shell/node_modules/playwright/index.mjs';
import path from 'path'; import { fileURLToPath } from 'url';
const d=path.dirname(fileURLToPath(import.meta.url));const b=await chromium.launch();
const p=await b.newPage({viewport:{width:1440,height:900}});await p.goto('file://'+d+'/index.html');
for(let i=0;i<9;i++)await p.keyboard.press('Tab');await p.waitForTimeout(300);
await p.screenshot({path:d+'/desktop-focus.png',clip:{x:0,y:0,width:1440,height:460}});await b.close();

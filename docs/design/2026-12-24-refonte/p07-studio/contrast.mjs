import fs from 'fs';
const css = fs.readFileSync('tokens.css','utf8');
const v = {}; for (const m of css.matchAll(/--(gs-[\w-]+):\s*([^;]+);/g)) v[m[1]] = m[2].trim();
const res = (x, i) => { x = x.trim(); let m;
  if ((m = x.match(/^var\(--(gs-[\w-]+)\)$/))) return res(v[m[1]], i);
  if ((m = x.match(/^light-dark\((.+)\)$/))) { const parts = []; let d=0,c='';
    for (const ch of m[1]) { if (ch==='('){d++} if (ch===')'){d--} if (ch===','&&d===0){parts.push(c);c=''} else c+=ch } parts.push(c);
    return res(parts[i], i); }
  return x; };
const lum = h => { const n = parseInt(h.slice(1),16); return [16,8,0].map(s=>((n>>s)&255)/255).map(c=>c<=.03928?c/12.92:((c+.055)/1.055)**2.4).reduce((a,c,k)=>a+c*[.2126,.7152,.0722][k],0) };
const cr = (a,b) => { const [x,y]=[lum(a),lum(b)].sort((p,q)=>q-p); return (x+.05)/(y+.05) };
const pairs = [['text','bg-app'],['text','bg-panel'],['text-muted','bg-panel'],['text-muted','bg-hover'],['text-subtle','bg-panel'],['text-subtle','bg-app'],['text-subtle','bg-sunken'],['text-on-accent','accent'],['text-on-accent','accent-hover'],['accent-text','bg-panel'],['accent-text','accent-soft'],['accent-text','bg-selected'],['text','bg-selected'],['text','bg-active'],['kbd-text','kbd-bg'],['success-text','bg-panel'],['danger-text','bg-panel'],['warning-text','bg-panel'],['border-ctl','bg-panel'],['focus','bg-panel'],['map-label','map-land'],['chart-1','bg-raised'],['chart-2','bg-raised']];
for (const [i,t] of [[0,'CLAIR'],[1,'SOMBRE']]) { console.log('== '+t);
  for (const [f,b] of pairs) { const F=res(v['gs-'+f],i), B=res(v['gs-'+b],i); const r=cr(F,B); console.log(`${f} / ${b}`.padEnd(34), F, B, r.toFixed(2), r>=4.5?'AA':(r>=3?'AA-large/UI':'ECHEC')) } }

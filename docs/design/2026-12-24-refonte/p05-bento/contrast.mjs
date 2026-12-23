// Mesure des contrastes WCAG des paires texte/fond à partir de tokens.css (light-dark()).
import fs from 'fs';
const css = fs.readFileSync(new URL('./tokens.css', import.meta.url), 'utf8');
const T = { light: {}, dark: {} };
for (const m of css.matchAll(/--([\w-]+):\s*light-dark\((#[0-9a-f]{6}),\s*(#[0-9a-f]{6})\)/g)) { T.light[m[1]] = m[2]; T.dark[m[1]] = m[3]; }
const lum = h => { const c = [1,3,5].map(i => parseInt(h.slice(i,i+2),16)/255).map(v => v<=.03928? v/12.92 : ((v+.055)/1.055)**2.4); return .2126*c[0]+.7152*c[1]+.0722*c[2]; };
const cr = (a,b) => { const [x,y]=[lum(a),lum(b)].sort((p,q)=>q-p); return (x+.05)/(y+.05); };
const pairs = [
 ['text','bg',4.5],['text','surface',4.5],['text-muted','bg',4.5],['text-muted','surface',4.5],['text-muted','surface-sunken',4.5],
 ['accent-fg','accent',4.5],['accent-text','surface',4.5],['accent-text','accent-soft',4.5],['hero-fg','hero-from',4.5],['hero-fg','hero-to',4.5],['hero-fg-muted','hero-to',4.5],['hero-from','hero-fg',4.5],
 ['tint-map-fg','tint-map-bg',4.5],['tint-data-fg','tint-data-bg',4.5],['tint-dash-fg','tint-dash-bg',4.5],['tint-flow-fg','tint-flow-bg',4.5],['tint-form-fg','tint-form-bg',4.5],
 ['tint-map-fg','surface',4.5],['tint-data-fg','surface',4.5],['tint-dash-fg','surface',4.5],['tint-flow-fg','surface',4.5],['tint-form-fg','surface',4.5],
 ['text','tint-map-bg',4.5],['text-muted','tint-map-bg',4.5],['text-muted','tint-data-bg',4.5],['text-muted','tint-dash-bg',4.5],['text-muted','tint-flow-bg',4.5],['text-muted','tint-form-bg',4.5],
 ['success-fg','success-bg',4.5],['danger-fg','tint-form-bg',4.5],['text','success-bg',4.5],
 ['border-strong','surface',3],['accent','surface',3],['focus-ring','bg',3],['tint-map-dot','surface',3],['tint-data-dot','surface',3],['tint-dash-dot','surface',3],['tint-flow-dot','surface',3],['tint-form-dot','surface',3],
];
let fail=0;
for (const th of ['light','dark']) for (const [f,b,min] of pairs) {
  const A=T[th][f],B=T[th][b]; if(!A||!B){console.log('?',f,b);continue}
  const r=cr(A,B); const ok=r>=min; if(!ok)fail++;
  console.log(`${th.padEnd(5)} ${f.padEnd(15)} sur ${b.padEnd(15)} ${r.toFixed(2).padStart(5)}  (min ${min}) ${ok?'OK':'ECHEC'}`);
}
console.log('échecs:',fail);

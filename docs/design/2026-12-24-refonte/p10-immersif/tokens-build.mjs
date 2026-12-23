// Génère tokens.json depuis tokens.css (primitif -> sémantique -> composant) pour garantir l'identité des deux.
import fs from 'node:fs';
const css = fs.readFileSync(new URL('./tokens.css', import.meta.url), 'utf8');
const blocks = [...css.matchAll(/(:root(?:\[data-theme="dark"\])?)\s*\{([\s\S]*?)\n\}/g)];
const parse = b => Object.fromEntries([...b.matchAll(/--([\w-]+):\s*([^;]+);/g)].map(m => [m[1], m[2].trim()]));
const light = parse(blocks[0][2]), dark = parse(blocks[1][2]);
const tier = k => k.startsWith('prim-') ? 'primitive' : k.startsWith('cmp-') ? 'component' : 'semantic';
const out = { $description: 'GeoStudio P10 Immersif — jetons (généré depuis tokens.css)', primitive: {}, semantic: {}, component: {}, dark: dark };
for (const [k, v] of Object.entries(light)) out[tier(k)][k] = v;
fs.writeFileSync(new URL('./tokens.json', import.meta.url), JSON.stringify(out, null, 2) + '\n');
console.log(Object.keys(light).length, 'jetons clairs,', Object.keys(dark).length, 'surcharges sombres');

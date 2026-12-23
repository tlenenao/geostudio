// Assemble ../index.html depuis index.src.html + parties SVG ; génère ../tokens.json ; mesure les contrastes AA.
import fs from "node:fs";
const R = (f) => fs.readFileSync(new URL(f, import.meta.url), "utf8");
const contours = R("./contours.sym.txt");

const ic = (id, d) => `<symbol id="i-${id}" viewBox="0 0 24 24">${d}</symbol>`;
const icons = [
 ["search",'<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>'],["plus",'<path d="M12 5v14M5 12h14"/>'],["minus",'<path d="M5 12h14"/>'],
 ["home",'<path d="M4 11l8-7 8 7v9a1 1 0 0 1-1 1h-4v-6H9v6H5a1 1 0 0 1-1-1z"/>'],
 ["map",'<path d="M3 6l6-2 6 2 6-2v14l-6 2-6-2-6 2z"/><path d="M9 4v14M15 6v14"/>'],
 ["layout",'<rect x="3" y="3" width="8" height="10" rx="2"/><rect x="13" y="3" width="8" height="6" rx="2"/><rect x="13" y="11" width="8" height="10" rx="2"/><rect x="3" y="15" width="8" height="6" rx="2"/>'],
 ["db",'<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v6c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 11v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6"/>'],
 ["bell",'<path d="M6 9a6 6 0 0 1 12 0c0 6 2 7 2 7H4s2-1 2-7M10 20a2 2 0 0 0 4 0"/>'],
 ["sliders",'<path d="M4 7h10M18 7h2M4 17h2M10 17h10"/><circle cx="16" cy="7" r="2"/><circle cx="8" cy="17" r="2"/>'],
 ["eye",'<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>'],
 ["eyeoff",'<path d="M3 3l18 18M10.6 6.1A9.8 9.8 0 0 1 12 5c6 0 10 7 10 7a17 17 0 0 1-3.2 3.9M6.6 6.7A16 16 0 0 0 2 12s4 7 10 7a9.7 9.7 0 0 0 4-.9"/>'],
 ["grip",'<g fill="currentColor" stroke="none"><circle cx="9" cy="6" r="1.5"/><circle cx="15" cy="6" r="1.5"/><circle cx="9" cy="12" r="1.5"/><circle cx="15" cy="12" r="1.5"/><circle cx="9" cy="18" r="1.5"/><circle cx="15" cy="18" r="1.5"/></g>'],
 ["ruler",'<path d="M3 17L17 3l4 4L7 21z"/><path d="M7 13l2 2M10 10l2 2M13 7l2 2"/>'],
 ["pencil",'<path d="M4 20l1-4L16 5a2 2 0 0 1 3 3L8 19z"/><path d="M14 7l3 3"/>'],
 ["pin",'<path d="M12 21s7-6 7-11a7 7 0 0 0-14 0c0 5 7 11 7 11z"/><circle cx="12" cy="10" r="2.5"/>'],
 ["layers",'<path d="M12 3l9 5-9 5-9-5z"/><path d="M3 13l9 5 9-5"/>'],
 ["compass",'<circle cx="12" cy="12" r="9"/><path d="M15.5 8.5l-2 5-5 2 2-5z"/>'],
 ["locate",'<circle cx="12" cy="12" r="3"/><circle cx="12" cy="12" r="8"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2"/>'],
 ["chev",'<path d="M6 9l6 6 6-6"/>'],["back",'<path d="M15 6l-6 6 6 6"/>'],
 ["sun",'<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.4 1.4M17.6 17.6L19 19M5 19l1.4-1.4M17.6 6.4L19 5"/>'],
 ["moon",'<path d="M20 14.5A8 8 0 1 1 9.5 4 6.5 6.5 0 0 0 20 14.5z"/>'],
 ["phone",'<rect x="7" y="2" width="10" height="20" rx="2.5"/><path d="M11 18h2"/>'],
 ["tablet",'<rect x="4" y="3" width="16" height="18" rx="2.5"/><path d="M11 17h2"/>'],
 ["monitor",'<rect x="3" y="4" width="18" height="12" rx="2.5"/><path d="M8 20h8M12 16v4"/>'],
 ["share",'<path d="M4 12v7a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-7M12 3v12M8 7l4-4 4 4"/>'],
 ["filter",'<path d="M3 5h18l-7 8v6l-4 2v-8z"/>'],
 ["tree",'<path d="M12 3a4 4 0 0 0-4 4 4 4 0 0 0-2 7 4 4 0 0 0 6 2 4 4 0 0 0 6-2 4 4 0 0 0-2-7 4 4 0 0 0-4-4z"/><path d="M12 16v6"/>'],
 ["truck",'<path d="M2 6h11v10H2zM13 10h4l4 3v3h-8"/><circle cx="6" cy="18" r="2"/><circle cx="17" cy="18" r="2"/>'],
 ["clip",'<rect x="5" y="4" width="14" height="17" rx="2.5"/><path d="M9 4h6v3H9zM9 12h6M9 16h4"/>'],
 ["drop",'<path d="M12 3s6 7 6 11a6 6 0 0 1-12 0c0-4 6-11 6-11z"/>'],
 ["check",'<path d="M5 12l5 5 9-10"/>'],["up",'<path d="M7 17L17 7M9 7h8v8"/>'],
 ["user",'<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>'],
 ["table",'<rect x="3" y="4" width="18" height="16" rx="2.5"/><path d="M3 10h18M3 15h18M9 4v16"/>'],
 ["bar",'<path d="M5 20V10M12 20V4M19 20v-7"/>'],["hash",'<path d="M5 9h14M5 15h14M10 4L8 20M16 4l-2 16"/>'],
 ["route",'<circle cx="6" cy="19" r="2"/><circle cx="18" cy="5" r="2"/><path d="M8 19h7a3 3 0 0 0 0-6H9a3 3 0 0 1 0-6h7"/>'],
 ["palette",'<path d="M12 3a9 9 0 1 0 0 18c1.5 0 2-1 1.5-2.2-.6-1.4.3-2.8 1.8-2.8H18a3 3 0 0 0 3-3c0-5-4-10-9-10z"/><circle cx="7.5" cy="11" r="1"/><circle cx="10" cy="7" r="1"/><circle cx="15" cy="7.5" r="1"/>'],
 ["trash",'<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>'],
].map(([i,d])=>ic(i,d)).join("");

const landscape = `<symbol id="landscape" viewBox="0 0 240 140"><circle class="ls-sun" cx="178" cy="38" r="20"/>
<path class="ls-h1" d="M0 82C40 52 80 56 120 76S200 62 240 74V140H0z"/>
<path class="ls-h2" d="M0 102C50 80 100 90 150 102S210 90 240 98V140H0z"/>
<path class="ls-w" d="M92 140C108 126 128 120 122 108C119 102 142 100 152 108C164 118 152 130 172 140z"/>
<path class="ls-h3" d="M0 120C40 106 76 114 96 126L84 140H0z"/><path class="ls-h3" d="M196 128C214 118 230 118 240 120V140H180z"/>
<path class="ls-line" d="M18 112C50 100 80 108 100 120"/>
<g class="ls-t"><circle cx="34" cy="98" r="11"/><circle cx="48" cy="103" r="8"/><circle cx="210" cy="100" r="9"/><circle cx="222" cy="106" r="7"/></g>
<g class="ls-k"><path d="M104 84l9-8 9 8z"/><rect x="106" y="84" width="14" height="9" class="ls-h1"/></g>
<g class="ls-k"><path d="M150 70c0-7 10-7 10 0 0 5-5 9-5 9s-5-4-5-9z"/></g></symbol>`;
const sprite = `<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>${contours}${icons}${landscape}<pattern id="hatch" width="12" height="12" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line class="hatch" x1="0" y1="0" x2="0" y2="12"/></pattern><pattern id="dotsp" width="14" height="14" patternUnits="userSpaceOnUse"><circle class="dots" cx="4" cy="4" r="2.4"/><circle class="dots" cx="11" cy="11" r="2.4"/></pattern></defs></svg>`;

// ---- carte simulée ----
const trees=[[520,150],[560,190],[610,130],[660,170],[700,210],[740,150],[480,120],[690,235],[580,110],[720,120],[250,200],[180,160],[300,260],[120,280],[520,330],[640,360],[560,420],[690,400],[880,350],[940,330],[980,400],[1050,160]];
const zones=(op)=>`<path class="z-n" d="M430 90Q600 60 780 100L800 240Q620 270 440 250z"/><path class="z-u" d="M470 300L700 280L770 440L600 530L470 490z"/><path class="z-au" d="M800 300L1000 280L1060 430L850 470z"/><path class="z-a" d="M860 520L1150 480L1170 760L900 780z"/><path fill="url(#dotsp)" d="M860 520L1150 480L1170 760L900 780z"/><path class="z-n" d="M40 120L360 90L380 330L60 360z"/><path class="z-a" d="M30 400L380 380L400 520L40 560z"/><path fill="url(#dotsp)" d="M30 400L380 380L400 520L40 560z"/><path class="z-u" d="M900 90L1100 70L1120 220L920 240z"/><g fill="none" class="z-line"><path d="M430 90Q600 60 780 100L800 240Q620 270 440 250z"/><path d="M470 300L700 280L770 440L600 530L470 490z"/><path d="M800 300L1000 280L1060 430L850 470z"/></g>`;
const riv="M-20 640C200 600 330 560 480 590S700 680 880 600S1100 400 1240 430";
const roads=`<g class="m-case" stroke-width="13"><path d="M0 270C250 290 450 260 800 270S1100 250 1200 210"/><path d="M590 0C610 200 560 400 590 800"/><path d="M0 500C300 470 600 540 1200 400"/><path d="M300 0C360 200 330 400 380 800"/><path d="M1000 0C980 250 1040 500 1010 800"/></g><g class="m-road" stroke-width="8"><path d="M0 270C250 290 450 260 800 270S1100 250 1200 210"/><path d="M590 0C610 200 560 400 590 800"/><path d="M0 500C300 470 600 540 1200 400"/><path d="M300 0C360 200 330 400 380 800"/><path d="M1000 0C980 250 1040 500 1010 800"/></g>`;
const defs=`<defs><pattern id="hatch" width="12" height="12" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line class="hatch" x1="0" y1="0" x2="0" y2="12"/></pattern><pattern id="dotsp" width="14" height="14" patternUnits="userSpaceOnUse"><circle class="dots" cx="4" cy="4" r="2.4"/><circle class="dots" cx="11" cy="11" r="2.4"/></pattern></defs>`;
const map=`<svg class="map" viewBox="0 0 1200 800" preserveAspectRatio="xMidYMid slice" role="img" aria-label="Carte simulée du territoire : zonage, zones inondables, arbres remarquables">
<rect class="m-land" width="1200" height="800"/><use class="ct" href="#contours" width="1200" height="800"/>
<g class="layer-g" id="L-zones" style="opacity:.6">${zones()}</g>
<g class="layer-g" id="L-ppri"><path d="${riv}" fill="none" stroke="url(#hatch)" stroke-width="150" stroke-linecap="round" opacity=".8"/><path d="${riv}" class="m-riv" stroke-width="130" opacity=".28"/></g>
<path d="${riv}" class="m-riv" stroke-width="40"/><ellipse class="m-water" cx="1010" cy="660" rx="90" ry="46"/>
<g class="layer-g" id="L-roads">${roads}</g>
<g class="layer-g" id="L-trees">${trees.map(([x,y])=>`<circle class="tree" cx="${x}" cy="${y}" r="9"/>`).join("")}</g>
<text class="mlabel" x="452" y="238">Parc de la Mairie</text><text class="mlabel" x="508" y="420">Centre-bourg</text><text class="mlabel" x="90" y="640" transform="rotate(-8 90 640)">Vallée de l'Orne</text><text class="mlabel" x="920" y="640">Les Prés</text></svg>`;
const mini=`<svg viewBox="300 150 720 400" preserveAspectRatio="xMidYMid slice" role="img" aria-label="Carte du réseau cyclable"><rect class="m-land" x="0" y="0" width="1200" height="800"/><use class="ct" href="#contours" width="1200" height="800"/><g style="opacity:.4">${zones()}</g><path d="${riv}" class="m-riv" stroke-width="40"/>${roads}<g fill="none" stroke="var(--gs-primary)" stroke-width="8" stroke-linecap="round" stroke-dasharray="2 14"><path d="M300 200C360 300 330 400 380 540"/><path d="M590 80C610 200 560 400 590 560"/><path d="M0 270C250 290 450 260 800 270S1000 250 1100 220"/></g><g fill="none" stroke="var(--gs-primary)" stroke-width="5" stroke-linecap="round" opacity=".9"><path d="M590 120C605 220 570 380 590 520"/><path d="M420 268C550 262 660 266 800 270"/></g><g>${[[590,300],[590,430],[700,270],[420,268]].map(([x,y])=>`<circle class="pt-b" cx="${x}" cy="${y}" r="11"/>`).join("")}</g></svg>`;

// ---- vignettes de cartes ----
const T=(inner)=>`<svg viewBox="0 0 320 200" preserveAspectRatio="xMidYMid slice" aria-hidden="true"><rect class="m-land" width="320" height="200"/><use class="ct" href="#contours" width="320" height="200"/>${inner}</svg>`;
const road=(d)=>`<path class="m-case" stroke-width="9" d="${d}"/><path class="m-road" stroke-width="5" d="${d}"/>`;
const thumbs={
 plu:T(`<g style="opacity:.62"><path class="z-n" d="M0 0H130L120 80L0 90z"/><path class="z-u" d="M130 30L250 20L270 110L170 140L120 110z"/><path class="z-au" d="M250 20H320V90L270 110z"/><path class="z-a" d="M0 120L120 110L170 140L150 200H0z"/><path class="z-n" d="M170 140L270 110L320 100V200H150z"/></g>${road("M0 100C100 90 200 120 320 80")}${road("M140 0C150 80 130 140 150 200")}`),
 ppri:T(`<path d="M-10 150C60 120 120 150 170 110S270 40 330 70" fill="none" stroke="url(#hatch)" stroke-width="70" opacity=".8"/><path d="M-10 150C60 120 120 150 170 110S270 40 330 70" class="m-riv" stroke-width="60" opacity=".3"/><path d="M-10 150C60 120 120 150 170 110S270 40 330 70" class="m-riv" stroke-width="16"/>${road("M60 0C80 80 60 140 90 200")}${road("M0 60C100 50 220 90 320 150")}`),
 dash:`<svg viewBox="0 0 320 200" preserveAspectRatio="xMidYMid slice" aria-hidden="true"><rect fill="var(--gs-surface-2)" width="320" height="200"/><use class="ct" href="#contours" width="320" height="200"/><g fill="var(--gs-surface)"><rect x="18" y="18" width="88" height="46" rx="12"/><rect x="116" y="18" width="88" height="46" rx="12"/><rect x="214" y="18" width="88" height="46" rx="12"/><rect x="18" y="74" width="170" height="108" rx="12"/><rect x="198" y="74" width="104" height="108" rx="12"/></g><g fill="var(--gs-data-1)"><rect x="28" y="30" width="40" height="8" rx="4"/><rect x="126" y="30" width="30" height="8" rx="4"/><rect x="224" y="30" width="50" height="8" rx="4"/></g><g fill="var(--gs-text-muted)"><rect x="28" y="46" width="56" height="6" rx="3"/><rect x="126" y="46" width="56" height="6" rx="3"/><rect x="224" y="46" width="56" height="6" rx="3"/></g><g fill="var(--gs-data-1)"><rect x="214" y="132" width="16" height="36" rx="5"/><rect x="236" y="112" width="16" height="56" rx="5"/><rect x="258" y="96" width="16" height="72" rx="5"/></g><rect x="214" y="150" width="0" height="0"/><g fill="var(--gs-map-park)"><rect x="28" y="84" width="150" height="88" rx="8"/></g><path d="M40 160C80 110 120 150 170 100" class="t-line"/><circle class="pt-b" cx="110" cy="132" r="6"/></svg>`,
 arbres:T(`<path class="m-park" d="M20 30C80 0 180 10 230 50S300 110 280 170L40 190z"/>${trees.slice(0,16).map(([x,y],i)=>`<circle class="tree" cx="${(x*37+i*53)%260+30}" cy="${(y*17+i*29)%140+30}" r="7"/>`).join("")}${road("M0 160C100 150 220 190 320 120")}`),
 tournees:T(`${road("M0 120C100 100 220 140 320 90")}${road("M110 0C130 80 100 150 130 200")}${road("M220 0C230 60 250 120 240 200")}<path class="t-line" d="M30 125C80 105 110 90 115 60S190 60 225 90 260 150 240 170"/><path class="t-line2" d="M30 40C80 60 120 120 170 130S260 110 300 60"/><circle class="pt-a" cx="115" cy="60" r="7"/><circle class="pt-a" cx="225" cy="90" r="7"/><circle class="pt-a" cx="240" cy="170" r="7"/><circle class="pt-b" cx="30" cy="125" r="7"/>`),
 enquete:T(`<rect x="86" y="22" width="148" height="156" rx="16" fill="var(--gs-surface)" stroke="var(--gs-border-strong)"/><g fill="var(--gs-surface-2)"><rect x="102" y="62" width="116" height="20" rx="8"/><rect x="102" y="92" width="116" height="20" rx="8"/></g><rect x="102" y="38" width="70" height="10" rx="5" fill="var(--gs-primary)"/><rect x="102" y="128" width="12" height="12" rx="4" fill="var(--gs-primary)"/><rect x="122" y="130" width="60" height="8" rx="4" fill="var(--gs-text-muted)"/><rect x="102" y="150" width="60" height="18" rx="9" fill="var(--gs-primary)"/><circle class="pt-a" cx="40" cy="60" r="8"/><circle class="pt-b" cx="280" cy="130" r="8"/><circle class="pt-a" cx="270" cy="50" r="8"/>`),
};
const cards=[
 ["plu","Plan local d'urbanisme","Carte","map","","Mis à jour il y a 2 h · Urbanisme"],
 ["ppri","Zones inondables (PPRI)","Données","db","b-water","Mis à jour hier · Risques"],
 ["dash","Mobilité douce — tableau de bord","Tableau de bord","layout","b-ocre","Publié · Déplacements"],
 ["arbres","Arbres remarquables","Carte","map","","Mis à jour il y a 3 jours · Environnement"],
 ["tournees","Collecte des déchets — tournées","Carte","truck","","Mis à jour la semaine dernière · Propreté"],
 ["enquete","Enquête de terrain — voirie","Enquête","clip","b-clay","12 réponses · Voirie"],
].map(([k,t,ty,ico,bc,meta])=>`<a class="card" href="#"><div class="thumb">${thumbs[k==="ppri"?"ppri":k]}<span class="badge ${bc}"><svg class="i i-sm"><use href="#i-${ico}"/></svg>${ty}</span></div><div class="body"><h3>${t}</h3><div class="meta">${meta}</div></div></a>`).join("\n");
// ppri/hatch : les vignettes utilisent le motif #hatch de la carte principale (défini dans le DOM)

// ---- graphique ----
const vals=[2.1,2.8,3.4,3.1,2.6,1.9],mo=["Juin","Juil.","Août","Sept.","Oct.","Nov."];
const chart=`<svg viewBox="0 0 360 230" role="img" aria-label="Trajets à vélo par mois : pic à 3,4 milliers en août" style="width:100%;height:auto;display:block">${[0,1,2,3,4].map(v=>`<line x1="34" x2="352" y1="${190-v*40}" y2="${190-v*40}" stroke="var(--gs-border)" stroke-dasharray="${v?"3 5":"0"}"/><text x="26" y="${194-v*40}" text-anchor="end" font-size="11" font-weight="700" fill="var(--gs-text-muted)">${v}</text>`).join("")}${vals.map((v,i)=>{const h=v*40,x=48+i*49,pk=i===2;return `<rect x="${x}" y="${190-h}" width="34" height="${h}" rx="10" fill="${pk?"var(--gs-data-2)":"var(--gs-data-1)"}"/><text x="${x+17}" y="${182-h}" text-anchor="middle" font-size="12" font-weight="800" fill="var(--gs-text)">${String(v).replace(".",",")}</text><text x="${x+17}" y="212" text-anchor="middle" font-size="11" font-weight="700" fill="var(--gs-text-muted)">${mo[i]}</text>`}).join("")}</svg>`;

let html=R("./index.src.html")
 .replace("<!--SPRITE-->",sprite).replace("<!--CARDS-->",cards).replace("<!--MAP-->",map).replace("<!--MINIMAP-->",mini).replace("<!--CHART-->",chart)
 .replace("</style>",".ct{color:var(--gs-contour)}\n</style>");
fs.writeFileSync(new URL("../index.html",import.meta.url),html);

// ---- tokens.json + contrastes ----
const css=R("../tokens.css");
const root=css.match(/:root\s*\{([\s\S]*?)\n\}/)[1];
const vars={};for(const m of root.matchAll(/(--[\w-]+):\s*([\s\S]*?);\s*(?=\n\s*(?:--|\/\*|$))/g))vars[m[1]]=m[2].trim().replace(/\s+/g," ");
const split=(s)=>{let d=0,o=[],c="";for(const ch of s){if(ch=="(")d++;if(ch==")")d--;if(ch==","&&!d){o.push(c.trim());c=""}else c+=ch}o.push(c.trim());return o};
const ref=(v)=>v.replace(/var\((--[\w-]+)\)/g,(_,n)=>`{${n.slice(2)}}`);
const tree={primitive:{},semantic:{},component:{},scale:{}};
for(const[k,v]of Object.entries(vars)){const n=k.slice(2);const t=/^gs-p-/.test(n)?"primitive":/^gs-c-/.test(n)?"component":/^gs-(space|radius|shadow|font|text-(xs|sm|base|lg|xl|2xl|3xl)|leading|dur|ease)/.test(n)?"scale":"semantic";
 const m=v.match(/^light-dark\((.*)\)$/);tree[t][n]=m?{$type:"color",light:ref(split(m[1])[0]),dark:ref(split(m[1])[1])}:{$value:ref(v)}}
fs.writeFileSync(new URL("../tokens.json",import.meta.url),JSON.stringify({$description:"GeoStudio — Terroir. Primitif -> sémantique -> composant. Généré depuis tokens.css (tools/build.mjs).",...tree},null,2));

const res=(name,mode,seen=0)=>{let v=vars[name];if(!v)return null;const m=v.match(/^light-dark\((.*)\)$/);if(m)v=split(m[1])[mode];return v.replace(/var\((--[\w-]+)\)/g,(_,n)=>res(n,mode))};
const parse=(s)=>{s=s.trim();let m=s.match(/^#(\w{6})$/);if(m)return[...[0,2,4].map(i=>parseInt(m[1].slice(i,i+2),16)),1];m=s.match(/^rgb\((\d+) (\d+) (\d+)(?: \/ ([\d.]+))?\)/);return[+m[1],+m[2],+m[3],m[4]===undefined?1:+m[4]]};
const blend=(f,b)=>f.slice(0,3).map((c,i)=>c*f[3]+b[i]*(1-f[3]));
const L=(c)=>{const[r,g,b]=c.map(x=>{x/=255;return x<=.03928?x/12.92:((x+.055)/1.055)**2.4});return .2126*r+.7152*g+.0722*b};
const cr=(a,b)=>{const[x,y]=[L(a),L(b)].sort((p,q)=>q-p);return(x+.05)/(y+.05)};
const pairs=[["text","bg",4.5],["text","surface",4.5],["text","surface-2",4.5],["text-muted","bg",4.5],["text-muted","surface",4.5],["text-muted","surface-2",4.5],["text-muted","primary-soft",4.5],["on-primary","primary",4.5],["on-primary","primary-hover",4.5],["primary","surface",4.5],["primary","bg",4.5],["on-primary-soft","primary-soft",4.5],["accent-text","surface",4.5],["accent-text","accent-soft",4.5],["on-accent","accent",4.5],["danger","surface",4.5],["danger","danger-soft",4.5],["info","surface",4.5],["info","info-soft",4.5],["border-strong","surface",3],["focus","bg",3],["focus","surface",3]];
const out=[];
for(const[mode,label]of[[0,"clair"],[1,"sombre"]]){const bgs=parse(res("--gs-surface",mode));
 for(const[f,b,min]of pairs){const bc=blend(parse(res("--gs-"+b,mode)),parse(res("--gs-bg",mode))),bb=parse(res("--gs-"+b,mode)).slice(0,3);const back=parse(res("--gs-"+b,mode))[3]<1?blend(parse(res("--gs-"+b,mode)),parse(res("--gs-surface",mode))):bb;
  const fg=parse(res("--gs-"+f,mode));const fgc=fg[3]<1?blend(fg,back):fg.slice(0,3);const r=cr(fgc,back);out.push(`${label}\t${f} / ${b}\t${r.toFixed(2)}\t>=${min}\t${r>=min?"OK":"ECHEC"}`)}}
fs.writeFileSync(new URL("./contrastes.txt",import.meta.url),out.join("\n")+"\n");
console.log(out.join("\n"));

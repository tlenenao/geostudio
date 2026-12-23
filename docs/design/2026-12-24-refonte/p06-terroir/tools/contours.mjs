// Génère le <symbol> SVG de courbes de niveau (marching squares) — sortie : stdout
const W=800,H=500,N=130,M=Math.round(N*H/W),cx=W/N,cy=H/M;
const bumps=[[.25,.35,.18,1],[.72,.3,.22,.9],[.55,.75,.2,.8],[.1,.85,.15,.6],[.92,.8,.14,.7]];
const f=(x,y)=>{let v=0;for(const[a,b,s,h]of bumps)v+=h*Math.exp(-((x-a)**2+((y-b)*.7)**2)/(2*s*s));
 return v+.05*Math.sin(x*14+y*6)+.04*Math.sin(y*19-x*5);};
const g=[];for(let j=0;j<=M;j++){g.push([]);for(let i=0;i<=N;i++)g[j].push(f(i/N,j/M));}
const out=[];
for(let L=0.12;L<1.6;L+=0.1){
 const segs=[];const P=(i0,j0,i1,j1)=>{const a=g[j0][i0],b=g[j1][i1],t=(L-a)/(b-a);return[(i0+(i1-i0)*t)*cx,(j0+(j1-j0)*t)*cy];};
 for(let j=0;j<M;j++)for(let i=0;i<N;i++){
  const a=g[j][i]>L,b=g[j][i+1]>L,c=g[j+1][i+1]>L,d=g[j+1][i]>L,k=a*8+b*4+c*2+d*1;
  const T=()=>P(i,j,i+1,j),R=()=>P(i+1,j,i+1,j+1),B=()=>P(i,j+1,i+1,j+1),Lf=()=>P(i,j,i,j+1);
  const m={1:[Lf,B],2:[B,R],3:[Lf,R],4:[T,R],5:[T,Lf,B,R],6:[T,B],7:[T,Lf],8:[T,Lf],9:[T,B],10:[T,R,Lf,B],11:[T,R],12:[Lf,R],13:[B,R],14:[Lf,B]}[k];
  if(!m)continue;for(let s=0;s<m.length;s+=2)segs.push([m[s](),m[s+1]()]);
 }
 // chaînage
 const key=p=>p[0].toFixed(1)+","+p[1].toFixed(1);const map=new Map();
 segs.forEach((s,idx)=>{for(const e of[0,1]){const k=key(s[e]);(map.get(k)||map.set(k,[]).get(k)).push([idx,e]);}});
 const used=new Set();
 for(let idx=0;idx<segs.length;idx++){if(used.has(idx))continue;used.add(idx);
  let line=[segs[idx][0],segs[idx][1]];
  for(const dir of[1,0]){for(;;){const end=dir?line[line.length-1]:line[0];const c=(map.get(key(end))||[]).find(([q])=>!used.has(q));if(!c)break;used.add(c[0]);const o=segs[c[0]][1-c[1]];dir?line.push(o):line.unshift(o);}}
  const pts=line;
  if(pts.length<4)continue;
  out.push("M"+pts.map(p=>p[0].toFixed(1)+" "+p[1].toFixed(1)).join("L"));
 }
}
process.stdout.write(`<symbol id="contours" viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid slice"><path d="${out.join("")}" fill="none" stroke="currentColor" stroke-width="1.2" stroke-linejoin="round" vector-effect="non-scaling-stroke"/></symbol>`);

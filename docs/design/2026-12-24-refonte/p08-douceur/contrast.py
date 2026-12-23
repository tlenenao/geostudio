# Mesure WCAG 2.x des paires de tokens.css (clair/sombre). Usage : python3 contrast.py
import re
css=open('tokens.css').read()
tok={}
for k,v in re.findall(r'--([\w-]+):\s*([^;]+);',css): tok[k]=v.strip()
def res(name,i):
    v=tok[name]
    m=re.match(r'light-dark\((#\w+|rgba?\([^)]*\)),(#\w+|rgba?\([^)]*\))\)',v)
    if m: v=m.group(1+i)
    if v.startswith('var('): return res(v[4:-1],i)
    return v
def lum(h):
    h=h.lstrip('#'); c=[int(h[j:j+2],16)/255 for j in (0,2,4)]
    c=[x/12.92 if x<=.03928 else ((x+.055)/1.055)**2.4 for x in c]; return .2126*c[0]+.7152*c[1]+.0722*c[2]
def cr(a,b):
    x,y=sorted([lum(a),lum(b)],reverse=True); return (x+.05)/(y+.05)
pairs=[ # (fg,bg,seuil,usage)
('text','bg',4.5,'texte courant / fond'),('text','surface',4.5,'texte / carte'),('text','surface-2',4.5,'texte / surface 2'),('text','bg-well',4.5,'texte / creux'),
('text-muted','bg',4.5,'texte atténué / fond'),('text-muted','surface',4.5,'texte atténué / carte'),('text-muted','bg-well',4.5,'texte atténué / creux (recherche)'),
('lav-on','lav-fill',4.5,'bouton primaire'),('lav-on','lav-fill-hover',4.5,'bouton primaire (survol)'),('lav-strong','surface',4.5,'liens / icônes sur carte'),
('peach-ink','peach-soft',4.5,'pêche'),('mint-ink','mint-soft',4.5,'menthe'),('sky-ink','sky-soft',4.5,'ciel'),('lav-ink','lav-soft',4.5,'lavande (puce active)'),
('peach-ink','surface',4.5,'encre pêche / carte'),('danger-ink','danger-soft',4.5,'danger'),
('border-strong','bg',3,'bordure de champ / fond (non-texte)'),('border-strong','surface',3,'bordure de champ / carte'),
('border-strong','bg',3,'bordure de champ / fond (non-texte)'),('border-strong','surface',3,'bordure de champ / carte'),
('focus-color','bg',3,'anneau de focus / fond'),('focus-color','surface',3,'anneau de focus / carte'),('focus-color','bg-well',3,'anneau de focus / creux'),
('peach-solid','surface',3,'barres/pastille pêche (non-texte)'),('mint-solid','surface',3,'menthe solide'),('sky-solid','surface',3,'ciel solide'),('lav-solid','surface',3,'lavande solide'),
('map-point','map-land',3,'points carte'),('map-label','map-land',4.5,'étiquettes carte'),('map-label','map-z1',4.5,'étiquette sur zone pêche'),('map-flood','map-water',1.5,'(info) contour inondable'),
('surface','peach-solid',3,'coche sur pastille pêche'),('surface','mint-solid',3,'coche menthe'),
]
pairs=list(dict.fromkeys(pairs))
fails=0;out=[]
for i,th in enumerate(['clair','sombre']):
    for fg,bg,t,u in pairs:
        r=cr(res(fg,i),res(bg,i)); ok=r>=t; fails+=(not ok)
        out.append(f"| {th} | {u} | `{fg}` {res(fg,i)} / `{bg}` {res(bg,i)} | {r:.2f} | {t} | {'OK' if ok else 'ECHEC'} |")
print('\n'.join(out)); print('échecs:',fails)

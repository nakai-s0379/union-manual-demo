import io, json, os, random, urllib.request
from PIL import Image, ImageDraw, ImageCms
SITE='https://www.artunion.co.jp/imgs'
items=[l.rstrip('\n').split('\t',1) for l in open('img/manifest.txt',encoding='utf-8') if '\t' in l]
random.seed(1)
pick=[i for i in items if i[1].startswith('T7000x15D000ZHoP') or i[1].startswith('T7000x5D921SZW')]
pick+=random.sample([i for i in items if i[0]=='item'],4)+random.sample([i for i in items if i[0]=='size'],4)
def desc(O):
    try: return ImageCms.getProfileDescription(ImageCms.ImageCmsProfile(io.BytesIO(O.info['icc_profile']))).strip() if O.info.get('icc_profile') else ''
    except Exception as e: return 'icc-unreadable'
os.makedirs('cmp',exist_ok=True); rows=[]
def get(d,n): return urllib.request.urlopen(urllib.request.Request(SITE+'/'+d+'/'+urllib.request.quote(n),headers={'User-Agent':'cmp'}),timeout=40).read()
for d,n in pick:
    raw=get(d,n); O=Image.open(io.BytesIO(raw)); print(n,'mode',O.mode,'icc',len(O.info.get('icc_profile') or b''), desc(O)); o=O.convert('RGB'); w=Image.open(f'img/{d}/l/{n}.webp').convert('RGB')
    t=Image.open(f'img/{d}/t/{n}.webp')
    rows.append(dict(dir=d,name=n,orig_px=o.size,orig_kb=round(len(raw)/1024,1),l_px=w.size,l_kb=round(os.path.getsize(f'img/{d}/l/{n}.webp')/1024,1),t_px=t.size,t_kb=round(os.path.getsize(f'img/{d}/t/{n}.webp')/1024,1)))
    # 同じ表示サイズにそろえて並べる（左=元画像、右=軽量版）
    W=min(o.width,w.width,1200); oo=o.copy(); oo.thumbnail((W,W)); ww=w.copy(); ww.thumbnail((W,W))
    c=Image.new('RGB',(oo.width+ww.width+30,max(oo.height,ww.height)+40),'white'); c.paste(oo,(0,40)); c.paste(ww,(oo.width+30,40))
    dr=ImageDraw.Draw(c); dr.text((5,5),f'ORIGINAL {o.size} {rows[-1]["orig_kb"]}KB',fill='black'); dr.text((oo.width+35,5),f'WEBP {w.size} {rows[-1]["l_kb"]}KB',fill='black')
    c.save(f'cmp/{d}_{n}.png')
    # 等倍の中央切り抜き
    cx,cy=w.width//2,w.height//2; s=min(300,w.width//2,w.height//2)
    ob=o.resize(w.size,Image.LANCZOS) if o.size!=w.size else o
    a=ob.crop((cx-s,cy-s,cx+s,cy+s)); b=w.crop((cx-s,cy-s,cx+s,cy+s))
    z=Image.new('RGB',(4*s+20,2*s),'white'); z.paste(a,(0,0)); z.paste(b,(2*s+20,0)); z.save(f'cmp/zoom_{d}_{n}.png')
# 元画像のサイズ傾向（ランダム120枚）
st={'item':[], 'size':[]}
for d,n in random.sample(items,120):
    try:
        raw=get(d,n); im=Image.open(io.BytesIO(raw)); st[d].append((len(raw),im.size))
    except Exception as e: pass
summ={d:dict(n=len(v),avg_kb=round(sum(x[0] for x in v)/len(v)/1024,1),max_px=max(max(x[1]) for x in v),min_px=min(max(x[1]) for x in v),avg_long=round(sum(max(x[1]) for x in v)/len(v))) for d,v in st.items() if v}
json.dump(dict(samples=rows,originals=summ),open('cmp/result.json','w'),ensure_ascii=False,indent=1); print(json.dumps(dict(samples=rows,originals=summ),ensure_ascii=False,indent=1))

"""公式サイト(artunion.co.jp)の製品画像・寸法図から軽量WebPを作る（GitHub Actionsで毎日実行）。

- img/manifest.txt に「item<TAB>ファイル名」「size<TAB>ファイル名」を1行ずつ
- 出力: img/<dir>/t/<名前>.webp（一覧用・幅320px） / img/<dir>/l/<名前>.webp（詳細用・長辺1200px）
- 公式サイト側で画像が更新されたら（ETag / Last-Modified が変われば）作り直す
- 公式サイトから消えた画像は軽量版も消す（ページは公式サイトの元画像に自動で戻る）
"""
import concurrent.futures as cf, io, json, os, sys, time, urllib.request, urllib.error
from PIL import Image, ImageCms

VERSION = 2  # 変換方法を変えたら上げる（全画像を作り直す）
SRGB = ImageCms.createProfile('sRGB')

SITE = 'https://www.artunion.co.jp/imgs'
ROOT = 'img'
STATE = os.path.join(ROOT, 'state.json')
SIZES = {'t': (320, 320, 82), 'l': (1200, 1200, 90)}
UA = 'union-manual-portal-image-sync/1.0'

def load_manifest():
    out = []
    with open(os.path.join(ROOT, 'manifest.txt'), encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line and '\t' in line:
                d, n = line.split('\t', 1); out.append((d, n))
    return out

def outpath(d, size, name):
    return os.path.join(ROOT, d, size, name + '.webp')

def work(item, prev):
    d, name = item
    key = d + '/' + name
    url = SITE + '/' + d + '/' + urllib.request.quote(name)
    have = all(os.path.exists(outpath(d, s, name)) for s in SIZES) and bool(prev) and prev.get('v') == VERSION
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    if have and prev:
        if prev.get('etag'): req.add_header('If-None-Match', prev['etag'])
        if prev.get('lm'): req.add_header('If-Modified-Since', prev['lm'])
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                data = r.read(); etag = r.headers.get('ETag'); lm = r.headers.get('Last-Modified')
            break
        except urllib.error.HTTPError as e:
            if e.code == 304: return key, prev, 'same'
            if e.code == 404: return key, None, 'gone'
            if attempt == 2: return key, prev, 'error %s' % e.code
        except Exception as e:
            if attempt == 2: return key, prev, 'error %s' % e
        time.sleep(2 * (attempt + 1))
    try:
        im = Image.open(io.BytesIO(data)); im.load()
        icc = im.info.get('icc_profile')
        if icc:  # 埋め込みカラープロファイル（Adobe RGB等）をsRGBに変換して色ずれを防ぐ
            try:
                src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
                if im.mode not in ('RGB', 'RGBA', 'CMYK'): im = im.convert('RGB')
                im = ImageCms.profileToProfile(im, src, SRGB, renderingIntent=0, outputMode='RGB' if im.mode != 'RGBA' else 'RGBA')
            except Exception:
                pass
        if im.mode in ('P', 'LA', 'RGBA'):
            im = im.convert('RGBA'); bg = Image.new('RGB', im.size, (255, 255, 255)); bg.paste(im, mask=im.split()[-1]); im = bg
        elif im.mode != 'RGB':
            im = im.convert('RGB')
        for s, (w, h, qual) in SIZES.items():
            c = im.copy(); c.thumbnail((w, h), Image.LANCZOS)
            p = outpath(d, s, name); os.makedirs(os.path.dirname(p), exist_ok=True)
            c.save(p, 'WEBP', quality=qual, method=6, icc_profile=ImageCms.ImageCmsProfile(SRGB).tobytes())
    except Exception as e:
        return key, prev, 'error convert %s' % e
    return key, {'etag': etag, 'lm': lm, 'v': VERSION}, 'new' if not os.path.exists(outpath(d, 't', name)) else 'updated'

def main():
    items = load_manifest()
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    stats = {}; new_state = {}
    with cf.ThreadPoolExecutor(max_workers=int(os.environ.get('WORKERS', '8'))) as ex:
        futs = [ex.submit(work, it, state.get(it[0] + '/' + it[1])) for it in items]
        for i, f in enumerate(cf.as_completed(futs), 1):
            key, st, res = f.result()
            k = res.split()[0]; stats[k] = stats.get(k, 0) + 1
            if k == 'error' and stats[k] <= 20: print(key, res)
            if st and k != 'gone': new_state[key] = st
            if k == 'gone':
                d, n = key.split('/', 1)
                for s in SIZES:
                    p = outpath(d, s, n)
                    if os.path.exists(p): os.remove(p)
            if i % 500 == 0: print(i, '/', len(items), stats, flush=True)
    # マニフェストから外れた画像の軽量版を削除
    keep = {outpath(d, s, n) for d, n in items for s in SIZES}
    for d in ('item', 'size'):
        for s in SIZES:
            folder = os.path.join(ROOT, d, s)
            if os.path.isdir(folder):
                for fn in os.listdir(folder):
                    p = os.path.join(folder, fn)
                    if p not in keep: os.remove(p); stats['removed'] = stats.get('removed', 0) + 1
    json.dump(new_state, open(STATE, 'w'), ensure_ascii=False, sort_keys=True, indent=0)
    print('done', stats)
    if stats.get('error', 0) > len(items) * 0.5: sys.exit('公式サイトの画像を半分以上取得できませんでした')

if __name__ == '__main__':
    main()

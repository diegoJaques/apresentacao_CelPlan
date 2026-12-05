#!/usr/bin/env python3
"""Fase 0: baixa LiDAR de SP (AWS, laz-m3dc-pmsp) e os produtos de IA prontos para as áreas de teste.
Passos (numa pasta de trabalho com areas_teste.json):
  python3 baixar_dados.py laz && python3 rasterizar.py && python3 baixar_dados.py produtos \
    && python3 depth_anything.py && python3 avaliar.py
(rodar dentro de uma pasta de trabalho; lê areas_teste.json)"""
import json, os, glob, time, requests, numpy as np, rasterio
from rasterio.warp import reproject, Resampling
from shapely.geometry import shape, box
from pyproj import Transformer
B = 'https://laz-m3dc-pmsp.s3.sa-east-1.amazonaws.com/'


def baixar_laz():
  S = json.load(open('areas_teste.json'))
  json.dump(S, open('sites.json', 'w'))  # nome usado por avaliar.py
  os.makedirs('r1m', exist_ok=True)
  for t in sorted({t for s in S.values() for t in s['tiles']}):
    if not os.path.exists('laz_' + t):
        for i in range(4):
            try:
                r = requests.get(B + t, timeout=900); r.raise_for_status()
                open('laz_' + t, 'wb').write(r.content); break
            except Exception:
                time.sleep(5 * (i + 1))
    print('LAZ', t)

def produtos():
    r = requests.get('https://storage.googleapis.com/storage/v1/b/open-buildings-temporal-data/o',
                     params={'prefix': 'v1/manifests/', 'maxResults': 5000}).json()['items']
    srcs = []
    for it in r:
        if '_EPSG_32723_2017' not in it['name']:
            continue
        d = requests.get('https://storage.googleapis.com/open-buildings-temporal-data/' + it['name']).json()
        for s in d['tilesets'][0]['sources']:
            a = s['affineTransform']
            srcs.append((a['translateX'], a['translateY'] - 12500, a['translateX'] + 12500, a['translateY'],
                         d['uriPrefix'].replace('gs://', 'https://storage.googleapis.com/') + s['uris'][0]))
    mt = requests.get('https://dataforgood-fb-data.s3.amazonaws.com/forests/v1/alsgedi_global_v6_float/tiles.geojson').json()['features']
    tll = Transformer.from_crs(31983, 4326, always_xy=True)
    for f in sorted(glob.glob('r1m/MDS_color_*[0-9].tif')):
        t = f[4:-4]
        with rasterio.open(f) as ref:
            T, H, W, b = ref.transform, ref.height, ref.width, ref.bounds
        def warp(href, band, res, nodata=None):
            out = np.full((H, W), np.nan, 'float32')
            with rasterio.open(href) as src:
                reproject(rasterio.band(src, band), out, dst_transform=T, dst_crs='EPSG:31983', resampling=res,
                          src_nodata=nodata if nodata is not None else src.nodata, dst_nodata=np.nan)
            return out
        obh = np.full((H, W), np.nan, 'float32'); obp = obh.copy()
        for x0, y0, x1, y1, u in srcs:
            if x0 < b.right and x1 > b.left and y0 < b.top and y1 > b.bottom:
                for band, arr in [(2, obh), (3, obp)]:
                    o = warp('/vsicurl/' + u, band, Resampling.average, nodata=-99); m = ~np.isnan(o); arr[m] = o[m]
        lo0, la0 = tll.transform(b.left, b.bottom); lo1, la1 = tll.transform(b.right, b.top)
        chm = np.full((H, W), np.nan, 'float32')
        for ft in mt:
            if shape(ft['geometry']).intersects(box(lo0, la0, lo1, la1)):
                o = warp(f"/vsicurl/https://dataforgood-fb-data.s3.amazonaws.com/forests/v1/alsgedi_global_v6_float/chm/{ft['properties']['tile']}.tif", 1, Resampling.bilinear)
                m = ~np.isnan(o); chm[m] = o[m]
        np.savez_compressed(f'r1m/{t}_produtos.npz', obh=obh, obp=obp, chm=chm)
        print('produtos', t)

if __name__ == '__main__':
    import sys
    {'laz': baixar_laz, 'produtos': produtos}[sys.argv[1] if len(sys.argv) > 1 else 'laz']()

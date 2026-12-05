#!/usr/bin/env python3
"""Morfologia (clutter) com altura de objetos estimada por IA, a partir de imagem.

Junta, numa grade UTM de 5 m:
  - Google Open Buildings 2.5D Temporal (altura e presença de edificações, inferidas por IA
    a partir de Sentinel-2; ano 2023, grade de 0,5 m)
  - Meta/WRI Global Canopy Height (altura de vegetação a ~1 m, inferida por IA a partir de
    uma única imagem de alta resolução)
  - Sentinel-2 L2A recente (classes: água, solo exposto/mineração, vegetação)
  - Copernicus DEM GLO-30 (terreno, para sombreamento e uso no planejamento)

Uso:  python3 gerar_morfologia.py --lat -18.90 --lon -43.42 --oeste 3000 --leste 4000 \
          --sul 6800 --norte 6800 --saida saida/
Dependências: pip install rasterio pystac-client pyproj numpy scipy matplotlib requests
"""
import argparse, csv, json, os

import numpy as np
import rasterio
import requests
from pyproj import Transformer
from pystac_client import Client
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject

OB = "https://storage.googleapis.com/open-buildings-temporal-data"
META_CHM = "https://dataforgood-fb-data.s3.amazonaws.com/forests/v1/alsgedi_global_v6_float"
CLASSES = {
    1: ("Água / lagoa de rejeitos", (30, 110, 200)),
    2: ("Mineração / solo exposto", (200, 120, 60)),
    3: ("Estrutura industrial alta (>=12 m)", (220, 20, 60)),
    4: ("Edificação baixa (<12 m)", (255, 170, 0)),
    5: ("Floresta alta (>=12 m)", (0, 90, 30)),
    6: ("Mata média (5-12 m)", (40, 150, 60)),
    7: ("Arbustiva / cerrado (1,5-5 m)", (150, 200, 90)),
    8: ("Campo / pastagem (<1,5 m)", (235, 230, 160)),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lat", type=float, default=-18.90)
    ap.add_argument("--lon", type=float, default=-43.42)
    ap.add_argument("--oeste", type=int, default=3000, help="metros a oeste do centro")
    ap.add_argument("--leste", type=int, default=4000)
    ap.add_argument("--sul", type=int, default=6800)
    ap.add_argument("--norte", type=int, default=6800)
    ap.add_argument("--res", type=int, default=5, help="resolução de saída (m)")
    ap.add_argument("--ano-predios", default="2023")
    ap.add_argument("--periodo-s2", default="2025-05-01/2025-10-31", help="estação seca")
    ap.add_argument("--saida", default="saida")
    a = ap.parse_args()
    os.makedirs(a.saida, exist_ok=True)

    zone = int((a.lon + 180) // 6) + 1
    epsg = (32700 if a.lat < 0 else 32600) + zone
    crs = f"EPSG:{epsg}"
    cx, cy = Transformer.from_crs(4326, epsg, always_xy=True).transform(a.lon, a.lat)
    X0, X1 = round(cx - a.oeste), round(cx + a.leste)
    Y0, Y1 = round(cy - a.sul), round(cy + a.norte)
    R = a.res
    W, H = (X1 - X0) // R, (Y1 - Y0) // R
    T = from_origin(X0, Y1, R, R)

    def warp(href, band=1, res=Resampling.bilinear, nodata=None):
        with rasterio.open(href) as src:
            out = np.full((H, W), np.nan, "float32")
            reproject(rasterio.band(src, band), out, dst_transform=T, dst_crs=crs,
                      resampling=res, src_nodata=nodata if nodata is not None else src.nodata,
                      dst_nodata=np.nan)
        return out

    # 1) Edificações: Open Buildings 2.5D
    print("Open Buildings 2.5D…")
    man = requests.get("https://storage.googleapis.com/storage/v1/b/open-buildings-temporal-data/o",
        params={"prefix": "v1/manifests/", "maxResults": 5000}).json()["items"]
    bh = np.full((H, W), np.nan, "float32"); bp = bh.copy()
    for it in man:
        if f"_EPSG_{epsg}_{a.ano_predios}" not in it["name"]:
            continue
        d = requests.get(f"{OB}/{it['name']}").json()
        prefix = d["uriPrefix"].replace("gs://open-buildings-temporal-data", OB)
        for s in d["tilesets"][0]["sources"]:
            t = s["affineTransform"]
            x0, y1 = t["translateX"], t["translateY"]
            x1 = x0 + s["dimensions"]["width"] * t["scaleX"]
            y0 = y1 + s["dimensions"]["height"] * t["scaleY"]
            if not (x0 < X1 and x1 > X0 and y0 < Y1 and y1 > Y0):
                continue
            u = "/vsicurl/" + prefix + s["uris"][0]
            for band, arr, rs in [(2, bh, Resampling.max), (3, bp, Resampling.average)]:
                o = warp(u, band, rs, nodata=-99)
                m = ~np.isnan(o)
                arr[m] = np.where(np.isnan(arr[m]), o[m], np.fmax(arr[m], o[m]))

    # 2) Vegetação: Meta Canopy Height (tile por quadkey)
    print("Meta Canopy Height…")
    from shapely.geometry import Point, shape
    tiles = requests.get(f"{META_CHM}/tiles.geojson").json()["features"]
    lo0, la0 = Transformer.from_crs(epsg, 4326, always_xy=True).transform(X0, Y0)
    lo1, la1 = Transformer.from_crs(epsg, 4326, always_xy=True).transform(X1, Y1)
    from shapely.geometry import box
    aoi = box(lo0, la0, lo1, la1)
    chm = np.full((H, W), np.nan, "float32")
    for f in tiles:
        if shape(f["geometry"]).intersects(aoi):
            o = warp(f"/vsicurl/{META_CHM}/chm/{f['properties']['tile']}.tif", 1, Resampling.average)
            m = ~np.isnan(o); chm[m] = o[m]

    # 3) Terreno: Copernicus GLO-30
    print("Copernicus DEM…")
    dem = np.full((H, W), np.nan, "float32")
    for la in range(int(np.floor(la0)), int(np.floor(la1)) + 1):
        for lo in range(int(np.floor(lo0)), int(np.floor(lo1)) + 1):
            ns = f"{'N' if la >= 0 else 'S'}{abs(la):02d}"; ew = f"{'E' if lo >= 0 else 'W'}{abs(lo):03d}"
            n = f"Copernicus_DSM_COG_10_{ns}_00_{ew}_00_DEM"
            try:
                o = warp(f"/vsicurl/https://copernicus-dem-30m.s3.amazonaws.com/{n}/{n}.tif")
                m = ~np.isnan(o); dem[m] = o[m]
            except rasterio.errors.RasterioIOError:
                pass

    # 4) Imagem recente: Sentinel-2 L2A menos nublada da estação seca
    print("Sentinel-2…")
    cat = Client.open("https://earth-search.aws.element84.com/v1")
    its = sorted(cat.search(collections=["sentinel-2-l2a"],
                            intersects={"type": "Point", "coordinates": [a.lon, a.lat]},
                            datetime=a.periodo_s2, query={"eo:cloud_cover": {"lt": 5}},
                            max_items=40).items(), key=lambda i: i.properties["eo:cloud_cover"])
    it = its[0]
    S = {b: warp("/vsicurl/" + it.assets[b].href, 1,
                 Resampling.nearest if b == "scl" else Resampling.bilinear)
         for b in ["blue", "green", "red", "nir", "swir16", "scl"]}
    ndvi = (S["nir"] - S["red"]) / (S["nir"] + S["red"] + 1e-6)
    mndwi = (S["green"] - S["swir16"]) / (S["green"] + S["swir16"] + 1e-6)

    # 5) Regras de classificação + altura por pixel
    bare = ndvi < 0.25
    chm2 = np.where(bare, 0, np.nan_to_num(chm))  # mata derrubada depois da foto da IA vira 0
    cls = np.full((H, W), 8, "uint8"); hgt = chm2.astype("float32")
    cls[chm2 >= 1.5] = 7; cls[chm2 >= 5] = 6; cls[chm2 >= 12] = 5
    cls[bare] = 2; hgt[bare] = 0
    water = (mndwi > 0.1) | (S["scl"] == 6); cls[water] = 1; hgt[water] = 0
    b = (bp > 0.5) & ~water
    cls[b & (bh < 12)] = 4; cls[b & (bh >= 12)] = 3; hgt[b] = bh[b]

    prof = dict(driver="GTiff", width=W, height=H, crs=crs, transform=T, compress="deflate")
    with rasterio.open(f"{a.saida}/morfologia_classes_{R}m.tif", "w", count=1, dtype="uint8", nodata=0, **prof) as d:
        d.write(cls, 1); d.write_colormap(1, {k: c + (255,) for k, (_, c) in CLASSES.items()})
    with rasterio.open(f"{a.saida}/altura_objetos_{R}m.tif", "w", count=1, dtype="float32", **prof) as d:
        d.write(hgt, 1)
    with rasterio.open(f"{a.saida}/terreno_copernicus_dem_{R}m.tif", "w", count=1, dtype="float32", **prof) as d:
        d.write(dem, 1)
    qml = ('<qgis><pipe><rasterrenderer type="paletted" band="1"><colorPalette>'
           + "".join(f'<paletteEntry value="{k}" color="#{c[0]:02x}{c[1]:02x}{c[2]:02x}" label="{n}" alpha="255"/>'
                     for k, (n, c) in CLASSES.items())
           + "</colorPalette></rasterrenderer></pipe></qgis>")
    open(f"{a.saida}/morfologia_classes_{R}m.qml", "w").write(qml)

    stats = []
    for k, (n, _) in CLASSES.items():
        m = cls == k
        stats.append(dict(codigo=k, classe=n, area_km2=round(m.sum() * R * R / 1e6, 2),
                          pct=round(100 * m.mean(), 1),
                          altura_media_m=round(float(hgt[m].mean()), 1) if m.any() else 0,
                          altura_p90_m=round(float(np.percentile(hgt[m], 90)), 1) if m.any() else 0))
    with open(f"{a.saida}/legenda_estatisticas.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(stats[0])); w.writeheader(); w.writerows(stats)
    json.dump(dict(sentinel2=it.id, data_s2=it.properties["datetime"], epsg=epsg, res_m=R,
                   bounds_utm=[X0, Y0, X1, Y1]), open(f"{a.saida}/metadados.json", "w"), indent=1)

    figuras(a.saida, S, cls, hgt, dem, it.properties["datetime"][:10])
    for s in stats:
        print(s)


def figuras(saida, S, cls, hgt, dem, data):
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LightSource, ListedColormap
    from matplotlib.patches import Patch
    rgb = np.clip(np.dstack([S["red"], S["green"], S["blue"]]) / 2200, 0, 1) ** 0.8
    cmap = ListedColormap([[0, 0, 0, 0]] + [np.array(c) / 255 for _, c in CLASSES.values()])
    hs = LightSource(315, 40).hillshade(np.nan_to_num(dem), vert_exag=3, dx=5, dy=5)
    fig, ax = plt.subplots(1, 3, figsize=(18, 12))
    ax[0].imshow(rgb); ax[0].set_title(f"Sentinel-2 · {data}", fontsize=13)
    ax[1].imshow(hs, cmap="gray"); ax[1].imshow(cls, cmap=cmap, vmin=0, vmax=8, interpolation="nearest", alpha=0.85)
    ax[1].set_title("Morfologia (clutter)", fontsize=13)
    ax[1].legend(handles=[Patch(color=np.array(c) / 255, label=n) for n, c in CLASSES.values()],
                 loc="lower left", fontsize=8.5, framealpha=0.9)
    ax[2].imshow(hs, cmap="gray")
    im = ax[2].imshow(np.ma.masked_where(hgt < 0.5, hgt), cmap="viridis", vmin=0, vmax=30)
    ax[2].set_title("Altura dos objetos estimada por IA (m)", fontsize=13)
    plt.colorbar(im, ax=ax[2], fraction=0.04, label="metros acima do solo")
    for x in ax:
        x.set_xticks([]); x.set_yticks([])
    fig.suptitle("Morfologia com altura estimada por IA", fontsize=15)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    fig.savefig(f"{saida}/mapa_geral.png", dpi=110)


if __name__ == "__main__":
    main()

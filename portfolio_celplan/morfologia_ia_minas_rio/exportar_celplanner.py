#!/usr/bin/env python3
"""Exporta a saída de gerar_morfologia.py num pacote para importar no CelPlanner.

O formato nativo do CelPlanner é proprietário (documentado só internamente na CelPlan).
Este script gera os formatos de intercâmbio raster mais aceitos pelos conversores de
ferramentas de RF, já no esquema do CelPlanner: até 4 camadas de topografia e 4 de
morfologia, com ALTURA POR PIXEL (não tabela de altura por classe).

Camadas geradas (mesma grade, mesmo canto, mesma resolução):
  topografia/      terreno (m, int16)
  morfologia/      código de classe (uint8) + menu.txt (código -> nome)
  altura_morfologia/ altura do objeto acima do solo (m, int16)

Cada camada sai em 3 formatos:
  - BIL binário com cabeçalho .hdr (ESRI/GDAL EHdr) + .prj + .blw (world file)
  - ESRI ASCII Grid (.asc + .prj)
  - GeoTIFF
e um index.txt no estilo "arquivo  x_min  x_max  y_min  y_max  resolução".

Uso: python3 exportar_celplanner.py --entrada saida --saida pacote_celplanner [--epsg 31983]
"""
import argparse, csv, json, os, shutil

import numpy as np
import rasterio
from rasterio.crs import CRS

CAMADAS = [
    ("topografia", "terreno_copernicus_dem_{r}m.tif", "int16", -9999),
    ("morfologia", "morfologia_classes_{r}m.tif", "uint8", 0),
    ("altura_morfologia", "altura_objetos_{r}m.tif", "int16", -9999),
]

# Sugestão de equivalência com as classes usuais de morfologia de RF (ajustar ao
# esquema de classes adotado no projeto CelPlanner do cliente).
MAPA_RF = {
    1: ("Água / lagoa de rejeitos", "Water"),
    2: ("Mineração / solo exposto", "Open / Bare soil (mining)"),
    3: ("Estrutura industrial alta (>=12 m)", "Industrial"),
    4: ("Edificação baixa (<12 m)", "Suburban / Low buildings"),
    5: ("Floresta alta (>=12 m)", "Forest"),
    6: ("Mata média (5-12 m)", "Medium vegetation"),
    7: ("Arbustiva / cerrado (1,5-5 m)", "Low vegetation"),
    8: ("Campo / pastagem (<1,5 m)", "Open / Grassland"),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--entrada", default="saida")
    ap.add_argument("--saida", default="pacote_celplanner")
    ap.add_argument("--res", type=int, default=5)
    ap.add_argument("--epsg", type=int, default=31983,
                    help="31983 = SIRGAS 2000 / UTM 23S (padrão Brasil, ~idêntico ao WGS84 UTM 23S)")
    a = ap.parse_args()
    if os.path.exists(a.saida):
        shutil.rmtree(a.saida)
    crs = CRS.from_epsg(a.epsg)
    resumo = []
    for nome, arq, dtype, nodata in CAMADAS:
        with rasterio.open(os.path.join(a.entrada, arq.format(r=a.res))) as src:
            arr = src.read(1).astype("float64")
            T = src.transform
            cmap = src.colormap(1) if nome == "morfologia" else None
        arr = np.where(np.isnan(arr), nodata, np.round(arr)).astype(dtype)
        H, W = arr.shape
        R = T.a
        x0, y1 = T.c, T.f
        x1, y0 = x0 + W * R, y1 - H * R
        d = os.path.join(a.saida, nome)
        os.makedirs(d)
        base = f"{nome}_{a.res}m"
        prof = dict(width=W, height=H, count=1, dtype=dtype, crs=crs, transform=T, nodata=nodata)
        with rasterio.open(f"{d}/{base}.tif", "w", driver="GTiff", compress="deflate", **prof) as o:
            o.write(arr, 1)
            if cmap:
                o.write_colormap(1, cmap)
        with rasterio.open(f"{d}/{base}.bil", "w", driver="EHdr", **prof) as o:
            o.write(arr, 1)
        with rasterio.open(f"{d}/{base}.asc", "w", driver="AAIGrid", **prof) as o:
            o.write(arr, 1)
        # world file explícito (centro do pixel superior esquerdo)
        open(f"{d}/{base}.blw", "w").write(f"{R}\n0\n0\n{-R}\n{x0 + R / 2}\n{y1 - R / 2}\n")
        open(f"{d}/index.txt", "w").write(f"{base}.bil {x0:.0f} {x1:.0f} {y0:.0f} {y1:.0f} {R:.0f}\n")
        open(f"{d}/projection.txt", "w").write(crs.to_wkt() + "\n")
        if nome == "morfologia":
            with open(f"{d}/menu.txt", "w") as f:
                for k, (pt, en) in MAPA_RF.items():
                    f.write(f"{k} {pt}\n")
        resumo.append(dict(camada=nome, arquivo=base, tipo=dtype, nodata=nodata, colunas=W, linhas=H,
                           resolucao_m=R, x_min=round(x0), x_max=round(x1), y_min=round(y0), y_max=round(y1),
                           min=int(arr[arr != nodata].min()), max=int(arr[arr != nodata].max())))
    with open(f"{a.saida}/tabela_classes.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["codigo", "classe", "equivalente_RF_sugerido", "altura"])
        for k, (pt, en) in MAPA_RF.items():
            w.writerow([k, pt, en, "por pixel (camada altura_morfologia)"])
    with open(f"{a.saida}/resumo_camadas.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(resumo[0]))
        w.writeheader(); w.writerows(resumo)
    json.dump(dict(epsg=a.epsg, crs=crs.to_string(), camadas=resumo), open(f"{a.saida}/metadados.json", "w"), indent=1)
    for r in resumo:
        print(r)


if __name__ == "__main__":
    main()

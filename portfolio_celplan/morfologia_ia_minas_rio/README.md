# Morfologia com altura estimada por IA — Complexo Minas-Rio (Anglo American)

Prova de conceito: gerar morfologia (*clutter*) **com altura dos objetos** a partir de imagens,
sem LiDAR e sem levantamento em campo. Área: 7 × 13,6 km em Conceição do Mato Dentro / Alvorada de Minas (MG).

## Fontes (todas abertas)
| Camada | Fonte | Como a altura é obtida |
|---|---|---|
| Altura de edificações | Google **Open Buildings 2.5D Temporal** (2023, grade 0,5 m) | IA que estima altura a partir de imagens Sentinel-2 |
| Altura de vegetação | Meta/WRI **Global Canopy Height** (~1 m) | IA de estimativa monocular (uma única imagem de alta resolução) |
| Classes atuais | **Sentinel-2 L2A** 08/08/2025 (10 m) | NDVI / MNDWI (água, solo exposto/mineração, vegetação) |
| Terreno | **Copernicus DEM GLO-30** | Radar TanDEM-X (2011–2015) |

## Saídas (`saida/`, UTM 23S – EPSG:32723, 5 m)
- `morfologia_classes_5m.tif` + `.qml` (estilo QGIS): 8 classes
- `altura_objetos_5m.tif`: altura acima do solo (m) por pixel
- `terreno_copernicus_dem_5m.tif`: terreno
- `legenda_estatisticas.csv`, `mapa_geral.png`, `mapa_zoom_planta.png`

## Limitações (ler antes de usar em projeto)
- **Datas diferentes**: prédios 2023, vegetação da IA da Meta (imagens ~2018–2020), classes 2025.
  Onde a imagem de 2025 mostra solo exposto, a altura da vegetação é zerada (mata suprimida pela lavra).
- **Terreno de 2011–2015**: a cava aprofundou e as pilhas cresceram desde então. Para RF em área de lavra,
  pedir à mineradora o levantamento topográfico/drone mais recente.
- Pilhas de estéril, bancadas e taludes **não** entram como "objeto": são relevo.
- Alturas de 40–79 m na planta de beneficiamento (≈ -18,875 / -43,432) são plausíveis para o concentrador,
  mas devem ser conferidas.
- Precisão típica dessas IAs: alguns metros por objeto. Serve para *clutter* de RF (5–30 m), não para cadastro.

## Rodar para outra área
```bash
pip install rasterio pystac-client pyproj numpy scipy shapely matplotlib requests
python3 gerar_morfologia.py --lat -20.12 --lon -43.95 --oeste 3000 --leste 3000 --sul 3000 --norte 3000 --saida saida_nova
```

# Fase 0 — Altura por IA vs. LiDAR de São Paulo (2017)

Pergunta: **as alturas por IA que já existem prontas são boas o bastante para morfologia de RF, ou vale treinar um modelo próprio?**

## Dados
- **Verdade:** LiDAR da Prefeitura de SP, maio–jul/2017, ~17 pts/m², pontos classificados (solo, vegetação, edificação, água) e **coloridos com a ortofoto**.
  Bucket público AWS `laz-m3dc-pmsp` (sa-east-1), 5.534 quadrículas, 194 GB, SIRGAS 2000 / UTM 23S. Licença declarada: GPLv3 (confirmar uso comercial com o jurídico).
  O antigo servidor de download do GeoSampa saiu do ar; o AWS e o OpenTopography (DOI 10.5069/G9NV9GD1) são os caminhos atuais.
- **Testados:**
  1. Google **Open Buildings 2.5D** ano **2017** (mesmo ano do LiDAR): altura de edificação.
  2. **Meta Canopy Height** (imagens ~2019): altura de vegetação.
  3. **Combinado** (o que usamos no Minas-Rio): prédio do Google onde há prédio, Meta no resto.
  4. **Depth Anything V2 Small** sem ajuste, na ortofoto extraída dos próprios pontos, com 1 reta de calibração global.
- **10 ambientes, 11 quadrículas (~3,4 km²)**: centro denso (Paulista), centro histórico (Sé), torres novas (Leopoldina),
  residencial (V. Prudente, Jaguaré), favela (Paraisópolis), industrial/logístico (CEAGESP), mata (Parque do Estado),
  ferrovia (Lapa), rodovia+ferrovia+rio (Marginal Pinheiros/Linha 9).
- Métrica principal: erro médio absoluto (MAE) da altura média em **células de 5 m** (escala de RF).

## Resultados
![erro](resultados/erro_por_ambiente.png)

| Ambiente | MAE combinado | Prédio Google (MAE / viés) | Vegetação Meta (viés) | Recall de prédios |
|---|---|---|---|---|
| Rodovia + ferrovia (Pinheiros) | **1,9 m** | 2,3 / -0,5 | -7,1 | 0,65 |
| Industrial / logístico (CEAGESP) | **2,5 m** | 2,5 / +1,5 | -7,5 | 0,86 |
| Favela (Paraisópolis) | **2,6 m** | 2,2 / +0,1 | -6,1 | 0,80 |
| Ferrovia (Lapa) | **2,6 m** | 2,3 / -0,1 | -6,2 | 0,80 |
| Residencial (V. Prudente) | **2,8 m** | 2,3 / +0,3 | -9,1 | 0,78 |
| Casas (Jaguaré) | 3,2 m | 2,3 / +0,4 | -7,0 | 0,71 |
| Mata (Parque do Estado) | 4,0 m | 3,1 / +2,7 | -4,5 | 0,92 |
| Torres novas (Leopoldina) | 4,8 m | 4,7 / +0,7 | -7,8 | 0,71 |
| Centro histórico (Sé) | 8,7 m | 11,0 / -2,2 | -10,7 | 0,58 |
| Centro denso (Paulista) | **9,5 m** | 11,3 / -1,0 | -10,5 | 0,55 |

Erro de prédio por faixa de altura (Google, todos os ambientes): **0–10 m: ~2 m**, 10–30 m: 3–9 m,
30–60 m: 10–18 m, **acima de 60 m: 11–19 m, subestimando 8–14 m**. Precisão da detecção de prédios: 0,91–0,97.

![visual](resultados/comparacao_visual.png)

## Conclusões
1. **Até ~4 andares (casas, favela, galpões, faixa de rodovia/ferrovia) a IA pronta já atinge ≤ 3 m.** Treinar modelo próprio para esses ambientes traz ganho pequeno.
2. **Verticalização é o buraco:** prédios > 30 m erram 10–19 m e somem ~45% dos prédios no centro (recall 0,55). É ali que um modelo próprio paga.
3. **Árvore urbana não existe para o Meta:** mediana de 0,8–1,5 m onde o LiDAR mede 11–14 m (na mata fechada o viés cai para ~-2 a -4,5 m). Isso afeta RF em bairro arborizado.
4. **Modelo genérico sem ajuste não serve:** o Depth Anything ficou com R² ≈ 0 e erro maior que a IA pronta em todos os ambientes. Ajuste fino é obrigatório.
5. **A base de treino já está pronta e alinhada:** os pontos do LiDAR são coloridos, então cada quadrícula gera o par **imagem RGB + altura** do mesmo voo, sem problema de data.
   1.629 km² ≈ 6 mil recortes de 512 px a 1 m, ou ~25 mil a 0,5 m.
6. **Não testado aqui:** mineração e estruturas industriais altas (chaminés, silos), que não existem nas quadrículas de SP. Para isso, usar LiDAR HD da França na fase 1.

## Decisão: **seguir para a fase 1, com foco definido**
- Treinar (T4) para **prédios > 30 m e árvore urbana**, onde o ganho potencial é de 5–10 m de erro.
- Nos demais ambientes, manter Google + Meta e medir se o modelo próprio ao menos empata.
- Meta de sucesso da fase 2: centro denso ≤ 5 m e árvore urbana com viés ≤ 2 m, sem piorar os ambientes de baixa altura.

## Limitações desta avaliação
- 11 quadrículas (~3,4 km²): amostra pequena, mas cobre os ambientes-alvo.
- Meta ~2019 vs LiDAR 2017; Google 2.5D é do mesmo ano.
- MDT interpolado do solo classificado (grade 4 m), o que dá ±0,5 m em terreno acidentado.
- A ortofoto não é verdadeira (prédios altos "deitam"); isso afeta só o teste do Depth Anything.

## Reproduzir
```bash
pip install "laspy[lazrs]" rasterio scipy pyproj shapely requests pandas matplotlib torch transformers
python3 baixar_dados.py laz && python3 rasterizar.py && python3 baixar_dados.py produtos \
  && python3 depth_anything.py && python3 avaliar.py
```
Roda em CPU em ~10 min (11 quadrículas, ~330 MB).

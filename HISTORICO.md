# Muro de gabião: estado do trabalho (22/12/2026)

## Pronto
- `gabiao/caso.py`: leitura e conferência das entradas (campo que falta vira erro).
- `gabiao/calculo.py`: Coulomb no dorso retilíneo, tombamento, deslizamento, tensão na base, e em cada junta
  tombamento, deslizamento, pressão lateral e junta entre blocos (telas). `python testes/teste_calculo.py`: 13 testes.
  As verificações das juntas reproduzem os percentuais do exemplo publicado na ajuda do GEO5 (Demo01).
- `gabiao/geo5/modelo.py`: XML do perfil. O Gabion recebeu solos, camadas, sobrecarga e a configuração Brasil por
  Sheeting Check > Copy data > Gabion > Paste data into new project.

## Mapa da tela do Gabion (GEO5 2024, extensão .gga)
- Menu Input, posição por {DOWN}: Project 1, Settings 2, Material 3, Geometry 4, Profile 5, Soils 6, Assign 7,
  Foundation 8, Terrain 9, Water 10, Surcharge 11, FF resistance 12, Applied forces 13, Earthquake 14, Stage settings 15.
- Material > Add: `TGE_Dlg_1_Material`, campos de cima para baixo: nome, γ, φ, c, Rt, v, Rs.
- Geometry: Gabion slope α no alto; Add abre `TGE_Dlg_1_Blok` (lista do material, que começa com "(not assigned)";
  campos b, h, a). O projeto novo já traz 3 blocos sem material: é preciso apagá-los, senão a análise dá erro.
- Stage settings: 2ª lista = "Pressure determination on the back of the wall" (posição 1 = straight back of the wall).
- Settings: "Consider the minimum pressure" veio marcado, k = 0,20.

## Interface e memória
Servidor local (`gabiao/servidor.py`, porta 8793), `interface/`, `gabiao/fluxo.py`, `gabiao/memoria.py` e
`gabiao/desenho.py` prontos e testados sem o GEO5, com todos os terrenos e formas de muro.

## Falta
1. `gabiao/geo5/gabion.py`: testar o preenchimento, ler o relatório, uma análise de Dimensioning por junta, terrenos quebrados.
2. `gabiao/conferir.py`: comparar com o GEO5 (peso do solo entre os degraus, pressão mínima k, dorso nas juntas, μ, γf e
   os fatores de segurança da configuração Brasil).

Fora do escopo por ora: nível d'água atrás do muro, malha estendida (Mesh extension), resistência na frente e
estabilidade global.

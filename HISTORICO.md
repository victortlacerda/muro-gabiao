# Muro de gabião: estado do trabalho (22/12/2026)

## Pronto
- `gabiao/caso.py`: leitura e conferência das entradas (campo que falta vira erro).
- `gabiao/calculo.py`: Coulomb no dorso retilíneo, tombamento, deslizamento, tensão na base, e em cada junta
  tombamento, deslizamento, pressão lateral e junta entre blocos (telas). `python testes/teste_calculo.py`: 16 testes.
  As verificações das juntas reproduzem os percentuais do exemplo publicado na ajuda do GEO5 (Demo01).
- `gabiao/geo5/modelo.py`: XML do perfil. O Gabion recebeu solos, camadas, sobrecarga e a configuração Brasil por
  Sheeting Check > Copy data > Gabion > Paste data into new project.

## GEO5
Mapa da tela, regras medidas e diferenças que restam: `GEO5.md`.

## Interface e memória
Servidor local (`gabiao/servidor.py`, porta 8793), `interface/`, `gabiao/fluxo.py`, `gabiao/memoria.py` e
`gabiao/desenho.py` prontos e testados sem o GEO5, com todos os terrenos e formas de muro.

## Falta
1. Medir a redução pelo recuo do bloco com outro φ.
2. Achar por que o GEO5 dá um pouco mais de empuxo que a envoltória nos dois taludes com berma.
3. Comparar o terreno descendo e o poligonal com o GEO5.

Fora do escopo por ora: nível d'água atrás do muro, malha estendida (Mesh extension), resistência na frente e
estabilidade global.

# Muro de gabião: estado do trabalho (22/12/2026)

## Pronto
- `gabiao/caso.py`: leitura e conferência das entradas (campo que falta vira erro).
- `gabiao/calculo.py`: Coulomb no dorso retilíneo, tombamento, deslizamento, tensão na base, e em cada junta
  tombamento, deslizamento, pressão lateral e junta entre blocos (telas). `python testes/teste_calculo.py`: 18 testes.
  As verificações das juntas reproduzem os percentuais do exemplo publicado na ajuda do GEO5 (Demo01).
- `gabiao/geo5/modelo.py`: XML do perfil. O Gabion recebeu solos, camadas, sobrecarga e a configuração Brasil por
  Sheeting Check > Copy data > Gabion > Paste data into new project.

## GEO5
Mapa da tela, regras medidas e diferenças que restam: `GEO5.md`.

## Interface e memória
Servidor local (`gabiao/servidor.py`, porta 8793), `interface/`, `gabiao/fluxo.py`, `gabiao/memoria.py` e
`gabiao/desenho.py` prontos. De ponta a ponta com o GEO5 em 22/12/2026: os três exemplos de `exemplos/`.

## Falta
1. Comparar o terreno poligonal com ponto alto (sobe e depois desce) com o GEO5.

Fora do escopo por ora: nível d'água atrás do muro, malha estendida (Mesh extension), resistência na frente e
estabilidade global.

## Programa do PLAXIS 2D (25/12/2026)
`PROGRAMA_PLAXIS.bat`, porta 8797. Quatro casos rodados no PLAXIS real; resultados e limites em `PLAXIS.md`.

## Otimizador (26/12/2026)
Aba opcional nos dois programas (`gabiao/otimizador/`). A ruptura sob a base usa `plaxis/plano.py`: recusa os muros antigos de `testes/casos`, que passavam no
cálculo manual e deram ΣMsf 1,087 e 1,355 no PLAXIS. As opções que ele gera ainda não foram rodadas no PLAXIS nem no GEO5.

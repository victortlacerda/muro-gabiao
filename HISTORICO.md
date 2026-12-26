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
cálculo manual e deram ΣMsf 1,087 e 1,355 no PLAXIS. Duas opções do exemplo de 6 m rodadas nos programas reais:

| Opção | Menor FS estimado sob a base | ΣMsf no PLAXIS 2D | GEO5 |
|---|---|---|---|
| econômica | 1,55 | 1,537 | todas as verificações atendem |
| equilibrada | 1,68 | 1,711 | todas as verificações atendem |

No GEO5, juntas e empuxos iguais ao cálculo próprio; o FS da base difere até 1,6 %, pela faixa do bloco 1 que o Gabion não pesa (`GEO5.md`).

## Botão "Verificar estabilidade global" (26/12/2026)
Só no programa do GEO5. Módulo `slide_global/` copiado sem mudança do muro-gravidade; adaptador em `gabiao/para_slide.py`. Testado no Slide 6.0 real: o botão
abriu o modelo do exemplo de 6 m, o Compute rodou na janela, e outros 14 modelos foram calculados pelo `aslidew.exe` (sem janela).

| Caso, superfícies sob o muro | Bishop, circular | GLE, circular | GLE, não circular |
|---|---|---|---|
| exemplo_6m | 1,99 | 1,99 | 1,82 |
| exemplo_berma | 1,98 | 1,98 | 1,85 |
| exemplo_degraus_frente | 1,94 | 1,95 | 1,85 |
| otimizador, econômica | 1,99 | 1,99 | 1,75 |
| otimizador, equilibrada | 2,26 | 2,26 | 1,99 |

* No círculo crítico, o Bishop do Slide fica de 0,0 a 0,3 % acima do refeito à parte com os dados do arquivo (também com NA e terra na frente).
* A busca não circular deu FS menor em todos os casos: rode as duas.
* "Só a pedra" com "todas" as superfícies acha uma casca de centímetros na face (FS 0,14), sem sentido físico com a tela; a janela avisa.

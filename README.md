# Muro de gabião · GEO5 2024 Gabion

Dê dois cliques em `PROGRAMA_GEO5.bat`: a interface abre no navegador (http://127.0.0.1:8793).

Pronto:

* cálculo próprio (`gabiao/calculo.py`): empuxo de Coulomb no dorso retilíneo, pressão mínima, tombamento, deslizamento,
  excentricidade e tensão na base; em cada junta, tombamento, deslizamento, pressão lateral nas telas e união dos blocos;
* formas de muro por figura (degraus atrás, na frente, dos dois lados, retangular) e tabela livre de blocos;
* configurações de terreno por figura: horizontal, taludes, berma, descendo e poligonal por pontos;
* vista 3D que gira com o mouse, seção com as forças, diagrama de tensões e memória de cálculo no formato ABNT.

O botão "Calcular no GEO5" monta o muro no Gabion, traz o relatório e as telas e compara com o cálculo próprio na memória. Usa o
mouse e o teclado: não mexa no computador durante os cerca de 2 minutos da rodada, e deixe a tela desbloqueada. Regras e diferenças em `GEO5.md`.

Não incluído no cálculo: água atrás do muro, malha estendida (Mesh extension) e resistência do solo na frente. A estabilidade global é feita no Slide.

O botão "Verificar estabilidade global" monta o modelo do Slide 6.0 com a geometria, os solos, o nível d'água e as cargas do caso e o abre
pronto para calcular. Antes, mostra o que falta informar. O corpo de gabiões entra como Mohr-Coulomb (φ da pedra e coesão calculada da tela), só com
a pedra, ou sem poder ser atravessado, à escolha. O módulo é a pasta `slide_global/`, igual em todos os muros; `gabiao/para_slide.py` leva os dados deste
programa a ele. O modelo fica em `resultados/`. Teste sem o Slide: `python testes/teste_slide.py`.

Uso sem a interface: `python programa_geo5.py --caso exemplos/exemplo_6m.json --so-calculo`.
Testes: `python testes/teste_calculo.py`. Dependências: `pip install -r requirements.txt`.

## Programa do PLAXIS 2D

Dê dois cliques em `PROGRAMA_PLAXIS.bat` (http://127.0.0.1:8797). É independente do programa acima: usa a mesma forma de muro,
os mesmos terrenos e os mesmos arquivos de caso, com os campos do PLAXIS a mais. Digite a senha do servidor de scripts, clique em
"Abrir o PLAXIS" e depois em "Calcular no PLAXIS e gerar memória". O programa começa um projeto novo no PLAXIS aberto.

* Modelo em etapas: terreno da base (Gravity loading), blocos com o reaterro, talude, sobrecarga e Safety, com Interface na base,
  nas juntas e nas costas.
* Resultados: ΣMsf, deslocamento da face, e as verificações de base, juntas, telas e união com as forças lidas nas Interfaces.
* Não incluído: corte provisório no terreno natural, água, sismo; o tombamento não tem FS próprio (excentricidade e ΣMsf).

Sem a interface: `python programa_plaxis.py --caso exemplos/exemplo_6m.json` (`--so-calculo` não usa o PLAXIS).
Testes sem o PLAXIS: `python testes/teste_plaxis.py`. No PLAXIS real: `python testes/reais/plaxis_real.py`.
Mapa do código e regras: `PLAXIS.md`.

## Otimizador (aba opcional nos dois programas)

Módulo separado: `gabiao/otimizador/` e `interface/otimizador.js`. Sem abrir a aba, o programa funciona igual.

Você define as faixas (altura da caixa, base, topo, avanço na frente, degrau da frente e α). O programa monta os muros, verifica cada um e
mostra a fronteira entre consumo e folga, com três destaques: econômica (menor consumo), equilibrada (onde gastar mais deixa de render) e
conservadora (maior folga). "Usar este muro" leva a opção escolhida para a aba Muro. O relatório da comparação abre em outra página.

* Folga = menor valor de (obtido / exigido − 1) entre todas as verificações. Equilibrada: ponto da fronteira mais afastado da reta entre as pontas.
* Verifica o cálculo manual e, com c e tan φ divididos pelo mesmo fator, a ruptura do solo sob a base, as juntas e o plano que corta os gabiões.
* Não verifica: ruptura profunda (estabilidade global), camada fraca abaixo da camada da base, deslocamentos, água e sismo. Confirme o muro escolhido na
  análise completa.
* Um só material no muro todo; cada muro tem caixas de uma só altura. Limite de 4.000 muros por busca. Testes: `python testes/teste_otimizador.py`.

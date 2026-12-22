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

Não incluído: água atrás do muro, malha estendida (Mesh extension), resistência do solo na frente e estabilidade global.

Uso sem a interface: `python programa_geo5.py --caso exemplos/exemplo_6m.json --so-calculo`.
Testes: `python testes/teste_calculo.py`. Dependências: `pip install -r requirements.txt`.

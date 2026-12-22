# GEO5 2024 Gabion: o que o programa faz e o que foi medido

Caminho: Sheeting Check importa o XML do perfil, `Edit > Copy data`, e o Gabion recebe com `Edit > Paste data into new
project` (solos, camadas, sobrecarga e a configuração Brasil). O resto é digitado na tela (`gabiao/geo5/gabion.py`).

## Tela
- Menu Input, posição por {DOWN}: Settings 2, Material 3, Geometry 4, Foundation 8, Terrain 9, Stage settings 15.
  Menu Analysis: Verification 1, Bearing cap. 2, Dimensioning 3.
- Geometry: o projeto novo traz 3 blocos e o GEO5 não deixa menos de 2. O programa apaga o terceiro, edita os dois de
  baixo ("Edit No. n") e acrescenta os outros. Clicar numa linha já marcada
  desmarca a linha, e só o clique real do mouse marca (o clique por mensagem não).
- Bearing cap.: os campos só ficam ativos depois que o quadro Verification foi aberto.
- Dimensioning: uma análise por junta (botão "+"); sem isso o relatório traz só a junta 1.
- Terrain: figura 2 (talude sem fim, 1:s) ou figura 11 (pontos; z negativo sobe).
- A digitação precisa da tela do Windows ativa: com a tela bloqueada, dá "There is no active desktop".

## Regras medidas nos relatórios (testes em `testes/ref`)
- Dorso retilíneo: o peso do solo entre os degraus e a reta não entra.
- Pressão mínima: vale para a componente horizontal do solo, máx(σa·cos(δ + α); k·σz); a vertical fica a de Coulomb.
- Sobrecarga: Ka·q inteiro, mesmo onde manda a pressão mínima.
- Juntas: σ = η·N/(B − 2e) + γ·h·cos α/2, com e só para a frente; η = 1 − a/(h·tan φ) para o recuo a do bloco de cima
  (medido com φ = 35° e 40°); Fs = T·h·cos α/Dtotal; γf = 1,50 na configuração Brasil.
- Configuração Brasil: SFo 1,50; SFs 1,30; SFb 1,50; SFn 1,50; e/d 0,333.
- Terreno com quebras: envoltória das retas de cada trecho.
- Talude, berma e talude (o terreno já sobe na crista): do início da faixa em que manda a berma até o fim da faixa em que manda
  o segundo talude, a tensão do solo é uma linha reta e a sobrecarga usa o Ka do segundo talude. Deduzido de 18 seções de três
  muros; não está na ajuda do GEO5. Em terreno que começa plano, um caso do Gravity Wall segue a envoltória comum.

## Diferenças que restam
- Dois taludes com berma: iguais até 1% (muros medidos), menos quando o segundo talude só alcança o pé da seção calculada; aí a
  sobrecarga ficou até 7% e o empuxo do solo até 2% acima do GEO5, a favor da segurança.
- Trecho de terreno mais íngreme que φ: no caso medido, o cálculo próprio ficou 8% acima do GEO5, a favor da segurança.
- Talude, berma e talude com os dois taludes de mesma inclinação: num caso do Gravity Wall (φ 30°, δ 0, H 6 m, 1:2) o GEO5 não fez
  a ligação por reta: 141,5 kN/m, contra 146,9 deste programa e 143,0 da envoltória. O programa mantém a ligação, a favor da segurança.
  Com o segundo talude mais suave (cerca de 25° e 20°, H 6 m, dorso vertical, δ 0, q 0), o Gravity Wall deu 146,5 kN/m, contra
  147,3 da ligação e 143,4 da envoltória. Ou seja, o GEO5 parece ligar por reta só quando o segundo talude é mais suave. Segundo
  talude mais íngreme que o primeiro: sem medição. (Medições do app do muro de gravidade, 22/12/2026.)
- Terreno que desce logo atrás do muro com degraus atrás: conferido com a cunha de tentativa de Coulomb (24 casos, até 2%); a
  terra sobre os degraus entra na altura, porque o dorso de cálculo sai da crista. Não comparado com o GEO5 nesse formato.

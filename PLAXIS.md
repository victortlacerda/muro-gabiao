# PLAXIS 2D: como o modelo é montado e lido

Código em `gabiao/plaxis/`: `entrada.py` (campos e conferência), `modelo.py` (geometria e API), `extrair.py` (Output),
`verificar.py` (contas com as forças lidas), `memoria.py`, `desenho.py`, `fluxo.py`, `servidor.py`.

- Eixos iguais aos de `calculo.py`. Initial phase só com o terreno abaixo da base, sempre com Gravity loading (o fundo é inclinado).
- Cada bloco e cada faixa de reaterro é um polígono próprio, ativado na sua fase.
- Gabião em Mohr-Coulomb: φ da pedra e c'ref = c + cr, com cr da tela (Bathurst e Rajagopal, 1993; Grodecki, 2025). O teste
  reproduz o valor do artigo (50 kPa). Com c = 0 a face vertical não fica de pé.
- Interfaces com Material mode Custom. Costas: φi = δ, ci = Rinter·c', Ei = Rinter²·E', Rinter = tan δ/tan φ'. Base: solo da base ou
  ψ e a informados. Juntas: tan φj = Rinter·tan φ da pedra.
- N, H e e da base e das juntas saem da integral de σ'n e τ nas Interfaces. O sinal de τ depende da orientação da Interface: vale o que
  equilibra a tensão normal lida nas costas.
- R/σ, telas (Rs) e união (Rt) são contas do programa com essas forças; o PLAXIS não as faz.

## Achados no PLAXIS real (24/12/2026, exemplo de 6 m; resultado ainda não validado)

- Clusters e Interfaces vizinhos precisam usar os mesmos vértices: 0,05 mm de fresta deixava a Interface no vazio (LogInfo 111).
- LogInfo 103 na sobrecarga ("Load advancement procedure fails"): a fase é refeita com Arc-length control Off e Max load fraction per step 0,02.
- ΣMsf 0,96 com o Tension cut-off padrão (σt = 0) no gabião. Lido dos arquivos de passo: juntas com T/(N·tan φ) de 0,25 a 0,35,
  sem deslize, e cerca de 30% dos pontos dos blocos 1 a 5 plastificados, em geral por tração. O gabião passou a ter σt = mín(Rt/d; c/tan φ).
  Falta rodar de novo para confirmar que era essa a causa.

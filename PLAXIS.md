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

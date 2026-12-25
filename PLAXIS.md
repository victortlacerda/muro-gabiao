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

## Conferido no PLAXIS 2D 2024.2 real (25/12/2026)

| Caso | ΣMsf no PLAXIS | Plano inclinado (`plano.py`) | Como rompe |
|---|---|---|---|
| `exemplo_6m` | 1,087 | 1,09 | plano que corta os gabiões de baixo, da frente às costas |
| `exemplo_degraus_frente` | 1,355 | 1,46 | o muro inteiro escorrega na base (o plano dos gabiões não governa) |
| `exemplo_berma` | rompe na sobrecarga (LogInfo 101) | 0,93 | sem figura: a fase não terminou |
| berma com blocos de 6; 5,5; 4,5; 3,5; 2,5; 1,5 m | 1,18 a 1,22 (oscila) | 1,14 | plano que corta os gabiões |

Equilíbrio do muro com as forças lidas nas Interfaces: a sobra é de no máximo 3% da reação da base.

- As verificações usuais (deslizamento, tombamento, juntas, telas) não testam o plano que corta o próprio gabião; por isso o ΣMsf dá bem menos.
- Com ψ = 0 no gabião (padrão), a resistência cai pelo fator de Davis: no exemplo de 6 m a conta dá 1,09 com ψ = 0 e 1,25 com ψ = φ.
- σt = 0 no gabião (Tension cut-off padrão) dava ΣMsf de 0,93 a 0,96. O gabião usa σt = mín(Rt/d; c/tan φ).
- Clusters e Interfaces vizinhos precisam usar os mesmos vértices: 0,05 mm de fresta deixava a Interface no vazio (LogInfo 111).
- LogInfo 101 e 111 são ruptura do solo. LogInfo 103 ("Load advancement procedure fails") é parada numérica: a fase é refeita com
  Arc-length control Off e Max load fraction per step 0,02.
- No Output, a leitura pede o último passo da fase; pedida pela fase, vem o passo que estiver carregado. Cada figura recebe a escala do próprio passo.
- Disco: até cerca de 200 MB por caso, com 100 passos na Safety e 40 guardados.

Sem rodada real: gabião elástico, terra na frente, base com atrito e coesão informados, malha diferente de Medium, muro com 2 ou mais materiais.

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

## Conferido no PLAXIS 2D 2024.2 real (25/12/2026; berma e degraus de novo em 02/01/2027)

| Caso | ΣMsf no PLAXIS | Plano dos gabiões | Fundação | Junta mais fraca | Como rompe |
|---|---|---|---|---|---|
| `exemplos/exemplo_6m` | 1,576 | 1,82 | 1,55 | 1,60 | fundação sob a ponta da base |
| `exemplos/exemplo_berma` | 1,692 | 2,08 | 1,54 | 1,55 | fundação sob a ponta da base |
| `exemplos/exemplo_degraus_frente` | 1,73 com o muro andando; 1,613 no fim | 2,03 | 1,64 | 1,46 | os blocos acima da base avançam com a cunha de solo |

O menor dos três valores ficou de 2% a 16% abaixo do ΣMsf da ruptura do muro nestes casos (contas em `plano.py`). Formas anteriores, que não atendiam:

| Caso | ΣMsf no PLAXIS | Plano dos gabiões | Fundação | O que mandou |
|---|---|---|---|---|
| `testes/casos/exemplo_6m` (caixas de 1,00 m, base 3,5 m) | 1,087 | 1,09 | 1,21 | plano que corta os gabiões |
| o mesmo, com caixas de 0,50 m | 1,220 | 1,54 | 1,21 | fundação |
| `testes/casos/exemplo_degraus_frente` (base 3,5 m) | 1,355 | 1,46 | 1,21 | o muro inteiro escorrega na base |
| `testes/casos/exemplo_berma` (talude de 25°) | rompe na sobrecarga (LogInfo 101) | 0,93 | 1,17 | gabiões |
| berma com base de 5,0 m e talude de 25° | pico de 1,35, depois 1,24 a 1,30 | 1,59 | 1,24 | o talude: tan 30°/tan 25° = 1,24 |
| berma com base de 7,0 m, talude de 18° e topo de 1,0 m | 1,450 | 1,81 | 1,54 | o topo escorrega na junta (conta: 1,28) |

Equilíbrio do muro com as forças lidas nas Interfaces: a sobra é de no máximo 3% da reação da base.

- As verificações usuais (deslizamento, tombamento, juntas, telas) não testam o plano que corta o próprio gabião; por isso o ΣMsf dá bem menos.
- Com ψ = 0 no gabião (padrão), a resistência cai pelo fator de Davis: no exemplo de 6 m a conta dá 1,09 com ψ = 0 e 1,25 com ψ = φ.
- Sobrecarga em trecho inclinado: o PLAXIS conta a Line load por metro da linha, e q é por metro na horizontal; `modelo.qy` usa −q·cos β por trecho.
  Os casos com talude da segunda tabela foram rodados com qy = −q cheio (até 26/12/2026): carga maior no talude (6,4% a 20°, 10,3% a 25°), a favor da
  segurança. Com a correção, o exemplo da berma passou de 1,687 para 1,692.
- Exemplo dos degraus: com 100 passos a Safety terminou com o código 110 (precisão do último passo, ΣMsf 1,724). Com 150, a curva ficou em 1,72 a 1,73 até 26 cm
  de movimento do topo; depois a ruptura passou para o canto do talude junto ao topo do muro, sem coesão, e o valor caiu para 1,61. O quadro usa o menor e o
  programa avisa (`verificar._mudou`).
- LogInfo 110 na Safety: o programa recalcula com 1,5 vez os passos, até três vezes, e registra na memória.
- σt = 0 no gabião (Tension cut-off padrão) dava ΣMsf de 0,93 a 0,96. O gabião usa σt = mín(Rt/d; c/tan φ).
- Clusters e Interfaces vizinhos precisam usar os mesmos vértices: 0,05 mm de fresta deixava a Interface no vazio (LogInfo 111).
- LogInfo 101 e 111 são ruptura do solo. LogInfo 103 ("Load advancement procedure fails") é parada numérica: a fase é refeita com
  Arc-length control Off e Max load fraction per step 0,02.
- No Output, a leitura pede o último passo da fase; pedida pela fase, vem o passo que estiver carregado. Cada figura recebe a escala do próprio passo.
- Disco: até cerca de 200 MB por caso, com 100 passos na Safety e 40 guardados.

Sem rodada real: gabião elástico, terra na frente, base com atrito e coesão informados, malha diferente de Medium, muro com 2 ou mais materiais.

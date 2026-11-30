# Camadas e mesa

**Approved**: 2026-11-28 - user: "aprovado"
**Settled mid-build:** none
**Review:** sent at 3a655e6
**Fix pass:** done - rótulos e prévia 3D só arredondam quando a exportação usará o Bambu Studio (executável, processo e filamento), com teste; prévia 3D refeita na hora com a aba aberta ao trocar processo ganhou teste e só reconstrói quando a camada muda; aviso no singular "(1 camada)". Não mudou: casa decimal do total da prévia 3D (comportamento anterior)

## Problem

A base e o relevo pedidos raramente são múltiplos da altura de camada do processo, e o fatiador arredonda
cada um do seu jeito: com camada 0,2 mm, base 10 + relevo 0,5 imprime 10,6 (relevo 0,6); base 2 + relevo 0,3
imprime 2,2 (relevo 0,2); base 1,1 + relevo 0,2 imprime 1,2 no total. Relevo 0,1 dá 2 trocas para 4 cores: a
cor some sem aviso. Quem imprime só descobre a altura real depois de imprimir (`.specs/melhorias-impressao.md`,
item 4, medido em 2026-11-24).

O projeto sai sempre com `curr_bed_type = Cool Plate` (gcode `M190 S35`), embora o padrão de todas as
impressoras Bambu instaladas seja `Textured PEI Plate` (65 °C com PLA Basic na A1) e a A1 mini nem aceite a
Cool Plate. Quem usa outra mesa imprime com a temperatura errada ou precisa trocar no Bambu Studio a cada
projeto (item 7, medido).

Quando isto entrar: o usuário vê ao lado da base e do relevo a altura que será impressa e quantas camadas ela
tem, o modelo e a prévia 3D já saem com essa altura, e o projeto sai com a mesa escolhida, com padrão da
impressora.

## Shape

Reusa `PresetDB.resolve` para ler camada e mesa e o caminho de erros/avisos de `pipeline.Result` do item 3; não
duplica a leitura de presets na GUI. As regras (arredondar, mínimo de 1 camada, mesas aceitas, padrão, filamento
sem temperatura) ficam em `params`/`bambu`/`pipeline`, que os testes de `tests/` alcançam sem Qt.

1. GUI ou CLI entra com `Params` (como digitado), impressora, processo, filamento e mesa -> `pipeline.BambuChoice` (exists) ganha `plate`
2. `params` (exists) - função nova arredonda `base_mm`/`relief_mm` à camada do processo (`initial_layer_print_height` + k × `layer_height`; relevo n × `layer_height`, n ≥ 1) e devolve as alturas, o número de camadas e o motivo de erro
3. `pipeline.export` (exists) - aplica o arredondamento antes de `geometry.build_parts` quando há preset; avisa em `Result.warnings` quando muda; relevo de 0 camadas levanta `ValueError`; sem Bambu Studio usa o digitado
4. `bambu.PresetDB` (exists) - lê as mesas aceitas e a padrão no modelo da impressora (`printer_model` → `default_bed_type`, `not_support_bed_type`) e a temperatura do filamento para cada mesa
5. `bambu.patch_project` (exists) - grava `curr_bed_type`; `pipeline` põe em `Result.errors` filamento com temperatura 0 para a mesa (projeto mantido)
6. `preview3d.build` (exists) - recebe os `Params` já arredondados pela GUI; a GUI refaz a prévia 3D ao trocar processo
7. out: `<nome>.3mf` com as alturas arredondadas e `curr_bed_type`; `.i2b` (door 1) guarda a mesa; `QSettings` guarda a última mesa

```mermaid
flowchart LR
    A["1. GUI / CLI (exists): Params + presets + mesa"] --> B["2. params (exists): arredondar à camada"]
    B -->|0 camadas de relevo| E["3. pipeline.export (exists): ValueError, nada gravado"]
    B --> C["3. pipeline.export (exists): build_parts com alturas arredondadas"]
    D["4. bambu.PresetDB (exists): mesas, padrão, temperaturas"] --> C
    C --> F["5. bambu.patch_project (exists): curr_bed_type"]
    F --> G["7. 3MF + Result.warnings/errors; .i2b (door 1)"]
    B --> H["6. preview3d.build (exists): prévia 3D"]
```

**Changes underneath**

| Front | What changes |
| --- | --- |
| domain | `Params.base_mm`/`relief_mm` continuam sendo o pedido; a altura gerada passa a ser a arredondada quando há preset - `geometry.build_parts` e `preview3d.build` recebem a arredondada |
| stored data | `.i2b` ganha `presets.plate`; arquivo antigo sem a chave abre com a mesa padrão da impressora (AD-003) - nada a migrar |
| readers | rótulos ao lado de base e relevo; prévia 3D; seletor de mesa; log da GUI; saída da CLI |

```mermaid
erDiagram
    Project ||--|| Params : "guarda como digitado"
    Project ||--|| BambuChoice : "presets e mesa"
    BambuChoice }o--|| MachineModel : "printer_model"
```

New: campo `plate` em `BambuChoice` e `Project`; chave `presets.plate` no `.i2b`. One-way constraints: nome da
mesa gravado como o nome do Bambu Studio (door 1).

## Surface

| Route | In | Out | Status | Who |
| --- | --- | --- | --- | --- |
| `python -m img2bambu --plate <nome>` | nome da mesa do Bambu Studio; padrão = `default_bed_type` da impressora | projeto com `curr_bed_type = <nome>` | `0`; `1` com `Erro:` em stderr; `2` (argparse) para mesa que a impressora não aceita | anyone |

## Landing

| One-way door | Literal shape | Alternative rejected |
| --- | --- | --- |
| 1. mesa no `.i2b` | `"presets": {"machine": …, "process": …, "filament": …, "plate": "Textured PEI Plate"}` | nome traduzido ou índice: quebra se o Bambu Studio reordenar ou a tradução mudar, e não é o valor que o 3MF recebe |

- Nothing else in this change is hard to reverse

## Criteria

### S1: altura arredondada à camada, do pipeline à CLI (P1)

Pela CLI, o 3MF e os STLs saem com base e relevo múltiplos da camada do processo, e a saída diz o que mudou.

**Acceptance Criteria**

1. WHEN há preset de processo THEN o sistema SHALL gerar a base com `initial_layer_print_height + k × layer_height` mm, k ≥ 0 o inteiro que deixa o total mais perto do pedido, empate para cima
   - camada 0,2, primeira 0,2: base 10 → 10,0; base 1,1 → 1,2 (empate 1,0/1,2 vai para cima); primeira 0,3, camada 0,2, base 1,0 → 1,1 (empate 0,9/1,1 para cima)
2. WHEN há preset de processo THEN o sistema SHALL gerar o relevo com `n × layer_height` mm, n o inteiro mais próximo de `relief_mm / layer_height`, empate para cima
   - camada 0,2: relevo 0,5 → 0,6 (3 camadas); relevo 0,3 → 0,4 (2 camadas; 0,3/0,2 em ponto flutuante dá 1,4999…); relevo 1,0 → 1,0 (5 camadas)
3. IF o relevo arredondado tem 0 camadas THEN `pipeline.export` SHALL levantar `ValueError` com "Relevo de <v> mm é menor que meia camada (<camada> mm): a cor não seria impressa." e não gravar STL nem 3MF
   - camada 0,48, relevo 0,2 → erro; camada 0,3, relevo 0,2 → 0,3 (1 camada, aceito)
4. WHEN a altura arredondada difere da pedida THEN `pipeline.export` SHALL pôr em `Result.warnings` "Base ajustada à camada de <c> mm: <pedido> → <gerado> mm (<n> camadas)." (e o equivalente "Relevo …"), e nada quando são iguais
5. WHEN não há Bambu Studio ou preset (`choice` ausente) THEN o sistema SHALL gerar base e relevo com os valores digitados, sem aviso de camada
6. WHEN a CLI gera com `--relief 0.5` e o processo `0.20mm Standard @BBL A1` THEN o STL da cor SHALL ter 0,6 mm de altura e a saída SHALL ter a linha `Aviso: Relevo ajustado à camada de 0.2 mm: 0.5 → 0.6 mm (3 camadas).`; IF o relevo tem 0 camadas THEN a CLI SHALL sair com 1 e `Erro:` sem traceback

### S2: alturas na janela (P1)

Na GUI, o usuário vê a altura e as camadas ao lado dos campos e a prévia 3D mostra o que será impresso.

**Acceptance Criteria**

7. WHILE há processo selecionado, WHEN o usuário muda base, relevo ou processo THEN a janela SHALL mostrar ao lado de cada campo "= <gerado> mm, <n> camadas" (vírgula decimal, 2 casas no máximo, sem zeros à direita) com os valores de 1 e 2
8. WHILE não há processo selecionado (sem Bambu Studio ou presets) THEN os rótulos de camadas SHALL ficar vazios
9. IF o relevo tem 0 camadas THEN o rótulo do relevo SHALL mostrar "⚠ menos de meia camada" e "Gerar 3MF" SHALL mostrar o erro do critério 3 (diálogo de erro, como hoje em `export_failed`)
10. WHEN o usuário troca o processo THEN a prévia 3D SHALL ser refeita (na hora, se a aba 3D estiver aberta; senão ao abri-la) com as alturas arredondadas, e a altura total em `describe` SHALL ser a arredondada
11. WHEN o usuário usa Ctrl+Z depois de mudar base ou relevo THEN o rótulo SHALL voltar ao valor anterior (o campo já está no histórico; o rótulo acompanha o campo)

### S3: tipo de mesa no projeto e na CLI (P1)

O 3MF sai com a mesa pedida, com padrão da impressora, e filamento sem temperatura para ela é erro visível.

**Acceptance Criteria**

12. The `PresetDB` SHALL listar as mesas de uma impressora como `Cool Plate`, `Engineering Plate`, `High Temp Plate`, `Textured PEI Plate`, `Supertack Plate` menos as do `not_support_bed_type` do seu `printer_model`, com padrão `default_bed_type` do modelo
    - A1 0.4 → 5 mesas, padrão `Textured PEI Plate`; A1 mini 0.4 → sem `Cool Plate` e `Engineering Plate`; X2D (`not_support` = `Cool Plate`) → sem `Cool Plate`; modelo sem `default_bed_type` → padrão `Textured PEI Plate`; o nome de `not_support` `Smooth PEI Plate / High Temp Plate` remove `High Temp Plate`
13. WHEN o projeto é gerado com a mesa M THEN `Metadata/project_settings.config` SHALL ter `curr_bed_type = M`, e o gcode do `--check` SHALL ter a temperatura da mesa do filamento para M (A1 + PLA Basic + `Textured PEI Plate` → `M190 S65`)
14. IF a temperatura do filamento para a mesa (`cool_plate_temp`, `eng_plate_temp`, `hot_plate_temp`, `textured_plate_temp`, `supertack_plate_temp`) é 0 THEN `pipeline.export` SHALL gravar o projeto e pôr em `Result.errors` "O filamento <nome> não tem temperatura para a mesa <M>: escolha outra mesa ou filamento."
    - `Bambu PETG Basic` + `Cool Plate` → erro, 3MF existe; PLA Basic + `Cool Plate` → sem erro
15. WHEN a CLI roda sem `--plate` THEN a CLI SHALL usar a mesa padrão da impressora
16. IF `--plate X` é uma mesa que a impressora não aceita THEN a CLI SHALL sair com 2 e "mesa não aceita por <impressora>: X. Opções: …"
17. IF a mesa de `BambuChoice` não é aceita pela impressora THEN `pipeline.export` SHALL levantar `ValueError` antes de gravar (proteção para chamadas que não passam pela validação da CLI ou GUI)

### S4: seletor de mesa na janela e no `.i2b` (P1)

O usuário escolhe a mesa no grupo "4. Bambu Studio"; ela volta ao reabrir o programa e o projeto.

**Acceptance Criteria**

18. WHEN o usuário escolhe uma impressora THEN o seletor "Mesa:" (abaixo de "Filamento:") SHALL listar as mesas do critério 12 com os nomes do Bambu Studio e selecionar a padrão, salvo se a mesa atual também for aceita, que é mantida
19. WHEN o usuário escolhe uma mesa e usa "Gerar 3MF" THEN o projeto SHALL sair com essa mesa e ela SHALL ser gravada em `QSettings` (`plate`) e restaurada ao abrir o programa, como impressora/processo/filamento
20. WHEN o usuário salva e reabre um `.i2b` THEN a mesa SHALL voltar; IF o arquivo não tem `presets.plate` THEN SHALL usar a padrão da impressora; IF a mesa do arquivo não é aceita pela impressora atual THEN SHALL usar a padrão e avisar como hoje para presets ausentes
21. WHEN o usuário muda a mesa THEN o título SHALL marcar o projeto como não salvo, como os outros seletores de preset

## Out of scope

| Excluded | Why |
| --- | --- |
| Conferência pelo gcode (item 5) | feature própria depois (user: "4 + 7 agora") |
| Limites pelo bico real (item 6) | feature própria depois (user: "4 + 7 agora") |
| Altura de camada variável / adaptativa | o projeto usa camada única do processo |
| Mesa diferente por placa | o projeto tem uma placa |
| Esconder do seletor as mesas incompatíveis com o filamento | user escolheu "Erro, projeto gravado" |
| Mudar os limites de `LIMITS` (relevo mínimo 0,2) | o mínimo agora é por camada; validação dos mm na CLI já entrou no #19 |

## Assumptions

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Ajustar ou avisar | arredonda ao múltiplo mais próximo, campo como digitado, mostra "= x mm, n camadas", prévia 3D arredondada, aviso no log | user: "Arredonda e mostra (Recomendado)" | y |
| Mínimo de relevo | 1 camada; 0 camadas bloqueia | user: "1 camada, abaixo bloqueia (Recomendado)" | y |
| Sem Bambu Studio | valores digitados, sem camadas | user: "Usa o valor digitado (Recomendado)" | y |
| Filamento sem temperatura para a mesa | erro em `Result.errors`, projeto gravado, CLI sai 1, GUI registra | user: "Erro, projeto gravado (Recomendado)" | y |
| Nomes das mesas | nomes do Bambu Studio na GUI e em `--plate` | user: "Nomes do Bambu Studio (Recomendado)" | y |
| Primeira camada | base conta `initial_layer_print_height` + camadas normais | o fatiador imprime a primeira camada com altura própria | n |
| Empate no arredondamento | para cima (com tolerância de 1e-6 para ponto flutuante) | evita cair para menos material; regra determinística | n |
| Mesa atual ao trocar de impressora | mantida se aceita, senão a padrão | mesmo comportamento dos outros presets | n |
| Valores de `curr_bed_type` | os 5 nomes do critério 12; cada um conferido fatiando na A1 durante o S3 | `not_support_bed_type` usa o rótulo longo `Smooth PEI Plate / High Temp Plate` para `High Temp Plate`; se o CLI recusar um nome, ele sai da lista e isso é avisado | n |

**Open questions:** none - all resolved or logged above.

## Sources

- `.specs/melhorias-impressao.md` itens 4 e 7 - non-binding - user: "faça a leitura do documento … vamos executar as tarefas em P1" - diagnóstico e medições
- presets do Bambu Studio 2.9.1 (Flatpak), modelos `machine/Bambu Lab *.json` - `default_bed_type`, `not_support_bed_type` consultados em 2026-11-28

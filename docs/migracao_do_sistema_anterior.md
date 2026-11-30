# Migração do sistema anterior

Traz para o MayaJus os dados de um escritório que vem de outro sistema jurídico: clientes, contratos, casos, regras
de cobrança, faturas (com os **mesmos números**), notas fiscais, pagadores e despesas.

O importador pode rodar quantas vezes for preciso: o que já entrou não entra de novo. Ele **só acrescenta**; nada do
que já existe na base é alterado ou apagado.

## 1. O que exportar do sistema anterior

Cinco relatórios, em Excel (`.xls` ou `.xlsx`). O nome do arquivo não importa: cada planilha é reconhecida pelos
cabeçalhos. Coloque todos numa pasta só. Pode haver mais de um arquivo do mesmo relatório (ex.: períodos diferentes);
linha repetida entre arquivos entra uma vez.

| Relatório | Precisa ter (cabeçalhos) | Sem ele |
|---|---|---|
| **Faturamento por Contrato e Regra** | Pagador, CPF/CNPJ do pagador, Cliente, CPF/CNPJ do cliente, Nº do contrato, Contrato, Nº do caso, Caso, Área do caso, Regra de cobrança, Tipo da Nota, Nº da nota, NFS-e, Situação, Competência da emissão, Data de faturamento, Valor (ou Valor em real), Data último recebimento, Valor total recebido | não entram faturas nem notas fiscais |
| **Contratos** | Número do Contrato, Nome do Contrato, Nome do Cliente, Situação, Data de Entrada, Regras Ativas | os contratos entram só com o nome que aparecer nos outros arquivos |
| **Casos** ("Dados agrupados") | Número do Caso, Título, Número do Contrato, Título do Contrato, Área, Responsável, Corresponsáveis, Situação, Data de Criação, Data e Motivo de Encerramento, Tipo de Caso, e os dados do cliente (Nome Cliente, CPF/CNPJ, E-Mail, Telefone, Cidade, Estado, Ramo de Atividade) | não entram casos; itens de fatura e despesas ficam sem caso (despesa sem caso não entra) |
| **Despesas** ("Lançamentos") | Número, Data da despesa, Lancador, Categoria, Descrição, Valor, Fornecedor, Cliente, Contrato, Caso, Valor (alocado), Nota | não entram despesas |
| **Regras de Cobrança** (uma aba por tipo) | Nº Contrato, Nº Caso, Regra, Status da Regra e: *Por Hora* → Nome Tabela de Preço, Data Início, Limite da regra · *Tabela Progressiva-Regressiva* → Intervalo Inicial/Final, Percentual, Valor Fixo, Tabela de Preço · *Valor Fixo* → Valor, Data de Pagamento, Observação · *Por Evento* → Evento, Valor | nenhuma regra é criada: tudo o que foi faturado entra como histórico, mas nada novo aparece em Itens a faturar até as regras serem cadastradas |

Além das planilhas, dois arquivos opcionais em CSV separado por `;`:

- **Tabela de preço** (`cargo;valor_hora`), quando as regras por hora usam uma tabela. Ex.: `Sócio;1275,00`.
- **Pagadores** (`nome;cnpj`), para as empresas que pagam faturas no lugar do cliente. A exportação de faturas repete
  o CNPJ do cliente na coluna do pagador, então o CNPJ verdadeiro precisa vir por aqui.

## 2. O comando

No servidor, dentro de `backend/`:

```bash
# 1) simulação: não grava nada; mostra o resumo e deixa os relatórios com o sufixo _simulacao
uv run python -m app.modules.migracao.importar --escritorio <slug> --pasta <pasta> --dry-run [opções]

# 2) de verdade (as mesmas opções, sem --dry-run)
uv run python -m app.modules.migracao.importar --escritorio <slug> --pasta <pasta> [opções]
```

| Opção | Para quê |
|---|---|
| `--tabela-preco <arquivo.csv>` | cria os cargos que faltarem e a tabela de preço das regras por hora |
| `--tabela-nome "<nome>"` | nome da tabela (padrão: o nome que as regras por hora citam) |
| `--pagadores <arquivo.csv>` | CNPJ dos pagadores que não são o cliente |
| `--emissora-cnpj <cnpj>` | CNPJ da empresa emissora (o escritório). Sem ele: usa a única emissora ativa da base, ou cria uma provisória com o nome do escritório exportador |
| `--creditar-conta` | lança um crédito na conta de recebimento para cada fatura quitada (na data e pelo valor recebido). Sem a opção, nenhum lançamento bancário é criado |
| `--sem-receita` | não consulta o CNPJ na Receita (por padrão consulta: ver abaixo) |
| `--completar-demonstracao` | **só para base de demonstração**: preenche com dados FICTÍCIOS o que a origem não trouxe (ver item 5) |

Os relatórios ficam na pasta de arquivos do escritório, em `migracao_legado/`: o resumo (`.txt`), as ressalvas
(tudo o que não entrou ou entrou com observação, com o motivo) e o que ficou em Itens a faturar (`.csv`). Eles têm
dados de clientes: não vão para o repositório.

Leia o resumo da simulação antes de gravar. Ele mostra as contagens, os totais por situação conferidos com a
planilha ("✔ confere"), as parcelas de valor fixo que ficarão a cobrar e a lista de ressalvas.

## 3. O que é mantido

- **Números**: contrato, caso, fatura (NH), nota de despesa (ND) e NFS-e entram com o número de origem. A próxima NH
  e a próxima ND criadas pelo MayaJus continuam a sequência (maior número migrado + 1).
- **Faturas**: uma por número de nota, com um item por linha (contrato × caso × regra), valor = soma das linhas,
  situação (Quitada → paga, Cancelada → cancelada, Emitida → em aberto), data de emissão e data do recebimento.
- **Pagador**: a fatura fica no nome de quem pagou. Quando todas as notas de um contrato saíram para o mesmo pagador,
  diferente do cliente, ele vira o pagador do contrato.
- **Notas fiscais**: número, data, valor, situação e o **valor recebido** (é o que mostra a retenção na fonte). Não há
  XML nem PDF dessas notas: o sistema avisa "Nota emitida no sistema anterior" ao pedir o PDF, o XML, o envio por
  e-mail ou o cancelamento (o cancelamento de nota antiga é feito no portal da prefeitura).
- **Casos**: título, contrato, área, responsável, equipe, datas, situação e motivo de encerramento. Caso excluído na
  origem só entra (arquivado) se tiver fatura ou despesa.
- **Regras de cobrança**: por hora (com a tabela de preço e as faixas da tabela progressiva) e cada parcela de valor
  fixo. A parcela que já foi faturada fica ligada à fatura e não aparece em Itens a faturar; a parcela ativa sem
  fatura aparece, na data dela.
- **Despesas**: no caso da alocação, pelo valor alocado. Despesa com "Nota" entra ligada a uma ND com aquele número
  e não aparece em Itens a faturar; despesa sem nota fica pendente.

## 4. O que não vem e precisa ser conferido ou recadastrado

- **Empresa emissora**: CNPJ, inscrição municipal, endereço, dados bancários, PIX e certificado.
- **CNPJ dos pagadores** que não são o cliente (use `--pagadores`). O endereço vem sozinho da Receita depois que o CNPJ existir.

**Dados da Receita.** Todo cliente ou pagador que a migração criou com CNPJ é consultado na Receita (a mesma consulta pública do campo CNPJ das telas) e ganha o que estiver vazio: endereço, telefone e e-mail. Só grava quando a razão social bate com o nome (ignorando acento e S/A, Ltda...); nome diferente, CNPJ fora de atividade ou consulta fora do ar viram ressalva no relatório e a migração segue. Cadastro que já estava na base não é alterado.
- **Endereço do cliente** (a origem traz só cidade e UF): necessário para emitir nota.
- **Notas de despesa**: a origem só informa o número. A data de emissão é estimada pela despesa mais recente da nota e
  a ND entra em aberto, "a confirmar". Se a exportação de faturas trouxer linhas com Tipo da Nota = ND, a data, a
  situação e o pagamento passam a valer (inclusive numa rodada posterior).
- **Vencimento das faturas**: a origem não traz. Fica a data do recebimento (quitadas) ou emissão + prazo configurado.
- **Cargo das pessoas internas**: a origem não diz. Sem cargo, hora lançada sai com aviso em Itens a faturar.
- **Horas trabalhadas (timesheet)**: não fazem parte desta importação.
- **Cobrança por evento** e **teto de valor por regra**: o MayaJus não tem. A primeira não entra (vai para o
  relatório); o teto fica anotado na observação da regra.
- **Franquia de horas da tabela progressiva**: a origem não diz se é por mês. No MayaJus as faixas contam as horas do
  mês do lançamento.
- Parcela de valor fixo com **valor zero** entra inativa: defina o valor e ative, se for cobrar.

## 5. Base de demonstração (`--completar-demonstracao`)

Para mostrar o sistema a um escritório com os dados dele, a opção cria, e **marca como fictício**:

- CNPJ de mentira (dígito verificador válido, raiz `00.000.NNN`) para a emissora e para os pagadores sem documento;
- pagamento estimado das notas de despesa (emissão + 30 dias);
- cargos para responsáveis e corresponsáveis e **horas fictícias** coerentes com o que foi faturado por hora, já
  ligadas às faturas (descrição termina com "(demonstração)");
- uma conta bancária "Conta principal (demonstração)" como conta de recebimento, se a base não tiver nenhuma.

Uma base preenchida assim **não deve virar a base de produção do escritório** sem antes limpar esses dados.

## 6. Rodar de novo

Chegou o CNPJ de um pagador, a planilha de regras ou um período novo de faturas? Junte os arquivos na pasta e rode de
novo com as mesmas opções. Só entra o que é novo; o resumo mostra "na base" × "gravados nesta rodada". O que o
escritório excluiu na base depois da migração não é recriado.

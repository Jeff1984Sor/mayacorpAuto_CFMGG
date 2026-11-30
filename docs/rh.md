# Módulo RH

Trazido do RCA_Final (apps `rh`, `rh_relatorios`, `ausencias`, `beneficios`, `onboarding`, `portal_rh`, `ponto`,
`desempenho`, `recrutamento`, `treinamentos` e `equipamentos`), reescrito no padrão do MayaJus em 30/11/2026.

## A pessoa

Colaborador = profissional = `core.models.Usuario` (o mesmo de Configurações › Profissionais). Não existe outra tabela
de pessoas: tudo do RH aponta para `usuario.id`. O RH acrescenta a ficha 1:1 `rh_ficha` (documentos pessoais, contrato,
salário, gestor, dados bancários, saúde). "Novo colaborador" no RH cria o usuário **sem acesso ao sistema**; o login é
dado em Configurações › Profissionais. O RH não troca o e-mail (login) de quem acessa o sistema.

## Pacotes

| Pacote | Telas | O que faz |
|---|---|---|
| `rh` | `/rh` (painel), `/rh/colaboradores`, `/rh/colaboradores/[id]`, `/rh/organograma`, `/rh/configuracoes`, `/meu-rh` | ficha, contatos de emergência, documentos em pastas, remuneração (itens que geram contas a pagar com `funcionario_id`), recibos em PDF por modelo, e-mails de pagamento (manual e agendado), avisos de aniversário e tempo de casa, organograma, painel, fonte "colaboradores" nos Relatórios |
| `equipamentos` | `/rh/equipamentos` (+ `[id]`, `pessoas`, `configuracoes`), `/termo-equipamento/[token]` (público) | inventário com fotos, posse, termo de responsabilidade com aceite por link (token JWT com o escritório), aviso ao financeiro, importação .xlsx |
| `rh_ausencias` | `/rh/ferias`, `/rh/beneficios`, `/rh/onboarding` | tipos de ausência, pedidos com aprovação (aprovadores do tipo → do RH → gestor da ficha → permissão), períodos aquisitivos e saldo (recalculado, idempotente), feriados, benefícios que geram contas a pagar, checklists de admissão/desligamento |
| `rh_ponto` | `/rh/ponto`, `/rh/desempenho`, `/rh/recrutamento` (+ `[id]`), `/vagas?token=` (público) | escalas, batidas (pelo Meu RH), ajustes com aprovação, espelho calculado, fechamento mensal que trava o mês, banco de horas; ciclos de avaliação; vagas, funil e candidatura pública |
| `rh_treinamentos` | `/rh/treinamentos` (+ `[id]`), `/meu-rh/treinamentos/...` | cursos → módulos → aulas → blocos, matrículas (manual, livre, obrigatória por cargo), provas com sorteio e tentativas, termos versionados, certificado PDF com QR, relatórios |

Classes de model têm nome único no sistema inteiro (todas usam a mesma Base): por isso os prefixos (`Rh*`, `Equip*`,
`ProcessoOnboarding`, `Ponto*`, `Desemp*`, `Recrut*`, `Trn*`).

## Permissões

Grupo "RH" em `core/permissoes.py`. Nenhum perfil padrão além do Administrador recebe RH (é dado pessoal): o
administrador cria um perfil "RH" com o que liberar. Salário só aparece com `rh_remuneracao.ver`. O portal `/rh/eu/...`
(Meu RH) é livre: cada pessoa vê só o que é dela. Aprovar férias e ajustes de ponto têm permissão própria
(`rh_ausencias.aprovar`, `rh_ponto.aprovar`); o gestor direto (`rh_ficha.gestor_id`) também decide pelo Meu RH.

## Integração

- Ficha do colaborador: abas extras em `frontend/components/rh/abas-extras.tsx` (cada uma com a sua permissão).
- Meu RH: seções em `frontend/components/rh/meu-rh-extras.tsx`.
- Painel: `GET /rh/painel/extras` (`rh/painel_extras.py`) junta os `indicadores` de cada pacote, só dos módulos que a
  pessoa pode ver.
- Rotinas (`rh/rotinas.py`, chamadas pelo worker em cada escritório): a do núcleo a cada 10 min (confere dia/hora do
  e-mail agendado e não repete); férias, ponto e treinamentos uma vez por dia a partir das 8h (os lembretes deles não
  marcam "já enviado").

## Ficou de fora (de propósito)

IA (triagem de currículo, enriquecimento de documento, cadastro de equipamento por foto, conteúdo e áudio de curso),
consulta Dell e agente de coleta de hardware, D4Sign, presença em tempo real (o Comunicador já mostra quem está online),
acesso externo "Gooper", gamificação dos treinamentos, reembolso de despesas e solicitações ao RH do portal, ações
automáticas do onboarding (criar login, entregar equipamento). Feriados ainda não contam como folga no ponto.

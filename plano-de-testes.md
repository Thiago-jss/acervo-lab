# Plano de testes — Acervo Lab

Cada caso de navegador usa uma base temporária nova, com dois equipamentos e dois solicitantes fictícios. O executor registra o resultado observado em `evidencias/resultados.json` e captura a interface após as verificações. Os critérios abaixo são o resultado esperado, não o resultado obtido.

| ID | Cenário e passos | Resultado esperado |
|---|---|---|
| CT01 | No acervo, cadastrar EQ-103 / Gravador digital. Recarregar a página. | Confirmação de cadastro; uma linha para EQ-103 permanece após recarga e há um registro correspondente no SQLite. |
| CT02 | Cadastrar outro equipamento com o patrimônio EQ-101. | Mensagem de patrimônio duplicado; EQ-101 continua com um único registro; nenhum item novo. |
| CT03 | Registrar a retirada de EQ-101 por Ana Exemplo, com prazo para o dia seguinte. | Confirmação e linha Em aberto na movimentação; SQLite contém uma retirada sem data de devolução. |
| CT04 | Abrir um formulário de retirada em duas abas antes de registrar EQ-101. Confirmar na primeira e submeter a segunda. | A segunda tentativa apresenta que o equipamento já possui retirada em aberto; permanece apenas um empréstimo aberto. |
| CT05 | Registrar a retirada de EQ-101, confirmar devolução na lista e consultar o acervo. | Movimentação passa a Devolvido, com data gravada; EQ-101 volta a Disponível. |

Validações complementares: cadastro de solicitante, prazo no passado, devolução repetida sem regravar data, retorno a um novo empréstimo após a devolução e navegação móvel sem rolagem horizontal.

# Acervo Lab

Sistema web para controlar o empréstimo de equipamentos em um laboratório ou acervo compartilhado. Saiba quais itens estão disponíveis, quem retirou cada equipamento e quando ele deve voltar.

![Tela de equipamentos do Acervo Lab, com formulário de cadastro e lista de disponibilidade](evidencias/tela-1-equipamentos.png)

## Funcionalidades

- **Equipamentos:** cadastro por patrimônio e consulta de disponibilidade.
- **Solicitantes:** cadastro por matrícula para vincular cada retirada à pessoa responsável.
- **Retiradas:** registro de equipamento, solicitante e prazo de devolução.
- **Movimentações:** consulta ao histórico e registro da devolução, sem apagar empréstimos concluídos.

O SQLite impede duas retiradas abertas para o mesmo equipamento. Mesmo que duas abas exibam o item como disponível, apenas a primeira gravação é aceita. Quando o item é devolvido, ele volta a ficar disponível e a movimentação anterior permanece no histórico.

## Como executar

Requer Python 3.11 ou superior. O SQLite faz parte da biblioteca padrão; não é necessário instalar um servidor de banco de dados.

```sh
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m flask --app app init-db --demo
.venv/bin/python -m flask --app app run --host 127.0.0.1 --port 5000
```

No Windows, use `.venv\Scripts\python.exe` no lugar de `.venv/bin/python`. Acesse `http://127.0.0.1:5000`. A opção `--demo` adiciona cadastros fictícios sem apagar os existentes. O banco local fica em `instance/acervo.sqlite3`.

**Escopo:** a aplicação é destinada à execução local. Não exponha o servidor à rede: ele não oferece autenticação nem permissões por operador.

## Arquitetura

A interface utiliza Flask e templates Jinja renderizados no servidor. As rotas recebem os formulários, `acervo.py` reúne a validação e as operações de empréstimo, e `schema.sql` define as tabelas e restrições. A disponibilidade é derivada dos empréstimos em aberto, sem uma coluna de status separada para sincronizar.

[Casos de uso](diagramas/casos-de-uso.png) · [Classes](diagramas/classes.png) · [Modelo de dados](diagramas/mer.png) · [Sequência da retirada](diagramas/sequencia.png)

## Testes

```sh
.venv/bin/python -m unittest -v
.venv/bin/python -m pip install -r requirements-test.txt
.venv/bin/python -m playwright install chromium
.venv/bin/python e2e.py
```

As suítes usam bases temporárias e não modificam o banco local. Veja o [plano de testes](plano-de-testes.md), os [resultados](evidencias/resultados.json) e as [capturas](evidencias/).

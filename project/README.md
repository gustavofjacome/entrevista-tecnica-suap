# Sistema AEE (Django)

O banco de dados (`db.sqlite3`) não é versionado no Git. Ao executar o projeto em um novo ambiente, utilize uma das opções abaixo para aplicar as migrations e popular automaticamente os dados iniciais.

## Execução rápida (recomendada)

Na pasta `project/`, execute:

```bash
./run.sh
```

O script aplica as migrations, executa `popular_dados` (de forma idempotente) e inicia o servidor de desenvolvimento.

Se quiser apenas criar/atualizar o banco e popular os dados sem iniciar o servidor:

```bash
./run.sh --setup-only
```

## Execução manual

```bash
python manage.py migrate
python manage.py popular_dados
python manage.py runserver
```

## Dados populados automaticamente

- **Grupos**: `equipe_aee`, `coordenacao_aee`, `docente`
- **Usuários** (senha padrão: `prova123`):

| Usuário | Grupo |
| --- | --- |
| `aee1` | `equipe_aee` |
| `coord1` | `coordenacao_aee` |
| `prof1` | `docente` |
| `prof2` | `docente` |

- **Estudantes**: 5 estudantes (4 ativos e 1 inativo), com `prof1` vinculado a apenas 1 deles.

## Testes

```bash
python manage.py test aee
```

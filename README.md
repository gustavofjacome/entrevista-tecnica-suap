# SUAP · Módulo AEE (Atendimento Educacional Especializado)

Aplicação web monolítica em **Django** desenvolvida para gestão do **Atendimento Educacional Especializado (AEE)**, com controle de acesso por grupos, fluxo de aprovação de PEI com histórico e versionamento, acompanhamentos pedagógicos com sigilo e painel otimizado e acessível baseado no [Design System do SUAP (IFRN)](https://suap.ifrn.edu.br/comum/design_system/).

## Funcionalidades

- **HU01 — Cadastro de Estudantes (`equipe_aee`)**
  - Listagem (somente ativos por padrão), cadastro, edição via `ModelForm` e inativação sem exclusão do registro.
  - Validação de matrícula com exatamente 14 dígitos numéricos e unicidade; rejeição de data de nascimento futura.
  - Busca por nome ou matrícula, filtro por necessidade específica e paginação de 10 em 10.
  - Restrição de acesso via Mixins (`403 Forbidden` para usuários fora de `equipe_aee`).
- **HU02 — Fluxo de Aprovação do PEI (`equipe_aee` e `coordenacao_aee`)**
  - Criação de PEI em `Rascunho` na `versão 1`, bloqueando segundo PEI para o mesmo estudante e período.
  - Transições controladas por perfil e exclusivamente via `POST`: `Rascunho`/`Devolvido` → `Em análise` (`equipe_aee`); `Em análise` → `Aprovado` ou `Devolvido` com justificativa obrigatória (`coordenacao_aee`).
  - PEI aprovado é imutável; a ação **Nova versão** gera um novo `Rascunho` (`versão + 1`) preservando a versão anterior.
  - Registro automático em `HistoricoPEI` (quem, quando, situação anterior, situação nova e justificativa).
- **HU03 — Acompanhamentos com Sigilo (`equipe_aee`, `coordenacao_aee` e `docente`)**
  - Registro pela equipe AEE com autor automático e rejeição de data futura.
  - Listagem na página do estudante do mais recente para o mais antigo.
  - Docentes visualizam apenas estudantes vinculados (`/meus-estudantes/` e `/estudantes/<id>/`), sem acesso à `observacao_sigilosa` (ausente inclusive do HTML renderizado). Docentes não vinculados recebem `403`.
- **HU04 — Painel da Equipe AEE (`/painel/`)**
  - Acesso restrito a `equipe_aee` e `coordenacao_aee`.
  - Exibe apenas estudantes ativos com acompanhamentos registrados, com indicadores de atenção e consulta otimizada sem N+1 (`Count`, `Max`, `Subquery`, `Exists`).
  - Interface acessível seguindo tokens oficiais do Design System do SUAP, incluindo alternância de tema **Alto Contraste**.

## Estrutura do Repositório

```text
entrevista-tecnica-suap/
├── render.yaml                  # Blueprint de deploy no Render
├── README.md
└── project/
    ├── manage.py
    ├── requirements.txt
    ├── build.sh                 # Script de build para o Render
    ├── run.sh                   # Script de inicialização local
    ├── project/                 # Configurações, URLs e WSGI do Django
    └── aee/
        ├── models.py            # Estudante, PEI, HistoricoPEI, Acompanhamento
        ├── mixins.py            # Mixins de autorização por grupo e vínculo
        ├── context_processors.py
        ├── admin.py
        ├── urls.py
        ├── forms/               # Formulários organizados por domínio
        ├── views/               # Class-Based Views organizadas por domínio
        ├── management/commands/ # Comando popular_dados
        ├── migrations/
        ├── static/aee/          # Assets oficiais do SUAP (css/, js/, img/)
        ├── templates/           # Templates HTML semânticos e acessíveis
        └── tests/               # Suíte de testes organizada por domínio
```

## Como Executar Localmente

### Pré-requisitos

- **Python 3.12+**
- `pip` e `venv`

### 1. Clonar e preparar o ambiente virtual

```bash
git clone https://github.com/gustavofjacome/entrevista-tecnica-suap.git
cd entrevista-tecnica-suap

python3 -m venv .venv
source .venv/bin/activate  # No Windows: .venv\Scripts\activate
pip install -r project/requirements.txt
```

### 2. Migrar, popular os dados iniciais e iniciar o servidor

O banco SQLite (`db.sqlite3`) não é versionado no Git. Para criar o banco, aplicar as migrations, popular os dados iniciais e subir o servidor de uma só vez:

```bash
cd project
./run.sh
```

Ou manualmente:

```bash
cd project
python manage.py migrate
python manage.py popular_dados
python manage.py runserver
```

Acesse em: `http://127.0.0.1:8000/login/`

## Usuários e Dados Iniciais (`popular_dados`)

O comando `python manage.py popular_dados` é idempotente e cria:

- **Grupos**: `equipe_aee`, `coordenacao_aee`, `docente`
- **Usuários** (senha padrão para todos: **`prova123`**):

| Usuário | Senha | Grupo | Página inicial |
| --- | --- | --- | --- |
| `aee1` | `prova123` | `equipe_aee` | `/painel/` |
| `coord1` | `prova123` | `coordenacao_aee` | `/painel/` |
| `prof1` | `prova123` | `docente` | `/meus-estudantes/` |
| `prof2` | `prova123` | `docente` | `/meus-estudantes/` |

- **Estudantes**: 5 estudantes com matrícula de 14 dígitos (4 ativos e 1 inativo), sendo `prof1` vinculado a apenas 1 deles.

## Testes Automatizados

```bash
cd project
python manage.py test aee -v 2
```

## Deploy no Render (Blueprint `render.yaml`)

O repositório já inclui o arquivo `render.yaml` na raiz e o script `project/build.sh` configurados para deploy gratuito no [Render](https://render.com/) com **SQLite3**, Gunicorn e WhiteNoise:

1. Faça push da branch desejada (ou faça merge na `main`) no GitHub.
2. No painel do Render, clique em **New +** → **Blueprint**.
3. Conecte o repositório `entrevista-tecnica-suap` e confirme a criação do serviço definido em `render.yaml`:
   - Web Service Python (`suap-aee`, plano `free`, `rootDir: project`, banco SQLite3)
4. O Render executa `./build.sh` (`pip install`, `collectstatic`, `migrate` e `popular_dados`) e, a cada inicialização do serviço, o `startCommand` garante novamente `migrate --noinput` e `popular_dados` (idempotente) antes de iniciar o `gunicorn` — assim o banco SQLite3 sempre sobe migrado e populado com os usuários, grupos e estudantes iniciais.
5. Ao concluir o deploy, acesse `https://<seu-servico>.onrender.com/login/` com qualquer um dos usuários da tabela acima.

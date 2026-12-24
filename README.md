# Nomeações — Engenheiro Civil (Prefeitura de Florianópolis)

[Engenheiros civis nomeados em Florianópolis/SC](https://duarteleonardosales.github.io/floripa-concurso/).

Site estático gratuito hospedado no **GitHub Pages** que exibe, em tabela pesquisável e ordenável, as portarias de nomeação para o cargo de **Engenheiro Civil** da Prefeitura Municipal de Florianópolis publicadas no [DOM/SC](https://diariomunicipal.sc.gov.br/).

## Como funciona

Navegadores bloqueiam requisições diretas para o site do DOM/SC por segurança (**CORS**). Por isso, o projeto usa uma solução 100% gratuita no próprio GitHub:

1. **GitHub Actions** executa `extrai-informacoes-dom-floripa.py` automaticamente **a cada 6 horas** (`03:00`, `09:00`, `15:00` e `21:00` no horário de Brasília), e também sob demanda pelo botão **Run workflow**.
2. O script atualiza dois arquivos no repositório:
   - `dados.json` (lido pelo site)
   - `nomeacoes_engenheiro_civil.csv` (disponível para download na página)
3. **GitHub Pages** publica `index.html`, `style.css` e `app.js` diretamente do branch `main`.

> Se a consulta ao DOM/SC falhar temporariamente, o script encerra com erro e **preserva os dados anteriores** sem apagar a tabela.

## Arquivos do projeto

- `extrai-informacoes-dom-floripa.py` — busca e extrai as portarias do DOM/SC (`codigoEntidade=92`).
- `requirements.txt` — dependências Python (`requests`, `beautifulsoup4`, `tzdata`).
- `index.html`, `style.css`, `app.js` — página web com busca, ordenação e download do CSV.
- `dados.json` e `nomeacoes_engenheiro_civil.csv` — dados extraídos (atualizados automaticamente).
- `.github/workflows/atualizar-nomeacoes.yml` — automação diária no GitHub Actions.

## Passo a passo para publicar gratuitamente no GitHub Pages

### 1. Crie um repositório público no GitHub

No GitHub, clique em **New repository**, dê um nome (ex.: `floripa-concurso`) e deixe como **Public** (necessário para usar GitHub Pages gratuitamente no plano Free).

### 2. Envie estes arquivos para o repositório

No terminal, dentro desta pasta:

```bash
git init
git add .
git commit -m "feat: site e automação de nomeações DOM/SC"
git branch -M main
git remote add origin https://github.com/SEU_USUARIO/floripa-concurso.git
git push -u origin main
```

*(Substitua `SEU_USUARIO` pelo seu usuário do GitHub.)*

### 3. Confira as permissões do GitHub Actions

No repositório no GitHub:
1. Vá em **Settings → Actions → General**.
2. Em **Workflow permissions**, confirme que **Read and write permissions** está selecionado e clique em **Save** (se você mudou).

### 4. Ative o GitHub Pages

1. Vá em **Settings → Pages**.
2. Em **Build and deployment → Source**, selecione **Deploy from a branch**.
3. Em **Branch**, escolha `main` e `/ (root)`, depois clique em **Save**.

Em cerca de 1 minuto o site estará no ar em:
`https://SEU_USUARIO.github.io/floripa-concurso/`

### 5. Execute a primeira coleta manualmente

1. Vá na aba **Actions**.
2. Clique em **Atualizar nomeações DOM/SC**.
3. Clique em **Run workflow → Run workflow**.

Quando finalizar, o site já exibirá todos os nomes encontrados (e passará a atualizar sozinho todos os dias).

## Como mudar a data inicial da busca

A data inicial padrão é `10/12/2026`. Para alterar, edite `DATA_INICIAL` em `extrai-informacoes-dom-floripa.py` (ou defina a variável de ambiente `DATA_INICIAL`).

## Testar localmente

```bash
python3 -m pip install -r requirements.txt
python3 extrai-informacoes-dom-floripa.py
python3 -m http.server 8000
```

Depois acesse `http://localhost:8000` no navegador.

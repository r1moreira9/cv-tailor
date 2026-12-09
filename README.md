# cv-tailor

![CI](https://github.com/r1moreira9/cv-tailor/actions/workflows/ci.yml/badge.svg)

Bot que lê um CV mestre e uma vaga, analisa a aderência (estilo ATS) com a API do Gemini e gera um PDF adaptado: uma coluna, texto selecionável.

## Regra nº 1: honestidade

O bot só reorganiza e reformula o que já está no CV mestre. Ele nunca inventa skills, cargos, números ou tempo de experiência.

- Requisito da vaga que não está no CV vira **gap**, e não é incluído no PDF.
- A reescrita dos bullets tem travas: se a frase nova perde conteúdo ou acrescenta algo que não existia, ela é barrada.
- A revisão final é sempre humana, antes de enviar para qualquer vaga.

## Como funciona

1. Lê o CV mestre (`data/master_cv.md`) e a vaga (um `.txt` em `data/`, com o nome que você quiser)
2. Analisa a aderência e aponta os gaps
3. Reformula os bullets mais relevantes, com as travas acima
4. Gera o PDF em `output/`

## Instalação

Requer Python 3.13 ou superior.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e .
copy .env.example .env
```

Depois preencha o `.env` com a sua chave do Gemini (plano gratuito) e os seus dados de contato. O `.env` está no `.gitignore` e nunca vai para o repositório.

## Uso

Da raiz do projeto, passando o arquivo da vaga primeiro (aqui, `vaga.txt` é só um exemplo de nome):

```powershell
python -m cv_tailor.adaptar data\vaga.txt
```

Para reaproveitar a última resposta do Gemini, sem chamar a API de novo:

```powershell
python -m cv_tailor.adaptar data\vaga.txt --reusar
```

Quer testar sem usar o seu CV? Use o CV fictício em [`examples/master_cv_exemplo.md`](examples/master_cv_exemplo.md), que tem a mesma estrutura do CV real.

## Testes

```powershell
pip install -r requirements-dev.txt
pytest -v
ruff check .
```

Os testes usam mocks do Gemini, então rodam sem chave e sem internet. O mesmo roda no CI a cada push.

## Estrutura

```
src/cv_tailor/   código (analisar, cv_parser, reformular, adaptar, pdf_writer)
tests/           testes com pytest
examples/        CV mestre fictício
data/            CV real e vagas (ignorado pelo git)
output/          PDFs gerados (ignorado pelo git)
```

## Limitações

- Depende da cota do plano gratuito do Gemini.
- A análise de gaps é por palavras-chave e pode dar falso positivo.
- Não substitui a revisão humana.

## Projetos relacionados

- [bot-vagas](https://github.com/r1moreira9/bot-vagas): filtra as vagas de um canal do Telegram para eu ver só as relevantes.
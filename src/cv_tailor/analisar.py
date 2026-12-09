import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from google.genai import types

from cv_tailor.entrada import ler_texto_obrigatorio
from cv_tailor.gemini import criar_cliente, gerar_com_retry

load_dotenv()

CV_PATH = Path("data/master_cv.md")
VAGA_PATH = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/vaga_exemplo.txt")

SYSTEM = """Você é um especialista em recrutamento técnico e em sistemas ATS.
Você recebe um CV mestre e uma vaga. Analise a aderência do CV à vaga.

REGRAS OBRIGATÓRIAS:
1. Use SOMENTE informações presentes no CV mestre. Nunca invente experiências, ferramentas, cargos, números ou certificações.
2. Se um requisito da vaga não aparece no CV, ele vai para "gaps". Não suponha que o candidato "provavelmente sabe".
3. Se um requisito for composto (ex.: "automação de testes Web e de API"), divida em partes e avalie cada uma separadamente: o que o CV comprova vai em "atendidos" e o que falta vai em "gaps".
4. Um requisito só é atendido com nivel "total" se o CV afirmar explicitamente TODA a parte pedida, no contexto certo. Exemplos: Page Objects citado só no Appium não conta como Page Objects com Playwright; validação de API com Postman não conta como automação de API em código.
5. Se o CV comprova a mesma prática ou ferramenta em um contexto parecido (ex.: Page Objects no Appium, quando a vaga pede com Playwright), registre em "atendidos" com nivel "parcial" e explique o contexto em "observacao".
6. Em "evidencia", copie um trecho literal e único do CV, curto. Nunca junte trechos de lugares diferentes na mesma evidência.
7. Não use palavras mais fortes que as do CV (como "domínio", "sólido", "avançado"). Descreva o nível apenas com o que o CV afirma.
8. Em "criterios_eliminatorios", liste exigências que costumam eliminar candidatos: anos de experiência, nível de idioma, senioridade, localidade ou modelo de trabalho, restrições de público. Para cada um, diga se o CV atende, não atende ou se não dá para saber.
9. Para anos de experiência, calcule com base nas datas do CV, sem arredondar a favor do candidato. Se o CV não separar os períodos por função, diga que o tempo exato nessa função não pode ser determinado e que o CV indica apenas o período total na empresa.
10. Morar na cidade da vaga NÃO equivale a disponibilidade para modelo híbrido ou presencial. Para modelo de trabalho e disponibilidade, use "não dá para saber" quando o CV não informar.
11. Todo item das seções "Requisitos", "Responsabilidades" e "Diferenciais" da vaga deve aparecer em "atendidos" ou em "gaps". Não omita nenhum. Antes de responder, confira item por item.
12. Responda em português do Brasil.

Responda APENAS com um JSON válido neste formato:
{
  "cargo": "título da vaga",
  "senioridade": "júnior | pleno | sênior | não informado",
  "criterios_eliminatorios": [
    {"criterio": "...", "situacao": "atende | não atende | não dá para saber", "observacao": "..."}
  ],
  "requisitos_obrigatorios": ["..."],
  "requisitos_desejaveis": ["..."],
  "palavras_chave": ["termos importantes que um ATS buscaria"],
  "atendidos": [{"requisito": "...", "nivel": "total | parcial", "evidencia": "...", "observacao": "..."}],
  "gaps": [{"requisito": "...", "observacao": "..."}],
  "resumo": "2 a 3 frases sobre a aderência geral"
}"""


def analisar(cv: str, vaga: str) -> dict:
    client = criar_cliente()
    resposta = gerar_com_retry(
        client,
        model=os.environ["GEMINI_MODEL"],
        contents=f"<cv_mestre>\n{cv}\n</cv_mestre>\n\n<vaga>\n{vaga}\n</vaga>",
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM,
            response_mime_type="application/json",
            temperature=0.0,
            max_output_tokens=8192,
        ),
    )

    texto = (resposta.text or "").strip()
    if texto.startswith("```"):
        texto = texto.strip("`")
        if texto.lower().startswith("json"):
            texto = texto[4:]
        texto = texto.strip()

    try:
        return json.loads(texto)
    except json.JSONDecodeError:
        motivo = None
        if resposta.candidates:
            motivo = resposta.candidates[0].finish_reason
        print("\n--- RESPOSTA BRUTA DO MODELO ---")
        print(texto if texto else "(vazia)")
        print(f"--- motivo de parada: {motivo} ---\n")
        raise


def _texto(item, *chaves) -> str:
    if isinstance(item, str):
        return item
    for chave in chaves:
        if item.get(chave):
            return str(item[chave])
    return ""


def _normalizar(s: str) -> str:
    return " ".join(s.replace("*", "").replace("`", "").lower().split())


def _evidencia_existe(cv: str, evidencia: str) -> bool:
    return _normalizar(evidencia) in _normalizar(cv)


def mostrar(r: dict, cv: str = "") -> None:
    atendidos = r.get("atendidos", [])
    gaps = r.get("gaps", [])
    n_parcial = sum(1 for a in atendidos if _texto(a, "nivel").lower() == "parcial")
    n_total = len(atendidos) - n_parcial

    print(f"\nVaga: {r.get('cargo')} ({r.get('senioridade')})")
    print(
        f"Requisitos: {n_total} atendidos, {n_parcial} parciais, {len(gaps)} gaps"
    )
    print(f"\n{r.get('resumo')}\n")

    print("CRITÉRIOS ELIMINATÓRIOS:")
    for item in r.get("criterios_eliminatorios", []):
        criterio = _texto(item, "criterio", "requisito")
        situacao = _texto(item, "situacao")
        obs = _texto(item, "observacao", "evidencia")
        print(f"  * {criterio}: {situacao}  ->  {obs}")

    print("\nATENDIDOS (+ total, ~ parcial):")
    for item in atendidos:
        requisito = _texto(item, "requisito")
        evidencia = _texto(item, "evidencia")
        parcial = _texto(item, "nivel").lower() == "parcial"
        marca = "~" if parcial else "+"
        linha = f"  {marca} {requisito}  ->  {evidencia}"
        if parcial:
            obs = _texto(item, "observacao")
            if obs:
                linha += f"  (parcial: {obs})"
        if cv and evidencia and not _evidencia_existe(cv, evidencia):
            linha += "  [ATENÇÃO: evidência não encontrada literalmente no CV]"
        print(linha)

    print("\nGAPS (não aparecem no seu CV):")
    for item in gaps:
        requisito = _texto(item, "requisito")
        obs = _texto(item, "observacao", "evidencia", "motivo")
        print(f"  - {requisito}  ->  {obs}")

    print("\nPALAVRAS-CHAVE DA VAGA:")
    print("  " + ", ".join(str(p) for p in r.get("palavras_chave", [])))


def main() -> None:
    for caminho in (CV_PATH, VAGA_PATH):
        if not caminho.exists():
            sys.exit(f"Arquivo não encontrado: {caminho}")

    cv = ler_texto_obrigatorio(CV_PATH, "CV mestre")
    vaga = ler_texto_obrigatorio(VAGA_PATH, "vaga")

    try:
        resultado = analisar(cv, vaga)
    except json.JSONDecodeError:
        sys.exit("O modelo não devolveu um JSON válido. Tente rodar de novo.")
    except Exception as erro:  # noqa: BLE001 (entrada da CLI: mostra erro amigável)
        sys.exit(f"Erro ao chamar o Gemini: {erro}")

    mostrar(resultado, cv)


if __name__ == "__main__":
    main()
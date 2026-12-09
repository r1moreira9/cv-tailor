"""Blocos 2, 3 e 4: escolhe e ordena os bullets do CV mestre, reformula as
frases (com travas de honestidade) e gera o PDF.

O Gemini NÃO inventa texto aqui: ele só devolve IDs (exp-1-3 etc.) e o
código confere se cada ID existe de verdade no CV mestre. As reescritas de
frases passam pelas travas do reformular.py.

Uso: python adaptar.py data\\vaga_mjv.txt
     python adaptar.py data\\vaga_mjv.txt --reusar   (sem chamar o Gemini)
"""

import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from google.genai import types

from cv_tailor.analisar import CV_PATH, VAGA_PATH, _normalizar, _texto, analisar
from cv_tailor.cv_parser import CV, dados_sensiveis, ler_cv
from cv_tailor.entrada import ler_texto_obrigatorio
from cv_tailor.gemini import criar_cliente, gerar_com_retry
from cv_tailor.pdf_writer import escrever_pdf, montar_documento, verificar_pdf
from cv_tailor.reformular import reformular

load_dotenv()

SAIDA = Path("output/selecao.json")

SYSTEM_SELECAO = """Você monta a versão adaptada de um CV para uma vaga.
Você NÃO escreve texto novo: só ESCOLHE e ORDENA itens que já existem no CV, usando os IDs entre colchetes.

REGRAS OBRIGATÓRIAS:
1. Use apenas IDs que aparecem na lista do CV. Nunca invente IDs.
2. Priorize os itens ligados aos requisitos ATENDIDOS e às palavras-chave da vaga, do mais relevante para o menos relevante.
3. Os GAPS não existem no CV. Não escolha um item só porque ele "parece perto" de um gap.
4. Em "competencias", liste TODOS os IDs que começam com "comp-", do mais relevante para o menos relevante para a vaga.
5. Em "bullets", use como chave o código da entrada (ex.: "exp-1", "exp-2", "proj-1") e como valor a lista ordenada de IDs que devem aparecer nela. Omita apenas bullets claramente irrelevantes para a vaga.
6. Em "ordem_projetos", liste os códigos das entradas de projetos ("proj-1", "proj-2"...) do mais para o menos relevante.
7. Responda em português do Brasil.

Responda APENAS com um JSON válido neste formato:
{
  "competencias": ["comp-0-1", "..."],
  "bullets": {"exp-1": ["exp-1-2", "..."], "exp-2": ["..."], "proj-1": ["..."]},
  "ordem_projetos": ["proj-2", "proj-1"],
  "motivo": "1 a 2 frases sobre o critério usado"
}"""


def chamar_json(system: str, conteudo: str) -> dict:
    client = criar_cliente()
    resposta = gerar_com_retry(
        client,
        model=os.environ["GEMINI_MODEL"],
        contents=conteudo,
        config=types.GenerateContentConfig(
            system_instruction=system,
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
        print("\n--- RESPOSTA BRUTA DO MODELO ---")
        print(texto[:800] if texto else "(vazia)")
        raise


def listar_itens(cv: CV) -> str:
    """Texto do CV com ID na frente de cada bullet (é o que o Gemini enxerga)."""
    linhas = []
    for s in cv.secoes:
        if s.chave not in ("comp", "exp", "proj"):
            continue
        linhas.append(f"## {s.titulo}")
        for e in s.entradas:
            if e.titulo:
                linhas.append(f"### {e.titulo}")
            for item in e.itens:
                linhas.append(f"[{item.id}] {item.texto}")
    return "\n".join(linhas)


def resumir_analise(analise: dict) -> str:
    partes = ["REQUISITOS ATENDIDOS (guiam a priorização):"]
    for a in analise.get("atendidos", []):
        partes.append(
            f"- [{_texto(a, 'nivel')}] {_texto(a, 'requisito')}"
            f" | evidência: {_texto(a, 'evidencia')}"
        )
    partes.append("\nGAPS (NÃO estão no CV, não tente cobrir):")
    for g in analise.get("gaps", []):
        partes.append(f"- {_texto(g, 'requisito')}")
    palavras = ", ".join(str(p) for p in analise.get("palavras_chave", []))
    partes.append(f"\nPALAVRAS-CHAVE DA VAGA: {palavras}")
    return "\n".join(partes)


def chave_entrada(item_id: str) -> str:
    return item_id.rsplit("-", 1)[0]  # "exp-1-3" -> "exp-1"


def _filtrar(ids: list, prefixo: str, validos: set, avisos: list) -> list[str]:
    saida: list[str] = []
    for i in ids:
        if i not in validos or not i.startswith(prefixo):
            avisos.append(f"ID inválido ignorado: {i}")
        elif i not in saida:
            saida.append(i)
    return saida


def validar(selecao: dict, cv: CV) -> dict:
    """Trava: só passa ID que existe no CV mestre e está na entrada certa."""
    avisos: list[str] = []
    validos = {i.id for s in cv.secoes for e in s.entradas for i in e.itens}

    comp_todos = [
        i.id for s in cv.secoes if s.chave == "comp" for e in s.entradas for i in e.itens
    ]
    comp = _filtrar(selecao.get("competencias", []), "comp-", validos, avisos)
    faltam = [i for i in comp_todos if i not in comp]
    if faltam:
        avisos.append(f"Competências que o modelo esqueceu (coloquei no fim): {faltam}")
        comp += faltam

    entradas: dict[str, list[str]] = {}
    for s in cv.secoes:
        if s.chave in ("exp", "proj"):
            for e in s.entradas:
                if e.itens:
                    entradas[chave_entrada(e.itens[0].id)] = [i.id for i in e.itens]

    bullets: dict[str, list[str]] = {}
    for chave in entradas:
        pedidos = selecao.get("bullets", {}).get(chave, [])
        bullets[chave] = _filtrar(pedidos, chave + "-", validos, avisos)

    for chave, ids in entradas.items():  # experiência nunca fica sem bullets
        if chave.startswith("exp-") and not bullets[chave]:
            bullets[chave] = list(ids)
            avisos.append(f"Nenhum bullet escolhido em {chave}: mantive todos.")

    chaves_proj = [k for k in entradas if k.startswith("proj-")]
    ordem: list[str] = []
    for k in selecao.get("ordem_projetos", []):
        if k in chaves_proj and k not in ordem:
            ordem.append(k)
        else:
            avisos.append(f"Projeto inválido ignorado: {k}")
    ordem += [k for k in chaves_proj if k not in ordem]

    usados = {i for ids in bullets.values() for i in ids}
    omitidos = [i for ids in entradas.values() for i in ids if i not in usados]
    return {
        "competencias": comp,
        "bullets": bullets,
        "ordem_projetos": ordem,
        "omitidos": omitidos,
        "avisos": avisos,
    }


def priorizar(ids: list[str], textos: dict, atendidos: list) -> list[str]:
    """Bullets que contêm a evidência de um requisito atendido sobem (ordem estável)."""
    evidencias = [_normalizar(_texto(a, "evidencia")) for a in atendidos]
    evidencias = [e for e in evidencias if e]

    def tem_evidencia(item_id: str) -> bool:
        norm = _normalizar(textos[item_id])
        return any(e in norm for e in evidencias)

    return sorted(ids, key=lambda i: not tem_evidencia(i))


def ler_contato() -> list[str]:
    telefone = os.environ.get("CONTATO_TELEFONE", "").strip()
    email = os.environ.get("CONTATO_EMAIL", "").strip()
    if not telefone or not email:
        sys.exit("Faltam CONTATO_TELEFONE e/ou CONTATO_EMAIL no arquivo .env.")
    return [telefone, email]


def mostrar_selecao(cv: CV, sel: dict, motivo: str) -> None:
    textos = {i.id: i.texto for s in cv.secoes for e in s.entradas for i in e.itens}
    titulos = {}
    for s in cv.secoes:
        for e in s.entradas:
            if e.itens:
                titulos[chave_entrada(e.itens[0].id)] = e.titulo

    print(f"\nCritério do modelo: {motivo}")
    print("\nCOMPETÊNCIAS (ordem escolhida):")
    for i in sel["competencias"]:
        print(f"  {i}: {textos[i][:60]}")

    ordem = [k for k in sel["bullets"] if k.startswith("exp-")] + sel["ordem_projetos"]
    for chave in ordem:
        print(f"\n{titulos[chave]}:")
        for i in sel["bullets"][chave]:
            print(f"  {i}: {textos[i][:70]}...")
        if not sel["bullets"][chave]:
            print("  (nenhum bullet escolhido)")

    print("\nOMITIDOS (ficam fora do CV adaptado):")
    for i in sel["omitidos"]:
        print(f"  {i}: {textos[i][:70]}...")
    if not sel["omitidos"]:
        print("  (nenhum)")

    for aviso in sel["avisos"]:
        print(f"[ATENÇÃO] {aviso}")


def mostrar_reescritos(textos: dict, sel: dict) -> None:
    reescritos = sel.get("reescritos", {})
    print(f"\nFRASES REFORMULADAS ({len(reescritos)}) - confira antes de enviar:")
    for i, novo in reescritos.items():
        print(f"\n  {i}\n  ANTES:  {textos[i]}\n  DEPOIS: {novo}")


def main() -> None:
    reusar = "--reusar" in sys.argv
    for caminho in (CV_PATH, VAGA_PATH):
        if not caminho.exists():
            sys.exit(f"Arquivo não encontrado: {caminho}")

    texto_cv = ler_texto_obrigatorio(CV_PATH, "CV mestre")
    vaga = ler_texto_obrigatorio(VAGA_PATH, "vaga")
    if dados_sensiveis(texto_cv):
        sys.exit("Achei e-mail ou telefone no CV mestre. Tire antes de usar a API.")
    contato = ler_contato()  # só entra no PDF; nunca vai para a API
    cv = ler_cv(texto_cv)
    textos = {i.id: i.texto for s in cv.secoes for e in s.entradas for i in e.itens}

    if reusar:
        if not SAIDA.exists():
            sys.exit("Ainda não há seleção salva. Rode uma vez sem --reusar.")
        salvo = json.loads(SAIDA.read_text(encoding="utf-8"))
        selecao, motivo = salvo["selecao"], salvo.get("motivo", "")
        print("Reusando a seleção salva (nenhuma chamada ao Gemini).")
    else:
        try:
            print("1/3 Analisando a aderência (Gemini)...")
            analise = analisar(texto_cv, vaga)
            print("2/3 Escolhendo e ordenando os bullets (Gemini)...")
            conteudo = (
                f"<cv_com_ids>\n{listar_itens(cv)}\n</cv_com_ids>\n\n"
                f"<analise>\n{resumir_analise(analise)}\n</analise>\n\n"
                f"<vaga>\n{vaga}\n</vaga>"
            )
            bruto = chamar_json(SYSTEM_SELECAO, conteudo)
            selecao = validar(bruto, cv)
        except json.JSONDecodeError:
            sys.exit("O modelo não devolveu um JSON válido. Tente rodar de novo.")
        except Exception as erro:  # noqa: BLE001 (entrada da CLI: mostra erro amigável)
            sys.exit(f"Erro: {erro}")

        atendidos = analise.get("atendidos", [])
        for chave, ids in selecao["bullets"].items():
            selecao["bullets"][chave] = priorizar(ids, textos, atendidos)
        motivo = str(bruto.get("motivo", ""))

        print("3/3 Reformulando frases (Gemini)...")
        candidatos = {i: textos[i] for ids in selecao["bullets"].values() for i in ids}
        try:
            selecao["reescritos"], extras = reformular(
                candidatos, resumir_analise(analise), analise.get("gaps", []), chamar_json
            )
        except Exception as erro:  # noqa: BLE001 (reformular é opcional)
            selecao["reescritos"], extras = {}, [f"Reformulação falhou ({erro})."]
        selecao["avisos"] += extras

        SAIDA.parent.mkdir(exist_ok=True)
        SAIDA.write_text(
            json.dumps(
                {"vaga": str(VAGA_PATH), "motivo": motivo, "selecao": selecao},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        print(f"Seleção salva em {SAIDA}")

    mostrar_selecao(cv, selecao, motivo)
    mostrar_reescritos(textos, selecao)

    doc = montar_documento(cv, selecao, contato)
    destino = Path("output") / f"cv_{VAGA_PATH.stem}.pdf"
    escrever_pdf(doc, destino)
    paginas, faltando = verificar_pdf(doc, destino)

    print(f"\nPDF salvo em {destino} ({paginas} página(s)).")
    print("Contato incluído a partir do .env.")
    if faltando:
        print("[ATENÇÃO] Trechos que não consegui extrair do PDF com o pypdf:")
        for trecho in faltando:
            print(f"  - {trecho}")
    else:
        print(f"Texto extraível: OK ({len(doc)} trechos conferidos com o pypdf).")


if __name__ == "__main__":
    main()
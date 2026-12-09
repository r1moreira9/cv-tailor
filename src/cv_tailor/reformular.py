"""Bloco 4: reformula bullets com as palavras da vaga, com trava de honestidade.

O Gemini só pode reescrever frases que já estão no CV. Cada reescrita passa
por travas em código; se reprovar, o texto original é mantido.
"""

import re
import unicodedata
from collections.abc import Callable

from cv_tailor.analisar import _texto

SYSTEM_REFORMULAR = """Você reformula frases (bullets) de um CV para uma vaga.
Você só pode REESCREVER o que já está dito em cada bullet. Nada novo.

REGRAS OBRIGATÓRIAS:
1. Reformule apenas os bullets que melhoram de verdade com o vocabulário da vaga. Devolva somente os IDs que mudam.
2. Pode: trocar o verbo, reordenar a frase, usar a palavra exata da vaga SE o conceito já está no bullet.
3. Proibido: acrescentar tecnologia, ferramenta, número, resultado, cargo ou responsabilidade que não esteja no bullet original.
4. Os GAPS não existem no CV: nunca use termos deles.
5. Preserve ressalvas como "em projetos pessoais", "manual", "em estudo".
6. Mantenha 1 frase, primeira pessoa, passado e tamanho parecido com o original.
7. Não remova nada que o bullet cite (tipos de teste, cerimônias, papéis, ferramentas). Só reordene e troque palavras.
8. Se não der para melhorar sem inventar ou sem perder conteúdo, não inclua o ID.
9. Proibido afirmação absoluta nova: "todas as etapas", "sempre", "da empresa", "100%", "totalmente". Só use se já estiver no bullet.
10. Responda em português do Brasil.

Responda APENAS com um JSON válido neste formato:
{
  "reescritos": {"exp-1-2": "novo texto", "proj-1-1": "novo texto"}
}"""

RESSALVAS = (
    "projetos pessoais", "projeto pessoal", "projeto de estudo",
    "em estudo", "manual", "basico",
)

LIMITE_TAMANHO = 1.3
LIMITE_PERDA = 1

ABSOLUTOS = (
    "todas as etapas", "todas as", "todos os", "da empresa",
    "sempre", "100%", "totalmente", "completamente",
)

def _norm(texto: str) -> str:
    sem = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in sem if not unicodedata.combining(c)).lower()

def _raiz(p: str) -> str:
    """Tira o 's' final para tratar plural como singular (apis = api)."""
    return p[:-1] if len(p) > 3 and p.endswith("s") else p

def _palavras(texto: str) -> list[str]:
    achadas = (p.strip(".") for p in re.findall(r"[\w.#+]+", texto))
    return [p for p in achadas if p]

def _perdidas(original: str, novo: str) -> list[str]:
    """Palavras (5+ letras) do original que sumiram do novo. Compara pelos 5 primeiros caracteres (garantindo = garantir)."""
    radicais_novo = {_norm(p)[:5] for p in _palavras(novo)}
    return sorted(
        {_norm(p) for p in _palavras(original) if len(p) >= 5 and _norm(p)[:5] not in radicais_novo}
    )

def _termos(texto: str) -> set[str]:
    """Palavras com maiúscula (Playwright, API...), menos a primeira da frase."""
    return {_norm(p) for p in _palavras(texto)[1:] if any(c.isupper() for c in p)}


def _motivo_reprovacao(original: str, novo: object, gap_palavras: set[str]) -> str | None:
    """None = aprovado. Senão, o motivo (em português) para mostrar na tela."""
    if not isinstance(novo, str) or not novo.strip():
        return "texto vazio"
    if len(novo) > len(original) * LIMITE_TAMANHO:
        return "ficou bem maior que o original"
    norm_o, norm_n = _norm(original), _norm(novo)
    for absoluto in ABSOLUTOS:
        padrao = rf"(?<!\w){re.escape(absoluto)}(?!\w)"
        if re.search(padrao, norm_n) and not re.search(padrao, norm_o):
            return f"afirmação absoluta nova '{absoluto}'"
    numeros = set(re.findall(r"\d+", novo)) - set(re.findall(r"\d+", original))
    if numeros:
        return f"número novo {sorted(numeros)}"
    vocab_original = {_norm(p) for p in _palavras(original)}
    raizes_original = {_raiz(p) for p in vocab_original}
    fora = {t for t in _termos(novo) if _raiz(t) not in raizes_original}
    if fora:
        return f"termo que não está no bullet original {sorted(fora)}"
    novas = {_norm(p) for p in _palavras(novo) if _raiz(_norm(p)) not in raizes_original}
    gaps_raiz = {_raiz(g) for g in gap_palavras}
    achadas = {n for n in novas if _raiz(n) in gaps_raiz}
    if achadas:
        return f"palavra de gap {sorted(achadas)}"
    for ressalva in RESSALVAS:
        if ressalva in norm_o and ressalva not in norm_n:
            return f"perdeu a ressalva '{ressalva}'"
    perdidas = _perdidas(original, novo)
    if len(perdidas) > LIMITE_PERDA:
        return f"perdeu conteúdo {perdidas}"
    return None  
    


def reformular(
    bullets: dict[str, str],
    resumo_analise: str,
    gaps: list,
    chamar: Callable[[str, str], dict],
) -> tuple[dict[str, str], list[str]]:
    """Devolve (reescritas aprovadas {id: texto}, avisos)."""
    lista = "\n".join(f"[{i}] {t}" for i, t in bullets.items())
    conteudo = f"<bullets>\n{lista}\n</bullets>\n\n<analise>\n{resumo_analise}\n</analise>"
    bruto = chamar(SYSTEM_REFORMULAR, conteudo)
    pedidos = bruto.get("reescritos", {}) if isinstance(bruto, dict) else {}
    if not isinstance(pedidos, dict):
        return {}, ["Resposta de reformulação inválida: mantive os originais."]

    gap_palavras = {
        _norm(p)
        for g in gaps
        for p in _palavras(_texto(g, "requisito"))
        if len(p) >= 5
    }
    aceitos: dict[str, str] = {}
    avisos: list[str] = []
    for item_id, novo in pedidos.items():
        if item_id not in bullets:
            avisos.append(f"Reescrita ignorada (ID inexistente): {item_id}")
            continue
        motivo = _motivo_reprovacao(bullets[item_id], novo, gap_palavras)
        if motivo:
            avisos.append(f"Reescrita barrada em {item_id}: {motivo}. Mantive o original.")
        elif novo.strip() != bullets[item_id].strip():
            aceitos[item_id] = novo.strip()
    return aceitos, avisos

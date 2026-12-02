"""Lê o CV mestre (Markdown) e transforma em dados estruturados.

Cada bullet ganha um ID estável (ex.: exp-1-3 = seção Experiência,
entrada 1, bullet 3). Nos próximos passos, o Gemini vai escolher e ordenar
IDs em vez de reescrever o CV livremente. Isso é a trava de honestidade.
"""

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

CV_PATH = Path("data/master_cv.md")

SECOES = {
    "resumo profissional": "resumo",
    "competências": "comp",
    "experiência profissional": "exp",
    "projetos": "proj",
    "formação acadêmica": "form",
}

# Dados de contato NUNCA podem estar no CV mestre (ele vai para a API).
RE_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
RE_TELEFONE = re.compile(r"\(?\d{2}\)?\s?9?\d{4}-\d{4}")


@dataclass
class Item:
    id: str
    texto: str


@dataclass
class Entrada:
    titulo: str
    linhas: list[str] = field(default_factory=list)  # texto fora de bullets
    itens: list[Item] = field(default_factory=list)  # bullets


@dataclass
class Secao:
    chave: str
    titulo: str
    entradas: list[Entrada] = field(default_factory=list)


@dataclass
class CV:
    nome: str
    cargo: str
    local_links: str
    secoes: list[Secao]


def _slug(titulo: str) -> str:
    return re.sub(r"\W+", "_", titulo.lower()).strip("_")


def _eh_bullet(linha: str) -> bool:
    return linha.startswith(("- ", "* "))


def ler_cv(texto: str) -> CV:
    nome = ""
    cabecalho: list[str] = []
    secoes: list[Secao] = []
    secao: Secao | None = None
    entrada = Entrada(titulo="")

    for bruta in texto.splitlines():
        linha = bruta.strip()
        if not linha:
            continue
        if linha.startswith("### "):
            if secao is None:
                continue
            entrada = Entrada(titulo=linha[4:].strip())
            secao.entradas.append(entrada)
        elif linha.startswith("## "):
            titulo = linha[3:].strip()
            chave = SECOES.get(titulo.lower(), _slug(titulo))
            secao = Secao(chave=chave, titulo=titulo)
            entrada = Entrada(titulo="")  # entrada 0 = texto solto da seção
            secao.entradas.append(entrada)
            secoes.append(secao)
        elif linha.startswith("# "):
            nome = linha[2:].strip()
        elif secao is None:
            cabecalho.append(linha)
        elif _eh_bullet(linha):
            i_entrada = len(secao.entradas) - 1
            i_item = len(entrada.itens) + 1
            entrada.itens.append(
                Item(id=f"{secao.chave}-{i_entrada}-{i_item}", texto=linha[2:].strip())
            )
        else:
            entrada.linhas.append(linha)

    for s in secoes:  # remove a entrada 0 quando ficou vazia
        s.entradas = [e for e in s.entradas if e.titulo or e.linhas or e.itens]

    cargo = cabecalho[0].strip("*") if cabecalho else ""
    local_links = cabecalho[1] if len(cabecalho) > 1 else ""
    return CV(nome=nome, cargo=cargo, local_links=local_links, secoes=secoes)


def dados_sensiveis(texto: str) -> list[str]:
    return RE_EMAIL.findall(texto) + RE_TELEFONE.findall(texto)


def main() -> None:
    if not CV_PATH.exists():
        sys.exit(f"Arquivo não encontrado: {CV_PATH}")
    texto = CV_PATH.read_text(encoding="utf-8")

    if dados_sensiveis(texto):
        print("[ATENÇÃO] Achei e-mail ou telefone no CV mestre! Tire antes de usar a API.\n")

    cv = ler_cv(texto)
    print(f"Nome: {cv.nome}\nCargo: {cv.cargo}\nLocal/links: {cv.local_links}\n")

    total = 0
    for s in cv.secoes:
        print(f"== {s.titulo} [{s.chave}]")
        for e in s.entradas:
            if e.titulo:
                print(f"  ### {e.titulo}")
            for linha in e.linhas:
                print(f"     texto: {linha[:70]}")
            for item in e.itens:
                total += 1
                print(f"     {item.id}: {item.texto[:60]}...")
    print(f"\nTotal de bullets: {total}")

    faltando = set(SECOES.values()) - {s.chave for s in cv.secoes}
    if faltando:
        print(f"[ATENÇÃO] Seções esperadas que não encontrei: {sorted(faltando)}")


if __name__ == "__main__":
    main()
"""Bloco 3: monta e escreve o PDF do CV adaptado.

PDF simples para ATS: uma coluna, fonte padrão, texto selecionável, sem
tabelas nem imagens. Depois de gerar, o pypdf lê o PDF e confere se todo o
texto esperado está lá.
"""

from pathlib import Path

from fpdf import FPDF
from pypdf import PdfReader

from cv_tailor.cv_parser import CV

MARGEM = 15

# A fonte padrão do PDF (Helvetica) só aceita Latin-1: troca símbolos fora dele.
TROCAS = {
    "–": "-", "—": "-", "“": '"', "”": '"', "‘": "'", "’": "'",
    "…": "...", "•": "-", "→": "->", "\u00a0": " ",
}


def limpar(texto: str) -> str:
    for antigo, novo in TROCAS.items():
        texto = texto.replace(antigo, novo)
    return texto.encode("latin-1", "replace").decode("latin-1")


def _chave(item_id: str) -> str:
    return item_id.rsplit("-", 1)[0]  # "exp-1-3" -> "exp-1"


def montar_documento(cv: CV, sel: dict, contato: list[str]) -> list[tuple[str, str]]:
    """Lista de (tipo, texto) na ordem em que vai aparecer no PDF."""
    textos = {i.id: i.texto for s in cv.secoes for e in s.entradas for i in e.itens}
    textos.update(sel.get("reescritos", {}))
    partes = [p for p in cv.local_links.split(" | ") if p]
    linha_contato = " | ".join(partes[:1] + contato + partes[1:])
    doc: list[tuple[str, str]] = [
        ("nome", cv.nome),
        ("cargo", cv.cargo),
        ("contato", linha_contato),
    ]

    for s in cv.secoes:
        if s.chave == "resumo":
            doc.append(("secao", s.titulo))
            doc += [("texto", linha) for e in s.entradas for linha in e.linhas]
        elif s.chave == "comp":
            doc.append(("secao", s.titulo))
            doc += [("item", textos[i]) for i in sel["competencias"]]
        elif s.chave in ("exp", "proj"):
            doc.append(("secao", s.titulo))
            entradas = {_chave(e.itens[0].id): e for e in s.entradas if e.itens}
            if s.chave == "proj":
                chaves = [k for k in sel["ordem_projetos"] if k in entradas]
            else:
                chaves = list(entradas)
            for chave in chaves:
                ids = sel["bullets"].get(chave, [])
                if not ids:
                    continue  # projeto sem bullets escolhidos fica de fora
                e = entradas[chave]
                tecnologias = [x for x in e.linhas if x.startswith("**Tecnologias")]
                outras = [x for x in e.linhas if x not in tecnologias]
                doc.append(("titulo", e.titulo))
                doc += [("linha", x) for x in outras]
                doc += [("bullet", textos[i]) for i in ids]
                doc += [("linha", x) for x in tecnologias]
        else:  # formação e qualquer outra seção: entra do jeito que está
            doc.append(("secao", s.titulo))
            doc += [("item", i.texto) for e in s.entradas for i in e.itens]
    return doc


def _bloco(pdf: FPDF, texto: str, tamanho: float, estilo: str = "", altura: float = 5) -> None:
    pdf.set_font("Helvetica", estilo, tamanho)
    pdf.multi_cell(
        0, altura, texto, align="L", markdown="**" in texto,
        new_x="LMARGIN", new_y="NEXT",
    )


def escrever_pdf(doc: list[tuple[str, str]], destino: Path) -> None:
    pdf = FPDF(format="A4")
    pdf.set_margins(MARGEM, MARGEM, MARGEM)
    pdf.set_auto_page_break(auto=True, margin=MARGEM)
    pdf.add_page()

    for tipo, bruto in doc:
        texto = limpar(bruto)
        if tipo == "nome":
            pdf.set_title(f"CV - {texto}")
            _bloco(pdf, texto, 18, "B", 9)
        elif tipo == "cargo":
            _bloco(pdf, texto, 11, "B", 6)
        elif tipo == "contato":
            _bloco(pdf, texto, 9, "", 5)
        elif tipo == "secao":
            pdf.ln(3)
            pdf.set_font("Helvetica", "B", 11)
            pdf.cell(0, 6, texto, new_x="LMARGIN", new_y="NEXT")
            y = pdf.get_y()
            pdf.line(MARGEM, y, pdf.w - MARGEM, y)
            pdf.ln(1.5)
        elif tipo == "titulo":
            pdf.ln(1.5)
            _bloco(pdf, texto, 10.5, "B", 5.5)
        elif tipo == "bullet":
            pdf.set_font("Helvetica", "", 10)
            pdf.set_x(MARGEM + 1)
            pdf.multi_cell(
                pdf.w - MARGEM - pdf.get_x(), 4.8, "- " + texto, align="L",
                markdown="**" in texto, new_x="LMARGIN", new_y="NEXT",
            )
        else:  # texto, item, linha
            _bloco(pdf, texto, 10, "", 4.8)

    destino.parent.mkdir(exist_ok=True)
    pdf.output(str(destino))


def _compacto(texto: str) -> str:
    return "".join(texto.replace("*", "").lower().split())


def verificar_pdf(doc: list[tuple[str, str]], caminho: Path) -> tuple[int, list[str]]:
    """Lê o PDF com o pypdf e devolve (nº de páginas, problemas encontrados)."""
    leitor = PdfReader(str(caminho))
    paginas = [p.extract_text() or "" for p in leitor.pages]
    extraido = _compacto(" ".join(paginas))
    linhas = [_compacto(l) for p in paginas for l in p.splitlines()]
    linhas = [l for l in linhas if l]

    faltando = []
    for tipo, texto in doc:
        esperado = _compacto(limpar(texto))
        if esperado and esperado not in extraido:
            faltando.append(texto[:60])
        elif tipo == "bullet":
            inicio = _compacto("- " + limpar(texto))[:20]
            if not any(l.startswith(inicio) for l in linhas):
                faltando.append(f"[bullet não começa em linha nova] {texto[:45]}")
    return len(leitor.pages), faltando
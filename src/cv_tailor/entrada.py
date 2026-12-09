import sys
from pathlib import Path

MIN_CARACTERES = 200


def ler_texto_obrigatorio(caminho: Path, nome: str) -> str:
    """Lê um texto e para com aviso claro se o arquivo não existir ou estiver vazio/curto."""
    if not caminho.exists():
        sys.exit(f"Erro: {nome} não encontrado em {caminho}")
    texto = caminho.read_text(encoding="utf-8")
    if len(texto.strip()) < MIN_CARACTERES:
        sys.exit(
            f"Erro: o arquivo de {nome} está vazio ou curto demais ({caminho}). "
            "Cole o conteúdo, salve (Ctrl+S) e rode de novo."
        )
    return texto
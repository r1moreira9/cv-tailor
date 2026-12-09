import pytest

from cv_tailor.entrada import ler_texto_obrigatorio


def test_arquivo_vazio_para_com_aviso(tmp_path):
    arq = tmp_path / "vaga.txt"
    arq.write_text("", encoding="utf-8")
    with pytest.raises(SystemExit) as erro:
        ler_texto_obrigatorio(arq, "vaga")
    assert "vazio ou curto" in str(erro.value)


def test_arquivo_so_com_espacos_para_com_aviso(tmp_path):
    arq = tmp_path / "vaga.txt"
    arq.write_text("   \n\n   ", encoding="utf-8")
    with pytest.raises(SystemExit):
        ler_texto_obrigatorio(arq, "vaga")


def test_arquivo_inexistente_para_com_aviso(tmp_path):
    with pytest.raises(SystemExit) as erro:
        ler_texto_obrigatorio(tmp_path / "nao_existe.txt", "vaga")
    assert "não encontrado" in str(erro.value)


def test_arquivo_valido_devolve_texto(tmp_path):
    arq = tmp_path / "vaga.txt"
    texto = "Vaga de QA com Python e pytest. " * 10
    arq.write_text(texto, encoding="utf-8")
    assert ler_texto_obrigatorio(arq, "vaga") == texto
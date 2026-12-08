import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from reformular import _motivo_reprovacao, _perdidas, reformular

ORIGINAL = "Planejei e executei testes manuais, smoke e regressivos em projetos pessoais."


def test_perdidas_detecta_palavra_removida():
    novo = "Executei testes manuais e regressivos em projetos pessoais."
    assert "smoke" in _perdidas(ORIGINAL, novo)


def test_perdidas_ignora_flexao_do_verbo():
    assert _perdidas("Garantindo qualidade", "Garantir qualidade") == []


def test_aprova_reescrita_fiel():
    novo = "Executei e planejei testes manuais, smoke e regressivos em projetos pessoais."
    assert _motivo_reprovacao(ORIGINAL, novo, set()) is None


def test_barra_texto_vazio():
    assert _motivo_reprovacao(ORIGINAL, "  ", set()) == "texto vazio"


def test_barra_numero_novo():
    novo = ORIGINAL + " 50"
    assert "número novo" in _motivo_reprovacao(ORIGINAL, novo, set())


def test_barra_ressalva_perdida():
    novo = "Planejei e executei testes manuais, smoke e regressivos."
    assert "ressalva" in _motivo_reprovacao(ORIGINAL, novo, set())


def test_barra_palavra_de_gap():
    novo = "Planejei e executei testes manuais, smoke e regressivos em projetos pessoais com Kubernetes."
    assert _motivo_reprovacao(ORIGINAL, novo, {"kubernetes"}) is not None


def test_barra_texto_muito_maior():
    novo = ORIGINAL + " " + "teste " * 30
    assert "maior" in _motivo_reprovacao(ORIGINAL, novo, set())

def test_reformular_aceita_barra_e_ignora_id_inexistente():
    bullets = {
        "exp-1-1": "Validei APIs REST com Postman, garantindo a integridade das integrações.",
        "exp-1-2": ORIGINAL,
    }

    def gemini_falso(system, conteudo):
        return {
            "reescritos": {
                "exp-1-1": "Validei APIs REST utilizando Postman, garantindo a integridade das integrações.",
                "exp-1-2": "Planejei testes manuais em projetos pessoais com 99 cenários.",
                "exp-9-9": "qualquer coisa",
            }
        }

    aceitos, avisos = reformular(bullets, "resumo", [], gemini_falso)

    assert list(aceitos) == ["exp-1-1"]
    assert any("exp-1-2" in a and "número novo" in a for a in avisos)
    assert any("exp-9-9" in a and "inexistente" in a for a in avisos)


def test_reformular_resposta_invalida_mantem_originais():
    aceitos, avisos = reformular({"exp-1-1": "texto"}, "resumo", [], lambda s, c: {"reescritos": "lixo"})
    assert aceitos == {}
    assert len(avisos) == 1
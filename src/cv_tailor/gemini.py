import os
import time

from google import genai
from google.genai import errors, types

ESPERAS = [5, 15, 30]  # segundos entre tentativas
CODIGOS_TEMPORARIOS = (500, 503, 504)
TIMEOUT_MS = 90_000  # 90s por tentativa; depois disso desiste e tenta de novo


def criar_cliente():
    """Cliente do Gemini com timeout e sem o retry interno do SDK."""
    return genai.Client(
        api_key=os.environ["GEMINI_API_KEY"],
        http_options=types.HttpOptions(
            timeout=TIMEOUT_MS,
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )


def gerar_com_retry(client, **kwargs):
    """Chama o Gemini e tenta de novo se o erro for temporario ou der timeout."""
    for tentativa in range(len(ESPERAS) + 1):
        ultima = tentativa == len(ESPERAS)
        try:
            inicio = time.time()
            resposta = client.models.generate_content(**kwargs)
            print(f"   (Gemini respondeu em {time.time() - inicio:.1f}s)")
            return resposta
        except errors.APIError as e:
            if e.code not in CODIGOS_TEMPORARIOS or ultima:
                raise
            motivo = f"sobrecarregado ({e.code})"
        except Exception as e:
            if "Timeout" not in type(e).__name__ or ultima:
                raise
            motivo = f"demorou mais de {TIMEOUT_MS // 1000}s"
        espera = ESPERAS[tentativa]
        print(f"Gemini {motivo}. Tentando de novo em {espera}s...")
        time.sleep(espera)
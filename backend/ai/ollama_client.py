import ollama

OLLAMA_HOST = "http://127.0.0.1:11434"
DEFAULT_MODEL = "qwen3-coder:30b"

client = ollama.Client(host=OLLAMA_HOST)


def get_models():
    response = client.list()
    return [
        {
            "name": model.model,
            "size_bytes": model.size,
            "parameter_size": model.details.parameter_size,
            "quantization": model.details.quantization_level,
        }
        for model in response.models
    ]


def test_model():
    response = client.chat(
        model=DEFAULT_MODEL,
        messages=[
            {
                "role": "user",
                "content": "Reply with exactly: PANEL DESIGNER AI CONNECTION SUCCESSFUL"
            }
        ],
        options={"temperature": 0}
    )
    return response.message.content

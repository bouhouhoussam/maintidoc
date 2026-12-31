# Image unique des services MaintiDoc. Les modèles restent dans Ollama, sur la machine hôte.
FROM python:3.12-slim
RUN pip install --no-cache-dir uv==0.13.0
WORKDIR /app
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PYTHONUNBUFFERED=1 PATH=/app/.venv/bin:$PATH

# versions figées par uv.lock ; torch et CLIP (plusieurs Go) ne servent qu'à la recherche d'images de l'étape 1
COPY pyproject.toml uv.lock README.md ./
RUN uv export --frozen --no-dev --no-hashes --no-emit-project --prune torch --prune open-clip-torch -o /tmp/r.txt \
    && uv venv -q && uv pip install --no-cache -r /tmp/r.txt
COPY src ./src
RUN uv pip install --no-cache --no-deps .

RUN useradd --create-home maintidoc
USER maintidoc

# Imagem isolada da fábrica: Manim CE + ffmpeg + voz brasileira (Piper).
FROM manimcommunity/manim:v0.22.1
USER root
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core curl \
 && rm -rf /var/lib/apt/lists/*
RUN python -m venv /opt/piper && /opt/piper/bin/pip install --no-cache-dir piper-tts==1.9.3
# Voz "faber" (pt-BR, licença CC0)
RUN mkdir -p /opt/vozes && cd /opt/vozes \
 && B=https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/faber/medium \
 && curl -fsSLO $B/pt_BR-faber-medium.onnx && curl -fsSLO $B/pt_BR-faber-medium.onnx.json
COPY fabrica_cena.py executar.py narrar.py montar.py documentar.py /fabrica/
ENV PYTHONPATH=/fabrica PYTHONDONTWRITEBYTECODE=1 HOME=/tmp
USER manimuser
WORKDIR /trabalho

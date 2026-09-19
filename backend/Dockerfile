FROM python:3.11-slim AS base
WORKDIR /app

# Layer 5 / Step 2 — install tesseract-ocr at the OS level so the
# LocalOCRProvider can perform real OCR on image-based PDFs / images.
# Text-native PDFs do NOT require tesseract (pdfplumber/pymupdf only).
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        tesseract-ocr \
        tesseract-ocr-eng \
        libgl1 \
        libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

ENV POETRY_VERSION=1.8.2
RUN pip install "poetry==$POETRY_VERSION"
RUN poetry config virtualenvs.create false
COPY pyproject.toml poetry.lock ./
RUN poetry install --no-root --only main

FROM base AS dev
WORKDIR /app
COPY . .
EXPOSE 8000
CMD ["poetry", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]

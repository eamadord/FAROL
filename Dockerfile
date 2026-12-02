FROM python:3.11-slim

# Librerías del sistema que necesitan rasterio (libexpat) y onnxruntime (libgomp)
RUN apt-get update \
    && apt-get install -y --no-install-recommends libexpat1 libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN python scripts/descargar_modelo.py && (python scripts/descargar_costa.py || true)

EXPOSE 8000
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8025"]

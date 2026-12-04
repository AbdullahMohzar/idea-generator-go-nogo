FROM python:3.12-slim AS build
WORKDIR /app
COPY services/analyst/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12-slim
RUN useradd -m app
WORKDIR /app
COPY --from=build /install /usr/local
COPY shared/ ./shared/
COPY data/ ./data/
COPY services/kb/src/ ./services/kb/src/
COPY services/analyst/src/ ./analyst/
ENV PYTHONPATH=/app
ENV KB_SNAPSHOT_PATH=/app/data/snapshot_cards.jsonl.gz
USER app
EXPOSE 8000
CMD ["uvicorn", "analyst.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM python:3.12-slim AS build
WORKDIR /app
COPY services/gateway/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12-slim
RUN useradd -m app
WORKDIR /app
COPY --from=build /install /usr/local
COPY shared/ ./shared/
COPY services/gateway/src/ ./services/gateway/src/
COPY services/gateway/alembic/ ./services/gateway/alembic/
COPY services/gateway/alembic.ini ./services/gateway/alembic.ini
ENV PYTHONPATH=/app
USER app
EXPOSE 8000
CMD ["uvicorn", "services.gateway.src.main:app", "--host", "0.0.0.0", "--port", "8000"]

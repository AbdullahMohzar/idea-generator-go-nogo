FROM python:3.12-slim AS build
WORKDIR /app
COPY services/agentops/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12-slim
RUN useradd -m app
WORKDIR /app
COPY --from=build /install /usr/local
COPY shared/ ./shared/
COPY rubrics/ ./rubrics/
COPY config/ ./config/
COPY services/agentops/src/ ./agentops/
RUN mkdir -p /app/traces && chown app:app /app/traces
ENV PYTHONPATH=/app
ENV TRACES_DIR=/app/traces
ENV RUBRICS_DIR=/app/rubrics
ENV CONFIG_DIR=/app/config
USER app
EXPOSE 8000
CMD ["uvicorn", "agentops.main:app", "--host", "0.0.0.0", "--port", "8000"]

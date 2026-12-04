FROM python:3.12-slim AS build
WORKDIR /app
COPY services/tool-layer/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12-slim
RUN useradd -m app
WORKDIR /app
COPY --from=build /install /usr/local
COPY shared/ ./shared/
COPY config/ ./config/
COPY services/tool-layer/src/ ./tool_layer/
ENV PYTHONPATH=/app
ENV ALLOWLIST_PATH=/app/config/allowlist.yaml
USER app
EXPOSE 8000
CMD ["uvicorn", "tool_layer.main:app", "--host", "0.0.0.0", "--port", "8000"]

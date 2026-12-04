FROM python:3.12-slim AS build
WORKDIR /app
COPY services/critic/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12-slim
RUN useradd -m app
WORKDIR /app
COPY --from=build /install /usr/local
COPY shared/ ./shared/
COPY config/ ./config/
COPY services/critic/src/ ./critic/
ENV PYTHONPATH=/app
ENV BUDGETS_PATH=/app/config/budgets.yaml
USER app
EXPOSE 8000
CMD ["uvicorn", "critic.main:app", "--host", "0.0.0.0", "--port", "8000"]

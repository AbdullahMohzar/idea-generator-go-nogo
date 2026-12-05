FROM python:3.12-slim AS build
WORKDIR /app
COPY jobs/evaluation/requirements.txt .
RUN pip install --no-cache-dir --only-binary :all: --prefix=/install -r requirements.txt

FROM python:3.12-slim
RUN useradd -m app
WORKDIR /app
COPY --from=build /install /usr/local
COPY shared/ ./shared/
COPY config/ ./config/
COPY services/verdict/src/ ./services/verdict/src/
COPY services/critic/src/ ./services/critic/src/
COPY eval/ ./eval/
COPY jobs/evaluation/ ./jobs/evaluation/
RUN mkdir -p /app/eval/results && chown -R app:app /app/eval/results
ENV PYTHONPATH=/app
USER app
ENTRYPOINT ["python", "-m", "jobs.evaluation.run_eval"]

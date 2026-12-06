FROM python:3.12-alpine AS build
WORKDIR /app
COPY services/scorer/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt \
    && pip install --no-cache-dir --prefix=/install --only-binary :all: \
       --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu \
       llama-cpp-python==0.3.19

FROM python:3.12-alpine
RUN apk add --no-cache libgomp libstdc++ \
    && adduser -D -u 1000 app
WORKDIR /app
COPY --from=build /install /usr/local
COPY shared/ ./shared/
COPY rubrics/ ./rubrics/
COPY services/scorer/src/ ./scorer/
ENV PYTHONPATH=/app
ENV RUBRICS_DIR=/app/rubrics
USER app
EXPOSE 8000
CMD ["uvicorn", "scorer.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM python:3.11-slim
WORKDIR /app
COPY pyproject.toml LICENSE ./
COPY greengap ./greengap
RUN pip install --no-cache-dir .
ENTRYPOINT ["greengap"]

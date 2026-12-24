FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
# The cache stays out of the image; it lets a retried build keep earlier downloads.
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --retries 10 --timeout 60 --resume-retries 10 -r requirements.txt
# Fetch the embedding model into its own layer, so code changes don't repeat it.
COPY search/embedder.py search/embedder.py
RUN python -c "from search.embedder import download; download()"
COPY . .
# Collecting static files loads settings, which needs these names but no database.
RUN DJANGO_SECRET_KEY=build POSTGRES_DB=build POSTGRES_USER=build POSTGRES_PASSWORD=build \
    python manage.py collectstatic --noinput
RUN useradd --create-home app
USER app

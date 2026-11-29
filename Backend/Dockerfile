FROM python:3.13-slim

WORKDIR /app

# requirements.txt is a hash-locked file (see requirements.in); every package
# installs from a prebuilt wheel, including psycopg2-binary, so no compiler or
# libpq headers are needed. Test tooling lives in requirements-dev.txt and is
# not installed here.
COPY requirements.txt .
RUN pip install --no-cache-dir --require-hashes -r requirements.txt

COPY . .

# Run as an unprivileged user.
RUN useradd --create-home --uid 10001 app
USER app

EXPOSE 8000

# --no-access-log: the app writes its own structured access log (app.access)
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]

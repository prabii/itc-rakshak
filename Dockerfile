FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY rakshak ./rakshak
COPY static ./static
COPY sample_data ./sample_data
RUN useradd -m app && chown -R app /app
USER app
# 1 worker + threads: streaming runs hold a connection open while agents work
CMD exec gunicorn --bind :$PORT --workers 1 --threads 8 --timeout 300 rakshak.app:app

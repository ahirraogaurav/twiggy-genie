FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY twiggy ./twiggy
COPY data ./data

RUN useradd --create-home twiggy

USER twiggy

EXPOSE 8000

CMD ["sh", "-c", "exec python -m uvicorn twiggy.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
# Image de base épinglée par digest : on sait exactement ce qu'on construit
FROM python:3.15.0-slim-trixie@sha256:f5b92f2a669a4c347044f29367f31983280b648250ca94dea66f98c53bc87e58

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && pip uninstall -y pip

COPY coffre/ ./coffre/

# Le service ne tourne jamais en root
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin coffre
USER 10001

EXPOSE 8000
CMD ["uvicorn", "coffre.api:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]

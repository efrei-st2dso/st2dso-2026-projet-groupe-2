# Image de base épinglée par digest : on sait exactement ce qu'on construit
FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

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

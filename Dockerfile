FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    DRISHTI_DB=/data/drishti.db DRISHTI_WEB_DIR=/app/web
WORKDIR /app/backend
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ /app/backend/
COPY web/ /app/web/
VOLUME ["/data"]
EXPOSE 8000
CMD ["uvicorn", "drishti.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]

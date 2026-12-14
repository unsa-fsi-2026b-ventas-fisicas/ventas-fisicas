FROM node:22-bookworm-slim AS interfaz
WORKDIR /src
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app/backend
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=interfaz /src/dist /app/frontend/dist
RUN useradd --create-home punto
USER punto
EXPOSE 8000
CMD ["sh","-ec","python manage.py migrate && python manage.py preparar_caja && exec gunicorn --bind 0.0.0.0:8000 --workers 2 config.wsgi:application"]

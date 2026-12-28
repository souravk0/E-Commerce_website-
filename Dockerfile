FROM node:22-alpine AS ui
WORKDIR /src
COPY package*.json ./
RUN npm ci
COPY app.* ./
RUN npm run build
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY market market
COPY store store
COPY manage.py verify_public.py ./
COPY --from=ui /src/store/static store/static
RUN SECRET_KEY=build-only python manage.py collectstatic --noinput
USER 10001
CMD ["sh","-c","python manage.py migrate --noinput && python manage.py catalog && exec gunicorn market.wsgi:application -b 0.0.0.0:8000 --workers ${WEB_WORKERS:-2} --timeout 60"]

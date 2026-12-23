FROM node:22-alpine AS assets
WORKDIR /web
RUN npm install --no-audit --no-fund vue@3.5.13 element-plus@2.9.7 axios@1.13.5
COPY static/index3.html .
RUN mkdir vendor && cp node_modules/vue/dist/vue.global.js node_modules/element-plus/dist/index.css node_modules/element-plus/dist/index.full.js node_modules/axios/dist/axios.min.js vendor/ && sed -i -E 's@https://unpkg[.]com/[^/]+/dist/@/vendor/@g' index3.html

FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HF_HOME=/app/cache ANONYMIZED_TELEMETRY=False
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 ca-certificates && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu && pip install --no-cache-dir -r requirements.txt && pip check
COPY *.py ./
COPY agents/ agents/
COPY api/ api/
COPY core/ core/
COPY database/ database/
COPY schemas/ schemas/
COPY services/ services/
COPY static/ static/
COPY --from=assets /web/vendor/ static/vendor/
COPY --from=assets /web/index3.html static/index3.html
RUN useradd -m assistant && mkdir -p database/data data cache && chown assistant database/data data cache
USER assistant
RUN DEEPSEEK_FLASH_KEY=build-check DEEPSEEK_FLASH_URL=https://example.invalid/v1 python -c "import main; assert {'/', '/api/documents', '/api/interviews', '/healthz'} <= set(main.app.openapi()['paths']); assert all((main.BASE_DIR / 'static/vendor' / f).is_file() for f in ['vue.global.js','index.css','index.full.js','axios.min.js'])"
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=90s CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/healthz',timeout=4)"
CMD ["uvicorn","main:app","--host","0.0.0.0","--port","8000","--workers","1"]

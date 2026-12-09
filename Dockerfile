FROM python:3.12.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 WEB_HOST=0.0.0.0 INTERFACE_BIND_HOST=0.0.0.0
COPY requirements.lock pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir -r requirements.lock && pip install --no-cache-dir --no-deps --no-build-isolation .
COPY simulations ./simulations
RUN useradd --uid 10001 --create-home simulator
USER simulator
EXPOSE 8000 5020
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=2)"
CMD ["industrial-simulator"]

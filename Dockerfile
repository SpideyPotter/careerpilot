FROM python:3.12-slim AS control
WORKDIR /app
COPY requirements-control.lock .
RUN pip install --no-cache-dir -r requirements-control.lock
COPY . .
RUN pip install --no-deps .
ENV PYTHONUNBUFFERED=1
CMD ["python", "-m", "uvicorn", "careerpilot.api:app", "--host", "0.0.0.0", "--port", "8000"]

FROM python:3.12-slim AS research
WORKDIR /app
COPY requirements-research.lock .
RUN pip install --no-cache-dir -r requirements-research.lock
COPY . .
RUN pip install --no-deps .
ENV PYTHONUNBUFFERED=1
CMD ["python", "-m", "uvicorn", "careerpilot.a2a_server:app", "--host", "0.0.0.0", "--port", "9001"]

FROM python:3.12-slim

# Send print() output straight to stdout so `kubectl logs` shows it immediately.
ENV PYTHONUNBUFFERED=1

WORKDIR /usr/src/app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py .

USER 1000
CMD ["python", "app.py"]

FROM python:3.12-slim

# Send print() output straight to stdout so `kubectl logs` shows it immediately.
ENV PYTHONUNBUFFERED=1

WORKDIR /usr/src/app
COPY app.py .

CMD ["python", "app.py"]

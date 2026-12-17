FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY poller.py ./poller.py
RUN useradd -m polleruser && chown -R polleruser:polleruser /app
USER polleruser
CMD ["python", "poller.py"]

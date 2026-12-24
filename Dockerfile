FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY agente/ agente/
COPY bot.py .
RUN useradd --create-home bot && mkdir datos && chown bot datos
USER bot
CMD ["python", "bot.py"]

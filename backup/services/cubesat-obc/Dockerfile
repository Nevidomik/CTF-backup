FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY obc.py .
EXPOSE 1234
CMD ["python", "-u", "obc.py"]
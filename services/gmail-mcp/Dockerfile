FROM python:3.13-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY server.py auth.py calendar_tools.py ./

RUN mkdir -p /data

EXPOSE 8765 3030

CMD ["python", "server.py"]

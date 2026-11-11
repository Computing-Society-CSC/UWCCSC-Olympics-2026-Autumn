FROM python:3.11-slim           
                      
# Pass variable container settings with docker run -e or --env-file .env.
# Defaults keep the listening port aligned with EXPOSE; port 80 requires root in the container.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FLASK_ENV=production \
    HOST=0.0.0.0 \
    PORT=5000 \
    DEBUG=false

WORKDIR /app

# Install dependencies first for better layer caching
COPY requirements.txt /app/requirements.txt
RUN apt-get update && apt-get install -y gcc python3-dev libffi-dev libssl-dev
< requirements.txt
RUN python3 -m pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple -r requi>
# Copy application code
COPY . /app

EXPOSE 5000

CMD ["python3", "run.py"]
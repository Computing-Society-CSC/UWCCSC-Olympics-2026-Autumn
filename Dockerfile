FROM opencloudos/opencloudos:8.6

# Basic Python runtime
RUN dnf -y update \
    && dnf -y install python3 python3-pip \
    && dnf clean all \
    && rm -rf /var/cache/dnf

# 容器内的可变配置请通过 docker run -e 或 --env-file .env 传入；
# 这里给出默认值，使容器内监听端口与 EXPOSE 保持一致（80 端口在容器内需 root 权限）
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FLASK_ENV=production \
    HOST=0.0.0.0 \
    PORT=5000 \
    DEBUG=false

WORKDIR /app

# Install dependencies first for better layer caching
COPY requirements.txt /app/requirements.txt
RUN python3 -m pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . /app

EXPOSE 5000

CMD ["python3", "run.py"]

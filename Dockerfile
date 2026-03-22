FROM opencloudos/opencloudos:8.6

# Basic Python runtime
RUN dnf -y update \
    && dnf -y install python3 python3-pip \
    && dnf clean all \
    && rm -rf /var/cache/dnf

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FLASK_ENV=production

WORKDIR /app

# Install dependencies first for better layer caching
COPY requirements.txt /app/requirements.txt
RUN python3 -m pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . /app

EXPOSE 5000

CMD ["python3", "run.py"]

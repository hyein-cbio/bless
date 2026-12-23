FROM ubuntu:24.04
RUN apt-get update && apt-get install -y --no-install-recommends python3 strace tabix \
    && rm -rf /var/lib/apt/lists/*
ENV PYTHONDONTWRITEBYTECODE=1 LC_ALL=C
WORKDIR /tmp
ENTRYPOINT ["python3", "/verify/check.py"]

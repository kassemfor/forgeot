FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
    bash \
    ca-certificates \
    curl \
    cron \
    dnsutils \
    git \
    iproute2 \
    iptables \
    iputils-ping \
    jq \
    nano \
    net-tools \
    netcat-openbsd \
    openssh-server \
    procps \
    python3 \
    python3-pip \
    python3-venv \
    sqlite3 \
    sudo \
    tcpdump \
    ufw \
    unzip \
    vim \
    && rm -rf /var/lib/apt/lists/*

RUN pip3 install --break-system-packages --no-cache-dir \
    pymodbus==3.16.3 \
    pyserial==3.5 \
    pytest==8.3.5 \
    httpx==0.28.1 \
    paho-mqtt==2.2.0

# Configure isolated non-root engineering user with lab sudo inside container only
RUN useradd -m -s /bin/bash engineer && \
    echo "engineer ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/engineer && \
    chmod 0440 /etc/sudoers.d/engineer && \
    mkdir -p /var/run/sshd /home/engineer/labs /home/engineer/workspace && \
    chown -R engineer:engineer /home/engineer

USER engineer
WORKDIR /home/engineer/workspace
CMD ["sleep", "infinity"]

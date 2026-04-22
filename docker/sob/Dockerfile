FROM rust:1.86-bookworm

ARG DEBIAN_FRONTEND=noninteractive

# Toolchain for Bitcoin Core builds, Braidpool builds, and Python test execution.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        bash \
        build-essential \
        ca-certificates \
        cmake \
        curl \
        git \
        jq \
        libboost-dev \
        libevent-dev \
        libsqlite3-dev \
        libssl-dev \
        libzmq3-dev \
        ninja-build \
        pkgconf \
        procps \
        python-is-python3 \
        python3 \
        python3-pip \
        python3-venv \
        tini \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace/braidpool

COPY tests/requirements.txt /tmp/braidpool-test-requirements.txt

RUN python3 -m venv /opt/braidpool-venv \
    && /opt/braidpool-venv/bin/python -m pip install --upgrade pip \
    && /opt/braidpool-venv/bin/python -m pip install --no-cache-dir -r /tmp/braidpool-test-requirements.txt

ENV PATH="/opt/braidpool-venv/bin:/usr/local/cargo/bin:${PATH}"

ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["bash"]
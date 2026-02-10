FROM dockerhub.paypalcorp.com/core-data-platform/python:3.11-slim-buster

# Setup env
ENV LANG=C.UTF-8 \
    LC_ALL=en_US.UTF-8 \
    PIP_ROOT_USER_ACTION=ignore \
    PIP_INDEX_URL=https://artifactory.paypalcorp.com/artifactory/api/pypi/paypal-python-all/simple
USER root

# Fix for Debian Buster EOL - use archive repositories
RUN echo "deb http://archive.debian.org/debian/ buster main contrib non-free" > /etc/apt/sources.list && \
      echo "deb http://archive.debian.org/debian-security/ buster/updates main contrib non-free" >> /etc/apt/sources.list && \
      apt-get -o Acquire::Check-Valid-Until=false update && \
      apt-get install -y pkg-config python3-dev default-libmysqlclient-dev build-essential vim

# Install common Linux utilities and developer tools
RUN apt-get update && apt-get install -y --no-install-recommends \
    # SSH utilities
    openssh-client \
    # Process utilities
    procps \
    # Network utilities
    iputils-ping \
    curl \
    wget \
    netcat-openbsd \
    # Text editor
    vim-tiny \
    # Text processing
    grep \
    sed \
    gawk \
    # Archive utilities
    tar \
    gzip \
    # Developer tools
    git \
    make \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Use zulu jdk
RUN wget https://artifactory.paypalcorp.com/artifactory/generic-uploads/raptor_ci_jdk_packages/zulujdk17-linux.tar.gz
RUN tar -xzvf zulujdk17-linux.tar.gz
RUN chmod 777 -R /JDK-17.0.15_zulu_v1
RUN rm zulujdk17-linux.tar.gz
# RUN sudo apt-get update && sudo apt-get install -y vim && sudo apt-get install -y jq
# RUN sudo apt-get install -y vim && sudo apt-get install -y jq
ENV PATH="/JDK-17.0.15_zulu_v1/bin:${PATH}"

# Set working directory
WORKDIR /app

# Copy requirements and install Python dependencies
# Use PayPal Artifactory PyPI mirror and trusted hosts for SSL issues
COPY requirements.txt .
RUN pip install --timeout=600 -r requirements.txt

# Copy application code
COPY app/ ./app/
COPY alembic/ ./alembic/
COPY alembic.ini .
COPY config/ ./config/

# Expose port
EXPOSE 8000

# Run the application with increased timeout for long-running RCA requests
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--timeout-keep-alive", "300"]

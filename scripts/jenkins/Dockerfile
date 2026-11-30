FROM jenkins/jenkins:2.479.2-lts-jdk17
USER root
RUN apt-get update && apt-get install -y --no-install-recommends docker.io curl python3 python3-pip python3-yaml \
    && curl -fsSL -o /usr/local/bin/kubectl https://dl.k8s.io/release/v1.31.3/bin/linux/amd64/kubectl && chmod +x /usr/local/bin/kubectl \
    && rm -rf /var/lib/apt/lists/*
USER jenkins

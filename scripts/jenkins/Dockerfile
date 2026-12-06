FROM jenkins/jenkins:2.541.3-lts-jdk17
USER root
RUN apt-get update && apt-get install -y --no-install-recommends docker.io curl python3 python3-pip python3-yaml python-is-python3 \
    && curl -fsSL -o /usr/local/bin/kubectl https://dl.k8s.io/release/v1.31.3/bin/linux/amd64/kubectl && chmod +x /usr/local/bin/kubectl \
    && rm -rf /var/lib/apt/lists/*
RUN command -v docker || (apt-get update && apt-get install -y --no-install-recommends docker-cli && rm -rf /var/lib/apt/lists/*)
RUN jenkins-plugin-cli --plugins workflow-aggregator git credentials-binding plain-credentials timestamper
USER jenkins

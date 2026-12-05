FROM jenkins/jenkins:2.580.3-lts-jdk21
USER root

ARG KUBECTL_VERSION=v1.31.4
ARG KUBECTL_SHA256=298e19e9c6c17199011404278f0ff8168a7eca4217edad9097af577023a5620f

RUN apt-get -o Acquire::ForceIPv4=true update && \
    apt-get -o Acquire::ForceIPv4=true install -y --no-install-recommends ca-certificates curl docker-cli && \
    curl --proto '=https' --tlsv1.2 -fsSL "https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/amd64/kubectl" -o /usr/local/bin/kubectl && \
    echo "${KUBECTL_SHA256}  /usr/local/bin/kubectl" | sha256sum -c - && \
    chmod 0755 /usr/local/bin/kubectl && \
    rm -rf /var/lib/apt/lists/*

USER jenkins
RUN jenkins-plugin-cli --plugins git workflow-aggregator credentials-binding pipeline-stage-view

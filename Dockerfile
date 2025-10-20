FROM debian:bullseye-slim
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \ 
    default-jdk \
    python3 \
    python3-pip \
    ca-certificates \
    curl \
    gcc \
    build-essential \
&& apt-get clean \
&& rm -rf /var/lib/apt/lists/*

RUN java -version && javac --version

WORKDIR /runner
COPY runner/ /runner/

RUN ls /runner
RUN python3 -m pip install -r /runner/requirements.txt

CMD ["python3", "/runner/runner.py", "/job_config.json"]
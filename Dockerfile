FROM eclipse-temurin:21-jdk-noble
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-venv ca-certificates curl build-essential valgrind \
 && apt-get clean && rm -rf /var/lib/apt/lists/*

ENV VIRTUAL_ENV=/opt/venv
RUN python3 -m venv "$VIRTUAL_ENV"
ENV PATH="$VIRTUAL_ENV/bin:$PATH"

RUN java -version && javac --version

# Rust toolchain (rustc + cargo), pinned for reproducible grading. Installed system-wide so
# rustc/cargo are on PATH for every command. Grading containers have no network, so cargo is
# forced offline: submissions can't depend on crates.io crates.
ENV RUSTUP_HOME=/usr/local/rustup \
    CARGO_HOME=/usr/local/cargo \
    PATH=/usr/local/cargo/bin:$PATH \
    CARGO_NET_OFFLINE=true
ARG RUST_VERSION=1.91.0
RUN curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs \
    | sh -s -- -y --no-modify-path --profile minimal --default-toolchain ${RUST_VERSION} \
 && chmod -R a+rwX "$RUSTUP_HOME" "$CARGO_HOME" \
 && rustc --version && cargo --version

WORKDIR /runner
COPY runner/requirements.txt /runner/requirements.txt
RUN pip install --no-cache-dir -r /runner/requirements.txt
COPY runner/ /runner/

CMD ["python3", "/runner/runner.py", "/job_config.json"]
# Binary-only deployment: ship the prebuilt stripped binary that sits next to this
# Dockerfile, so defenders can patch ./uplink in place and `docker compose up -d
# --build` without extracting it from a container.
FROM debian:bookworm-slim
COPY uplink /usr/local/bin/uplink
RUN chmod +x /usr/local/bin/uplink
EXPOSE 9000
CMD ["/usr/local/bin/uplink"]
ubuntu@ip-10-0-200-124:~/arena
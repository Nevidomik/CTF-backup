FROM debian:stable-slim
WORKDIR /opt/eps
COPY eps /opt/eps/eps
RUN chmod +x /opt/eps/eps
EXPOSE 2300
CMD ["/opt/eps/eps"]
FROM alpine:3

RUN apk add --no-cache iptables iproute2

COPY firewall.sh /firewall.sh
RUN chmod +x /firewall.sh

CMD ["/firewall.sh"]

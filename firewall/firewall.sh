#!/bin/sh
set -eu

INBOUND_PORT="${INBOUND_PORT:-8080}"

# Flush existing rules so container restarts do not duplicate them.
iptables -F INPUT
iptables -F OUTPUT

# Default deny.
iptables -P INPUT DROP
iptables -P OUTPUT DROP
iptables -P FORWARD DROP

# Always allow loopback.
iptables -A INPUT  -i lo -j ACCEPT
iptables -A OUTPUT -o lo -j ACCEPT

# Reject invalid tracked packets
iptables -A INPUT  -m conntrack --ctstate INVALID -j DROP
iptables -A OUTPUT -m conntrack --ctstate INVALID -j DROP

# Permit replies, but not unrelated new connections
iptables -A INPUT  -m conntrack --ctstate ESTABLISHED -j ACCEPT
iptables -A OUTPUT -m conntrack --ctstate ESTABLISHED -j ACCEPT

# -------------------------
# Inbound allowlist
# -------------------------
# # Comma-separated source IPs/CIDRs
# echo "${ALLOW_INBOUND_IPS:-}" | tr ',' '\n' | while read src; do
#   [ -n "$src" ] && iptables -A INPUT -p tcp --dport "$INBOUND_PORT" -s "$src" -j ACCEPT
# done

# Comma-separated source IPs/CIDRs and destination ports
echo "${ALLOW_INBOUND_IPS:-}" | tr ',' '\n' | while IFS= read -r src; do
  [ -n "$src" ] && iptables -A INPUT -p tcp -s "$src" -m multiport --dports "$INBOUND_PORT" -m conntrack --ctstate NEW -j ACCEPT
done

# -------------------------
# Outbound allowlist
# -------------------------
# Comma-separated destination IPs/CIDRs
echo "${ALLOW_IPS:-}" | tr ',' '\n' | while read dst; do
  [ -n "$dst" ] && iptables -A OUTPUT -d "$dst" -j ACCEPT
done

# Drop everything else explicitly.
iptables -A INPUT -j DROP
iptables -A OUTPUT -j DROP

tail -f /dev/null

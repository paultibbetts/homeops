# Speech-to-speech ingress

`https://speech.cloud.paultibbetts.uk/v1` is the client API base. The private
DNS name resolves to the existing ingress, which uses the Cloudflare DNS-01
issuer and proxies WebSocket upgrades on GET `/v1/realtime` to
`10.1.21.85:8765` without rewriting the path or query. There is no configured
WebSocket lifetime or idle timeout; established streams can be closed on Caddy
reload after the configured five-minute delay.

The site accepts only peers at `10.1.21.214`, matching the Strata ingress.
Confirm the actual Open WebUI connection source: Kubernetes SNAT, another node,
or a browser connecting directly can cause a different peer address and a 403.
This restriction identifies a network address, not an application.

The upstream speech server has no client authentication. Caddy therefore checks
a separate bearer token stored in `group_vars/ingress/vault-speech.yaml` and
injected through the existing protected Caddy systemd environment file. Access
the encrypted variable with Ansible Vault when configuring the client; do not
commit or log its plaintext. Confirm the Open WebUI Realtime client can send
the required Authorization header in its actual WebSocket connection. Requests
without the correct token receive 401 from allowed client addresses. No access
log is configured for this site.

The ingress-to-Windows connection uses plain HTTP: audio and bearer headers are
exposed to that network and the upstream host is not authenticated. Restrict
Windows firewall access to port 8765 from ingress `10.1.21.9` on the Private
profile, and ensure any WSL forwarding and WSL firewall apply equivalent
restrictions. The upstream accepts unauthenticated connections, so direct access
to WSL or a broadly bound port forward bypasses Caddy's authentication.

When checked before service deployment, connecting from ingress to
`10.1.21.85:8765` timed out. Once the WSL service is running, confirm its WSL
listener and whether the Windows LAN address reaches it. If WSL networking
requires Windows-to-WSL forwarding, arrange a persistent forward on Windows
that tracks any changing WSL address and applies the restricted firewall rule;
do not create a public or unrestricted forward. Verify the source address on
Windows. This repository does not configure Windows or WSL.

After deploying ingress and the speech service, test valid and invalid tokens,
disallowed source addresses and paths, a real WebSocket upgrade with query
parameters, idle and long-running sessions, speech traffic, and recovery when
the service is stopped and restarted. Also verify that the normal public TLS
certificate validates and unrelated Caddy sites remain available. Preserve
tokens and audio data during diagnostics. Do not assume Open WebUI supports the
Realtime API and authentication combination until the end-to-end test passes.

# Windows Strata ingress

The Caddy site uses the existing Cloudflare DNS-01 issuer
for `https://strata.cloud.paultibbetts.uk`. The ingress host's route to the
Windows PC selects `10.1.21.9`; Caddy shares the host network namespace and the
host NAT table had no translation rules when checked. Configure the Windows
firewall to allow this source to the confirmed Strata port on the Private
profile. Confirm the source address on Windows when testing.

Pi-hole had a dynamic lease for `D8:5E:D3:E5:3D:0C` at `10.1.21.85`, but no
matching static reservation or DNS entry when checked. Configure the static
lease as `D8:5E:D3:E5:3D:0C,10.1.21.85,gaming-pc`; ensure there is no competing
reservation. Add internal DNS records for `gaming-pc.infra.home.arpa` pointing
to `10.1.21.85`, and `strata.cloud.paultibbetts.uk` pointing to the ingress VM
(`10.1.21.9`, or a CNAME to `ingress.cloud.paultibbetts.uk`). These DNS changes
are not yet managed or applied by this change. Terraform manages other Pi-hole
records in the sibling `terraform` directory. Do not publish a public record
or add a tunnel route. DNS-01 issuance does not itself add an address record;
certificate transparency may disclose the hostname.

Confirm the actual listener port and bind address with the Windows handover;
`47832` is provisional and was not reachable from ingress when checked. Once
confirmed, set `ingress_strata_port` to that port and set
`ingress_strata_enabled: true` in the ingress variables before deploying the
ingress playbook. Caddy connects directly to the reserved address
`10.1.21.85`, without using the Windows hostname for the upstream. A stopped or
unreachable Strata should result in a 502; it should recover on a later request
when sharing returns, without affecting other sites.

The ingress permits only requests from `10.1.21.214`, the node currently
selected by LiteLLM, and only GET `/v1/models` and POST
`/v1/chat/completions`. This checks the socket peer, not forwarded headers.
Confirm the source address actually seen at ingress: pod routing or moving
LiteLLM can change it. This is node-level, not pod-level, isolation. Other
health or inference routes are denied until verified and explicitly added.
The bearer token is passed through to Strata and should never be put in Caddy
configuration or diagnostic output. This site does not enable access logging.

TLS terminates at ingress. The connection from ingress to Windows uses HTTP:
the bearer token, prompts and responses are visible to a network observer, and
the ingress cannot authenticate the Windows server. Windows firewall filtering
and Strata's native API authentication are required; confirm requests without
credentials are rejected. Do not expose this endpoint publicly or rely on the
IP restriction as authentication.

After deployment, verify private DNS from ingress and LiteLLM, client-facing
public certificate verification, upstream connection from ingress,
authenticated model discovery, rejection without credentials, chat, streaming,
source filtering and unrelated Caddy sites. Test disabling and re-enabling
sharing to confirm clean failures and recovery. Avoid printing tokens, prompts,
responses or complete request headers in diagnostics. Use normal TLS
verification; no private CA is needed by LiteLLM for the ingress certificate.

For the later LiteLLM milestone, use its OpenAI-compatible provider with API
base `https://strata.cloud.paultibbetts.uk/v1` and supply the Strata API key
through a Kubernetes Secret. Confirm the exact model ID from authenticated
`/v1/models` before configuring it; `qwen4-35b-a3b-compact` is provisional.
No LiteLLM or Open WebUI changes are included here.

To roll back, disable the site and deploy the ingress playbook; remove the two
DNS entries and reservation only if they are no longer needed. Do not remove
unrelated DNS records or Caddy sites.

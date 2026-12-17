# Private MacBook Ollama ingress

The existing ingress VM serves `https://macbook-ollama.cloud.paultibbetts.uk`
using its Cloudflare DNS-01 configuration. The DNS challenge obtains a public
certificate; it does not create a client-facing DNS record. Add a private
Pi-hole DNS record for this hostname pointing to the ingress VM, currently
`10.1.21.9`, after confirming the address. Ensure the cluster uses a resolver
that can see this record. Do not add a public DNS record or tunnel route for
this private service without reviewing the exposure first. A public certificate
can disclose the hostname in certificate transparency logs.

The private Caddy configuration allows only TCP peers from `10.1.21.214`, the
node selected by the current LiteLLM deployment. This uses the actual socket
peer, not a client-supplied forwarding header. Confirm the source address
observed at ingress: pod networking, SNAT, a proxy, or moving LiteLLM can change
it. Requests from other addresses receive 403. The address restriction identifies
the node, not an individual pod; any process able to send from that address can
attempt authentication. The MacBook still requires its bearer token and limits
the permitted methods and paths. The ingress forwards the token and request
bodies unchanged and does not configure access logging for this site.

The ingress connects directly over HTTP to `10.1.21.115:11435`. The bearer
token, prompts and responses are unencrypted on that network segment, and the
ingress cannot authenticate the upstream server. A network observer or a host
impersonating the MacBook could obtain the token and inference data. The current
ai-share service uses HTTPS: it must be changed separately to serve HTTP before
this ingress route will work. Ollama itself remains on the MacBook's localhost.
No ai-share CA or private key is needed on ingress or in LiteLLM.

After reviewing and approving the change, deploy with the existing ingress
playbook and arrange the private DNS record. Verify certificate issuance, DNS,
the actual LiteLLM node source address, a rejected unauthenticated request,
permitted routes, streaming and tool calls. Do not print tokens or
prompt content during diagnostics. Check any separate infrastructure logs and
upstream proxies for credential or request logging before relying on them.

In a later LiteLLM change, set the Ollama chat provider's API base to
`https://macbook-ollama.cloud.paultibbetts.uk` and supply the existing ai-share
bearer token through a Kubernetes Secret. LiteLLM needs its normal public CA
roots, not the ai-share private CA. Validate the provider's supported endpoints
and tool behavior; the MacBook proxy only allows POST `/api/chat` and
`/api/generate` and GET `/api/tags` and `/api/version`.

When `ai-share off` stops the endpoint, or the MacBook is away or unreachable,
the site returns an upstream error (normally 502); other Caddy sites are
unaffected. Active streams can be interrupted. The MacBook's network monitor
has the limitations documented in ai-share and is not a substitute for turning
sharing off before departure.

To roll back, remove the private site block, deploy the ingress playbook, and
remove the private DNS record. Remove any later LiteLLM model configuration and
token secret separately. Do not stop or reconfigure unrelated Caddy sites.

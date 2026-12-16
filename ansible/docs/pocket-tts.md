# Pocket TTS on the Apps VM

This project is staged for `https://tts.cloud.paultibbetts.uk/v1`. It does
not change the separate `tts.lab.paultibbetts.uk` service. No deployment,
DNS change or live benchmark has been performed by this change.

The pinned image is Polyglot 0.9.1's native AMD64 manifest
`sha256:2391acfd1dcd235ebabc9fbf67c45c1842052e62ef8daef18efa058687f77f92`.
The release source permits Pocket TTS versions newer than 4.0.1, so the
startup wrapper checks that the installed version is exactly 4.0.1 and that
PyTorch is a CPU-only build; it refuses to start otherwise. The installed
versions in this particular image have not yet been verified. The full
`english_2026-10` checkpoint and `eponine` are loaded at startup; the named
Hugging Face volume survives container recreation. It is a downloadable
cache, not a backup of custom voices: this deployment accepts presets only.
No Hugging Face token or GPU is configured. The upstream image's generation
defaults are retained, including its explicit `POCKET_TTS_TEMP=0.7` (the
upstream configuration document separately describes a different default).
Confirm the Kubernetes environment values before interpreting comparisons.
Upstream accepts but ignores the `speed` field; output is at its normal speed.

The Apps VM reported four vCPUs, 7.8 GiB RAM and 5.2 GiB available at
inspection, with guest CPU identification i7-1360P. Other workloads share these
resources. No CPU or memory cap is set; `pocket_tts_threads` defaults to 4 and
sets both `OMP_NUM_THREADS` and `MKL_NUM_THREADS`. This is an initial setting,
not a measured optimum. Start with sufficient free disk and memory and observe
the VM during the first model download and warmup. Neither VM allocations nor
other services are changed.

The backend HTTP listener is on the Compose network only. Wyoming and timing
listeners are disabled. A separate gateway exposes only GET `/v1/models`, GET
`/v1/audio/voices`, and POST `/v1/audio/speech`, requires the bearer key and
accepts connections only from the configured ingress address. It permits one
speech request at a time, returning 429 to another. A second lock inside the
backend keeps this restriction in effect if a gateway request disconnects.
The gateway validates audio types so an upstream WAV fallback is not reported
as MP3 or Opus. Caddy restricts client socket peers to private address ranges;
no public DNS record or tunnel route should be created. The ingress-to-Apps
hop is HTTP, so the key and audio are visible on that network. Docker host
administrators and members of the private Compose network can access the
backend directly. No request or access logs are configured for the gateway;
container logs are rotated.

`voice_fix.py` corrects the 0.9.1 HTTP path, which otherwise falls back to the
default before attempting to load a requested preset. It permits only upstream
built-in preset names, encodes a missing preset for the chosen checkpoint,
and caches the result. File paths, URLs and custom voices are rejected. The
regression checks use fake models; confirm actual `eponine` and `alba` audio
after deployment. This patch depends on 0.9.1 internals and must be reviewed
when changing the image.

## Apply

1. Create a dedicated random URL-safe bearer key of at least 32 characters.
   Use your password manager or another secure generator. Store it as
   `vault_pocket_tts_api_key` in an Ansible Vault encrypted
   `group_vars/apps/vault-pocket-tts.yaml`, using the existing vault password.
   For example, create that file with `ansible-vault create` and enter a YAML
   mapping there. Do not put the key in shell history or an unencrypted file.
2. Create an **internal** Pi-hole DNS record for
   `tts.cloud.paultibbetts.uk` pointing to the ingress VM (`10.1.21.9`), using
   the existing Terraform DNS conventions. The Terraform directory is outside
   this workspace, so no DNS resource has been added here. Do not publish a
   public record or configure a tunnel route.
3. Run the existing Apps playbook with the `pocket-tts` tag and then the
   ingress playbook with the `caddy` tag, using your usual inventory and
   credentials. The regular Apps playbook also includes the role. Review the
   full Caddy configuration and its existing sites before applying ingress.
   The existing Compose helper copies the scripts and starts the project; if a
   mounted script changes later, explicitly recreate the affected container,
   since Compose may not detect changes to bind-mounted file contents.
4. Check private DNS and normal TLS verification from both the MacBook and
   Music Assistant. Confirm Docker networking preserves `10.1.21.9` as the
   gateway's peer address; otherwise it will fail closed with 403. Confirm the
   client's actual source address is allowed by Caddy. Check health, startup
   logs, RAM and disk, and verify other Apps services remain responsive.

The key can later be retrieved privately using `ansible-vault view
group_vars/apps/vault-pocket-tts.yaml`. Avoid copying it into logs or tickets.
The Compose helper renders the key into the Apps VM's mode-0600 `.env` file;
the gateway also receives it as a container environment variable. Grant Docker
host access only to trusted administrators. Rotate the Vault value and
reapply the Apps role to rotate it.

## Client and validation

Music Assistant OpenAI TTS settings: base URL
`https://tts.cloud.paultibbetts.uk/v1`, API key as above, model `polyglot-1`,
format `mp3`, and voice `eponine` (select it for the AI Radio presenter).
Do not reconfigure Music Assistant until validation is complete. The current
provider discovers voice names from the `voices` array, uses MP3 by default,
and has a 120-second synthesis timeout. AAC is intentionally rejected.

With `TTS_API_KEY` set privately in your shell:

```sh
curl -fsS https://tts.cloud.paultibbetts.uk/v1/models -H "Authorization: Bearer $TTS_API_KEY"
curl -fsS https://tts.cloud.paultibbetts.uk/v1/audio/voices -H "Authorization: Bearer $TTS_API_KEY"
curl -fsS https://tts.cloud.paultibbetts.uk/v1/audio/speech \
  -H "Authorization: Bearer $TTS_API_KEY" -H 'Content-Type: application/json' \
  -d '{"model":"polyglot-1","voice":"eponine","response_format":"mp3","input":"Welcome back to the radio."}' \
  -o eponine.mp3
```

Test missing and invalid keys, direct Apps gateway access from a non-ingress
host, management and UI paths, wrong methods, voice URLs/paths, two overlapping
speech requests, and a restart while idle. Test both `alba` and `eponine` by
listening: differing audio files alone do not prove the requested voice was
used. Check that MP3, WAV, Opus and FLAC are actually decodable with `ffprobe`.
The gateway's health check tests the backend health endpoint; readiness follows
model loading and upstream warmup. A first request after readiness is therefore
not a completely cold model load. Capture container startup-to-ready separately.

## Benchmark protocol

Run the exact baseline request from the task with the hostname changed to
`tts.cloud.paultibbetts.uk`. Save the WAV and use the specified `ffprobe`
command. Record first request after startup, at least three warm runs, short
announcements, a representative presenter segment, a longer weather/news
segment and MP3. Use direct curl requests rather than Music Assistant's
24-hour audio cache. Retain timings, audio duration, input and thread count;
calculate latency / duration (real-time factor), duration / latency (speed),
and speed divided by the RK1's approximately 0.24×. Generated audio duration
can vary, so compare ratios, not just raw times.

Measure time to first HTTP byte separately from time to first playable audio;
the pinned HTTP handler constructs the complete audio response before sending
it, and the gateway also buffers the full upstream response. The proxy is not
streaming. During each run record Docker stats, container peak memory from the
cgroup memory peak counter where supported, VM CPU utilisation and steal time,
and CPU throttling counters. Compare thread counts 1, 2 and 4 by changing
`pocket_tts_threads`, reapplying the Apps role and allowing each restart to
finish warmup. Repeat tests under comparable background load; restore the
best setting. A Docker stats sample alone is not a reliable memory peak.
Assess impact on other Apps workloads before choosing a permanent host.

Offline checks: `python3 -m unittest discover -s files/apps/pocket-tts -p
'test_*.py' -v`. These do not validate the real image, actual audio, deployed
network policy or production performance.

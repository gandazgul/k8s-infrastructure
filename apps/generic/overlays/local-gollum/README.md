# Local Gollum pilot

Isolated voice-pipeline candidate for Cerebro. Not the global Home Assistant default.

## Components

- `local-gollum-ollama:11434`: Ollama 0.40.18, image pinned by digest, Qwen3.5 9B.
  One NVIDIA GPU, context 4096, one concurrent sequence, one resident model,
  cloud features disabled. CUDA cache and model weights persist together.
  Post-start warms the model; startup/readiness require the resident model.
- `local-gollum-stt:10300`: Wyoming faster-whisper 3.9.1, image pinned by digest,
  `dropbox-dash/faster-whisper-large-v3-turbo`, CPU/int8, four threads, beam 1.
- Existing `tts.kokoro` / `am_adam` stays unchanged.

Both Services are ClusterIP only. No public ingress or host ports. Pods do not
mount service-account credentials. No change to the NVIDIA device plugin.

The hostpath provisioner reports the backing filesystem capacity rather than an
enforced per-PVC quota: monitor disk space, not just the requested PVC sizes.
Retain the model caches during rollback unless deletion is separately approved.

## Home Assistant

The separate Ollama config entry targets
`http://local-gollum-ollama.default.svc.cluster.local:11434`.
`conversation.local_gollum` uses `qwen3.5:9b`, thinking off, history 10, context
4096. Initial LLM tool access is **off**: validate ordinary questions and synthetic
read-only tool fixtures before granting device access. Never grant administrator
HA tools to the Echo. Do not modify live `.storage` files to create a pipeline.

The intended separate Local Gollum Assist pipeline combines this conversation
agent, the new Wyoming STT entity, and existing Kokoro. Keep the existing global
Gollum preferred pipeline unchanged until user acceptance and explicit promotion.

## Validation and honest performance reporting

Render with `kubectl kustomize apps/generic/overlays/local-gollum`.
For updates, validate with server-side dry-run using the Flux field manager:
`kubectl apply --server-side --field-manager=kustomize-controller --dry-run=server -f rendered.yaml`.
A client-side apply without last-applied annotations may incorrectly retain the
old probe handler when switching from TCP to exec. Do not directly apply the
entire cluster or generated parent bundle as part of this pilot.

Verify `ollama ps` reports 100% GPU and confirm STT CPU mode from its configuration.
Separate cold initialization, warmed inference, STT compute, and end-to-end spoken
latency. Initial cold CUDA/model setup took about 177 seconds; short warmed
synthetic model replies took about 0.1–0.6 seconds. These are **not** end-to-end
Echo timings. The initial ten-question smoke suite had nine literal-keyword
matches; a CO2 answer failed the literal check and included unnecessary numerical
wording. This is a smoke test, not a claim of cloud-model parity.

No household recordings are retained by these tests. Use consented live voice
trials for real-distance recognition/false-trigger acceptance. Keep accepted Echo
wake word, Ding, and volume unchanged during provider trials.

## Rollback

Return the Echo assistant selection to `preferred`; the global Gollum pipeline
was never changed by this deployment. Revert only the pilot GitOps commits and
allow Flux to retire pilot workloads. Preserve Retain PVC data. Do not restart HA,
modify existing Kokoro, or reset credentials as rollback steps.

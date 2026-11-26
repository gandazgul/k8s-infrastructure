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

## Measured pilot checkpoint — 2026-11-26

- Flux child Ready; both Deployments 1/1, zero restarts at checkpoint.
- Ollama reports Qwen3.5 9B 100% GPU, 4096 context, kept resident.
- Ten synthetic read-only tool-selection fixtures: 10/10 correct; no actual HA
  services or household actions executed by those fixtures.
- Twenty clean Kokoro-synthesized phrases: 20/20 normalized exact transcriptions.
  CPU STT median 11.5995s, maximum 13.058s, timed after audio-stop. This FAILS the
  proposed voice response target before conversation and TTS are even included.
  Clean synthesized speech is not evidence of far-field household accuracy.
- Home Assistant local conversation API answered the Paris question and retained
  a synthetic blue-mug reference across two turns. HA Wyoming STT entry loaded
  as `stt.faster_whisper`; conversation entity is `conversation.local_gollum`.
- The separate Assist pipeline and Echo-only voice trial have NOT been completed.
  The global cloud-backed Gollum default and Echo `preferred` remain unchanged;
  accepted Ding and voice volume3 are unchanged. Do not promote this CPU STT pilot.

Scripts under `tests/` run inside the existing HA container (which has Wyoming
and compatible audio modules), e.g. pipe `tests/stt-smoke.py` to
`kubectl exec -i -n default deployment/home-assistant -- python3 -u -`.
Tests synthesize consented fixture text in memory via the existing internal
Kokoro service; they do not record the room or save generated audio. The stored
JSONL files contain synthetic fixture text and timings only.

Next recommendation requires separate approval: review NVIDIA plugin time-slicing
for two explicitly named shared GPU allocations and move STT to a verified
CUDA/Turing-compatible image. This shares GPU memory without hard per-client
memory isolation; it is not a promise of halving the GPU or equal latency.
No sharing configuration or GPU STT image was applied in this approved CPU pilot.

# Local Gollum pilot

Isolated voice-pipeline candidate for Cerebro. Not the global Home Assistant default.

## Components

- `local-gollum-ollama:11434`: Ollama 0.40.18, image pinned by digest, Qwen3.5 9B.
  One explicitly shared NVIDIA allocation, context 4096, one concurrent sequence, one resident model,
  cloud features disabled. CUDA cache and model weights persist together.
  Post-start warms the model; startup/readiness require the resident model.
- `local-gollum-stt:10300`: Wyoming faster-whisper 3.9.1 from the pinned LinuxServer
  GPU image; `dropbox-dash/faster-whisper-large-v3-turbo`, CUDA/float16, four CPU
  threads, beam 1. Same cached weights, local-files-only/offline; direct Python
  entrypoint preserves dropped capabilities without extra s6 init processes.
- Existing `tts.kokoro` / `am_adam` stays unchanged.

Both Services are ClusterIP only. No public ingress or host ports. Pods do not
mount service-account credentials. NVIDIA plugin 0.20.1 advertises two
`nvidia.com/gpu.shared` allocations; each pilot container requests one. This is
time-sharing without VRAM/fault isolation, not two independent GPUs.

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

Verify `ollama ps` reports 100% GPU; check STT CUDA/float16 arguments, supported
compute types, and both GPU processes from HOST `nvidia-smi` (container PID
namespaces can hide the other process from per-container process listings).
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

## GPU revision checkpoint — 2026-11-26

The CPU checkpoint above is retained as historical evidence, not current runtime.
GPU sharing and GPU STT were explicitly approved. All changes remain on
`feat/local-gollum-pilot`; the compatibility branch remains restored.

- Static sharing configuration: `clusters/rafag/LocalGollumGpuSharing.yaml`, mounted
  through existing NVIDIA Helm post-render patches. Preserve existing driver
  mounts, node selection, chart version and CDI strategy. No host sysctl changes.
- The first chart config.map attempt added a configuration sidecar and failed at
  an already-exhausted root-user inotify instance limit (128/128). Static config
  avoids the extra configuration containers and restored the plugin. Changing
  static sharing values later requires a deliberate plugin rollout; it is not
  the chart's dynamic config-manager path.
- GPU STT image:
  `docker.io/linuxserver/faster-whisper:gpu@sha256:90575cd5ebde90e9147def911db6efc18426139fa91b1d7790cd2d86145e09fe`.
  Runtime verifies Wyoming3.9.1/CTranslate2 4.9.1, CUDA available, float16 supported.
  Upstream rhasspy3.9.1 does not publish the attempted GPU tags; no unverified tag
  or extra custom-image build is used.
- Host nvidia-smi confirms Ollama6446MiB + STT2258MiB, total8708/24576MiB.
  Both pilot pods and NVIDIA plugin healthy, zero pilot restarts at checkpoint.
- Same20 clean synthetic phrases:20/20 normalized exact, median0.149s,
  maximum0.511s after audio-stop versus CPU median11.5995s. Read-only tool
  selection10/10 under concurrent synthetic tests; no real household actions.
- These are backend timings, NOT Echo end-of-speech to audible-reply measurements
  or far-field accuracy. The separate HA pipeline/Echo-only trial still requires
  the administrator UI step. Global/default and Echo accepted settings unchanged.
- HA UI route is Lair's managed browser only, not the Mac. HTTPS HA page currently
  shows login. Direct LAN browser navigation was blocked by browser policy; do not
  bypass that policy or weaken authentication. Wait for an administrator sign-in
  on the allowed HTTPS origin before creating the separate Assist pipeline.

The current hardware/recognizer latency gate passes synthetic backend testing;
production promotion still requires the separate voice pipeline, actual Echo
trial, and explicit user acceptance. Retain the working global Gollum throughout.

The actual HA providers were also checked through supported REST endpoints:
`stt.faster_whisper` transcribed a synthetic Paris question successfully,
`conversation.local_gollum` answered it, and `tts.kokoro` generated a 47,324-byte
MP3 response with am_adam. The test audio was not played on the Echo and transient
local audio was deleted. This verifies the provider chain, not a saved Assist
pipeline or end-to-end Echo interaction. The model appended an unnecessary device
disclaimer to one factual answer; voice-style acceptance remains a user test.

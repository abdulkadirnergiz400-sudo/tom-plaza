# Static analysis review

Baseline: run 49147992651 (2 medium, 17 low). This review distinguishes code hardening from accepted, narrowly scoped static-analysis exceptions. No global rule is disabled.

| Rule | Baseline | Disposition |
|---|---:|---|
| B615 | 2 | Local model directories only, remote code disabled, safetensors required for model weights. Remote revision pinning is not applicable to an existing local directory. Owner must verify model provenance and contents; optional ML dependencies require a separate audit. Two inline exceptions. |
| B311 | 3 | Non-cryptographic random generators for mock data, retry jitter and reproducible routing. No credentials generated. Three inline exceptions. |
| B404 | 6 | subprocess imports for Git and local media tools. Six inline exceptions. |
| B603 | 6 | Fixed Git/media commands, list arguments, shell=False, resolved executable paths, timeouts; local audio input also revalidated against archive and hash. Six inline exceptions. |
| B607 | 2 | Git executable resolved to absolute path before use, rather than passing bare command name. |

Assumptions: trusted local operator, checkout, executable installation/PATH and model directories. FFmpeg/FFprobe still process potentially untrusted media and are not sandboxed; keep them updated. The declared Python dependency audit does not cover optional models or system binaries. No claim of zero security risk or full source copyright provenance is made. Verify the new CI results before merge.

The history scanner is limited to reachable blobs and selected credential patterns.

# Core provenance and optional model security review

Reviewed baseline: d465d961143942fc602ba1911a659ee40c1d1ca3 (2026-12-13).

## Evidence and limits
The main-branch commit API returned 59 records, with GitHub attribution to the repository owner and codex. The root commit 04dbbd27d8ba3613c533dcd89ca5c62f039bed1e (Unified Core Rev.1 - Baseline) has no parents and includes 24 of the 26 scoped MIT files. .gitignore and scripts/verify_oss_demo.py were added later. All 26 current files were screened for copyright, SPDX, license and explicit copying/derivation notices; no matches. This is not a similarity scan or proof of original authorship. The initial bulk import has no earlier development history in this repository. Commit authorship is not copyright ownership. The 116-file baseline tree contains no filenames with common model-weight extensions.

Owner approval of the scoped MIT grant is recorded in LICENSE-CORE and LICENSING.md. Owner still needs to verify pre-import origins, rights to any copied material, and applicable AI tool/service terms. Record external source URLs, immutable versions, licenses and notices for any borrowed code. No independent legal attestation is claimed. BOBO and departmental code remain outside the scoped grant.

## Model evidence (upstream only)
- Qwen/Qwen2-VL-2B-Instruct: Apache-2.0; https://huggingface.co/Qwen/Qwen2-VL-2B-Instruct
- faster-whisper software: MIT; https://github.com/SYSTRAN/faster-whisper/blob/master/LICENSE. Exact converted Whisper weights and revision are separate and not yet verified.
- GPT-OSS 20B and 120B: Apache-2.0, see publisher model card and usage policy https://openai.com/index/gpt-oss-model-card/
- Gateway labels, including qwen3.8-27b, and operator-configured Ollama/OpenAI-compatible endpoints do not establish actual model identity, license or server security. No live model was accessed.

## Required local model review
**Sprint 18.1 security hold** — LocalVision is disabled before model loading and again before frame processing. This includes JPEG frames. There is no configuration override. LocalSpeech and FFmpeg sampling are independent. The [Pillow advisory](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9) covers ImageMath integer operations through 13.0.0. The application does not call those operations directly. Keeping Pillow for ReportLab means the package is still present and must still be audited.

Before adding an exact release to `_REVIEWED_VISION_PILLOW`, verify its official distribution, the advisory fix, runtime compatibility and both dependency audits. Test both supported Python versions. Never enable a vulnerable version on Python 3.10 for compatibility. The manifest requirements below continue to apply after the hold is lifted.

LocalVision and LocalSpeech now require manifest_path and manifest_sha256 keyword arguments. The operator must independently review the publisher's immutable source revision, exact license and file inventory, and obtain expected SHA-256 values from trusted reviewed artifacts before loading. Store the JSON manifest outside the model directory and its digest separately in a trusted record. Example schema (illustrative, not approved):

    {"kind":"vision","source":"publisher/model","revision":"<40-character commit hash>","license":"Apache-2.0","reviewed_by":"operator","files":{"model.safetensors":"<64-character SHA-256>"}}

Every local file must match its recorded digest and inventory; unexpected file types and symlinks are rejected. Vision requires safetensors and disables remote code. Speech expects CTranslate2 model.bin; do not substitute PyTorch pickle weights. A self-created manifest without independent source review is not evidence of provenance. Keep the directory read-only to the inference process and prevent concurrent mutation; the check is not an OS sandbox or a cryptographic signature of the publisher. No model weight downloads or inference are part of CI. Model behavior, native-code parsers, model licenses outside the allowlist and actual installed environment still require separate review.

Optional dependency audit resolves a Linux/Python 3.12 environment, not the user's actual computer. Run pip-audit on the dedicated installed inference environment before enabling it. System FFmpeg, GPU drivers and serving processes are outside this Python package scan.

# Setting up Qwen4 locally

Use [README.md](README.md) for the sequence and [models.json](models.json) for the pinned binaries, model files and checksums. Use `recipe.py check` to confirm that the selected model can generate text and complete a tool call before configuring a client.

Check which runtime is active and how much space is free on the selected NVMe drive. Ask which client and track to configure if the user's request leaves either open. Download only the selected track. Keep its server on loopback and stop it before switching tracks. Preserve existing client profiles and running work. Generate or merge only the requested local client configuration. Record the installed version, model ID, endpoint and observed check result.

The `q6-basalt` profile uses the GGUF files from `b` to build its pack. Reuse a verified pinned snapshot if it is already available. Keep the Basalt checkout and converted pack on the Linux filesystem under WSL.

Use `benchmark.py` for comparable measurements. Report the server settings and measured prompt length alongside any throughput claim.

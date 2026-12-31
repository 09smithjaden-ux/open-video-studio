# Open Video Studio

A free, local-first interface for creating AI videos with [ComfyUI](https://github.com/comfyanonymous/ComfyUI). Prompts and workflows are sent to your own ComfyUI server; this app has no paid APIs, accounts, or usage limits.

> You provide the hardware and models. Open Video Studio does not bundle models or promise that generation is cost-free in electricity, storage, or setup time.

## Requirements

- Python 3.9 or newer
- A running ComfyUI instance on the same machine, with a video-generation workflow and its models installed

## Run

```bash
python3 server.py
```

Open <http://127.0.0.1:8000>. Set the ComfyUI URL (default `http://127.0.0.1:8188`), select **Connect**, and import a ComfyUI API-format workflow JSON. In ComfyUI, use **Save (API Format)** to export it. Use `{{PROMPT}}` and optionally `{{NEGATIVE_PROMPT}}` in text inputs where you want the studio's prompt fields inserted. Then enter a prompt and generate.

The workflow is sent to ComfyUI as-is apart from those placeholders. Configure frame count, dimensions, model, and other settings in your workflow before exporting it.

## Privacy and limitations

- The server binds only to `127.0.0.1`; the UI only accepts ComfyUI URLs on `localhost` or loopback addresses.
- Prompt settings are stored in your browser's local storage; the selected workflow is loaded from your file and sent to your local ComfyUI server. No analytics or cloud services are used.
- Models and ComfyUI are separate projects with their own licenses and hardware requirements.
- This starter supports viewing completed image/video outputs from ComfyUI. It does not install models or author model-specific workflows for you.

## License

MIT. See [LICENSE](LICENSE).

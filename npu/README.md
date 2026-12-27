# npu

Runs the model on the Hexagon NPU of a Snapdragon X laptop instead of the CPU.
Windows on Arm only, and optional.

The agent only speaks Ollama's API, and Qualcomm's GenieX speaks OpenAI's.
`ollama_shim.py` sits between them:

```
agent  →  ollama_shim.py (port 11434)  →  GenieX (port 18181)  →  NPU
```

From the repository root, with Ollama stopped (both use port 11434):

```powershell
make npu-pull     # download the model
make npu-up       # start GenieX
make shim         # start the translator
make lab          # open Agent Lab
```

Then copy `agents/8b/config.npu.example.json` over `agents/8b/config.json`. The
example also connects a real Outlook account in draft mode, so remove its `"mcp"`
block if you do not want that.

The reasoning and expected speeds are in
[NPU Serving](<../notes/NPU Serving.md>).

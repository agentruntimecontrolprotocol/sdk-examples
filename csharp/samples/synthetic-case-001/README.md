# Synthetic case 001

This bundle is hand-crafted and not derived from any real case. Each artifact
class lives in its own subdirectory and contains JSON-Lines records that the
tool wrappers under `src/Runtime/Tools/Parsers/` consume directly.

The chain of events the synthetic data is designed to expose:

1. User browses a phishing page in IE and downloads `invoice.rtf`.
2. WINWORD.EXE opens the RTF; an embedded macro spawns `powershell.exe`.
3. PowerShell drops a payload under `C:\Users\Public\Updater.exe`.
4. Persistence is established via `HKCU\…\Run\Updater`.
5. The dropped binary beacons out to a suspected C2 IP.

The triage agent should rank these events highest and surface them in
chronological order in the rendered timeline and brief.

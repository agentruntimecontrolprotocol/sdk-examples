# fsharp - classical cipher cryptanalysis

This demo cracks classical ciphers with a hypothesis-and-attack loop. The client submits ciphertext, the runtime tries to classify it, and the agent streams the attack narrative as `thought`, `metric`, `progress`, and final `result_chunk` events.

**Showcases:** discriminated unions for cipher classes, immutable attack state, pure analysis tools, per-slot delegation, and ARCP budgets where `credits` mean hill-climber iterations instead of dollars.

## Quickstart

```sh
cp .env.example .env
make up
```

Try the classic Vigenere sample once the client is wired:

```sh
make solve C=LXFOPVEFRNHR
```

That one is `ATTACKATDAWN` with key `LEMON`, so it is a nice little smoke test.

## Configure

| Variable | Default | Effect |
| --- | --- | --- |
| `ARCP_AGENT_NAME` | `cipher.attack` | Parent agent that owns the full solve. |
| `ARCP_CHILD_AGENT_NAME` | `cipher.slot_attack` | Child agent used for per-slot Vigenere work. |
| `CIPHER_BUDGET_USD` | `0.20` | LLM spend ceiling for strategy calls. |
| `CIPHER_BUDGET_ITERS` | `50000` | Hill-climber iteration budget, tracked as `credits`. |
| `CIPHER_CHILD_BUDGET_ITERS` | `5000` | Per-slot child budget for delegated work. |
| `CIPHER_MAX_KEYLEN` | `20` | Max key length considered during Kasiski and brute force. |
| `CIPHER_HILLCLIMB_BATCH_SIZE` | `5000` | Iterations per `attack.hillclimb` tool call. |
| `CIPHER_QUADGRAM_CORPUS` | `/corpora/english_quadgrams.txt` | Bundled English quadgram corpus. |
| `CIPHER_FITNESS_SOLVE_THRESHOLD` | `-7.5` | Fitness score where the agent calls the plaintext solved. |
| `CIPHER_SAMPLES_DIR` | `/samples` | Container path for the sample ciphertexts. |
| `OLLAMA_MODEL` | `qwen2.5:1.5b-instruct` | Local model used for strategy choices. |
| `ARCP_SDK_VERSION` | `1.0.0` | NuGet version to install. `latest` currently waits on aligned component packages. |

## How it is wired

The runtime registers two agents:

- `cipher.attack` classifies the cipher, decides the next attack, delegates child jobs when useful, and streams the teaching narrative.
- `cipher.slot_attack` solves one Vigenere coset under a strict child lease.

The runtime also registers pure F# tools:

- `analysis.frequency`
- `analysis.ioc`
- `analysis.kasiski`
- `attack.hillclimb`
- `attack.brute_force_keylen`

The model picks the strategy. The tools do the math. That split matters: the LLM should decide what to try next, not pretend it can hill-climb a substitution key in its head.

## Budget story

This one has a fun ARCP trick: `credits` are not money. They are compute steps.

The parent lease uses `cost.budget: ["USD:0.20", "credits:50000"]`. Inference decrements USD. Hill-climber calls decrement credits. If either hits zero, the runtime stops the cost-bearing work and the agent returns the best partial result it has. Pretty clean.

## Where to add code

- `src/Runtime/Agents/CipherAttack.fs` - parent agent.
- `src/Runtime/Agents/CipherSlotAttack.fs` - delegated slot solver.
- `src/Runtime/Tools/*.fs` - pure frequency, IoC, Kasiski, and attack tools.
- `src/Client/Program.fs` - Spectre.Console client that renders the live attack tree.
- `samples/` - Caesar, Vigenere, substitution, and noisy polyalphabetic samples.
- `corpora/english_quadgrams.txt` - quadgram scores used by the fitness function.

`src/` still ships as a build-safe scaffold, so `make verify` proves the SDK install before you fill in the real agent code.

## Verify install only

```sh
make verify
```

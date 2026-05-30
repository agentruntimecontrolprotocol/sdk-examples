# synthetic Coinbase-ish kit

This is an inert teaching sample. It has the shapes the analyzer should spot, but it does not collect credentials or call the network.

- `index.php` has a fake login form.
- `collect.php` contains fake exfil strings.
- `stage.txt` holds an obfuscated payload as data, not executable code.

Use `make sample` to zip it into `work/kit/incoming/synthetic-coinbase-kit.zip`.
